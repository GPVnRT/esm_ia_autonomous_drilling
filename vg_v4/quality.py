"""v4 quality flags on the measured BHP. Flagged days are excluded from training and scoring, never deleted.

- is_frozen         same BHP on >= n_frozen consecutive days while a change is expected (shut-in or rate moving)
- is_unphysical     BHP > max(initial pressure estimate, 99.9th pct of train) + margin (train days only)
- is_isolated_drop  1-2 consecutive days further than drop_bar from BOTH valid neighbours (same sign), with no
                    MATCHING rate or state change: a dip needs a higher effective rate or a restart, a spike needs
                    more shut-in time or a lower rate (|dq| < drop_rate_change counts as no change).
                    Next to a dead-gauge day (reading <= 50 bar, a partial gauge outage averaged with zeros) a
                    dip is compared with its single valid neighbour. Detection is iterative, largest
                    unexplained deviation first, so that a true build-up is not flagged because its neighbour
                    is the bad day.
- is_hampel         isolated spike (Hampel, 5-bar floor) among the remaining TRAIN days
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import TARGET


def frozen_flags(cal: pd.DataFrame, cfg: dict) -> pd.Series:
    f = cfg["flags"]
    v = cal[cal[TARGET].notna()].sort_values(["well", "DATEPRD"])
    new_run = ((v[TARGET] != v.groupby("well")[TARGET].shift()) | (v["DATEPRD"].diff().dt.days != 1)
               | (v["well"] != v["well"].shift()))
    g = v.groupby(new_run.cumsum())
    length = g[TARGET].transform("size")
    q_var = g["q_liq"].transform(lambda s: (s.max() - s.min()) / s.mean() if s.mean() > 0 else 0.0)
    shut = g["shut_frac"].transform("max") >= 1
    frozen = (length >= f["n_frozen"]) & (shut | (q_var > f["frozen_q_var"]))
    return frozen.reindex(cal.index, fill_value=False)


def unphysical_threshold(cal: pd.DataFrame, train_clean: pd.Series, cfg: dict) -> dict:
    f = cfg["flags"]
    p999 = float(cal.loc[train_clean, TARGET].quantile(0.999))
    inits = []
    for _, g in cal[train_clean].groupby("well"):
        early = g[g["DATEPRD"] <= g["DATEPRD"].min() + pd.Timedelta(days=f["p_init_days"])]
        shut = early.loc[early["shut_frac"] >= 1, TARGET]
        inits.append(shut.max() if len(shut) else early[TARGET].max())
    p_init = float(np.nanmax(inits))
    return {"p999_train": p999, "p_init_estimate": p_init,
            "unphysical_above": max(p999, p_init) + f["unphysical_margin_bar"]}


def _explained(direction: int, run: pd.DataFrame, nb: pd.Series, f: dict) -> str:
    """Is the deviation of `run` relative to neighbour `nb` explained by a MATCHING rate or state change?
    A dip (direction -1) is explained only by a higher effective rate, a restart or a neighbour that is more
    shut in; a spike (+1) only by more shut-in time or a lower effective rate. Returns '' if unexplained."""
    r = f["drop_rate_change"]
    if direction < 0:
        if run["is_restart"].any():
            return "restart"
        if run["q_eff_liq"].max() > (1 + r) * nb["q_eff_liq"] and run["q_eff_liq"].max() > f["drop_q_floor"]:
            return "higher rate"
        if nb["shut_frac"] > run["shut_frac"].min() + 0.1:
            return "neighbour shut in"
    else:
        if run["shut_frac"].max() > nb["shut_frac"] + 0.1:
            return "shut-in"
        if run["q_eff_liq"].min() < (1 - r) * nb["q_eff_liq"] and nb["q_eff_liq"] > f["drop_q_floor"]:
            return "lower rate"
    return ""


def _scan_well(sub: pd.DataFrame, dead_dates: set, f: dict) -> list[dict]:
    """All deviating runs of one well (sub = its usable rows, sorted, with column 'index' = calendar index)."""
    max_run, max_gap, bar = int(f["drop_max_run_days"]), f["drop_max_neighbour_gap_days"], f["drop_bar"]
    y = sub[TARGET].to_numpy()
    d = (sub["DATEPRD"].to_numpy().astype("datetime64[D]").astype(np.int64))
    dead = {int(x) for x in np.asarray(sorted(dead_dates), dtype="datetime64[D]").astype(np.int64)}
    n = len(sub)

    def dead_near(day, sign):
        return any(day + sign * k in dead for k in range(1, max_gap + 1))

    def dead_between(a, b):
        return any(a + k in dead for k in range(1, b - a))

    # a deviating run must start with a jump from its previous valid day, or have no usable previous day
    gap = np.diff(d, prepend=d[0] - max_gap - 1)
    jump = np.abs(np.diff(y, prepend=y[0])) > bar
    starts = np.flatnonzero(jump | (gap > max_gap) | (np.arange(n) == 0) | (gap > 1))
    out = []
    for i in starts:
        for k in range(1, max_run + 1):
            j = i + k                                          # run = rows [i, j)
            if j > n or any(d[t] - d[t - 1] != 1 for t in range(i + 1, j)):
                break
            run_y = y[i:j]
            # a neighbour across a dead-gauge day is not a neighbour: the outage interrupts the series
            has_p = i > 0 and d[i] - d[i - 1] <= max_gap and not dead_between(d[i - 1], d[i])
            has_n = j < n and d[j] - d[j - 1] <= max_gap and not dead_between(d[j - 1], d[j])
            outage_p = not has_p and dead_near(d[i], -1)
            outage_n = not has_n and dead_near(d[j - 1], +1)
            if has_p and has_n:
                kind, nbs = "both neighbours", [i - 1, j]
            elif has_p and outage_n:
                kind, nbs = "next to dead gauge", [i - 1]
            elif has_n and outage_p:
                kind, nbs = "next to dead gauge", [j]
            else:
                continue
            devs = [run_y - y[m] for m in nbs]
            up = all(np.all(v > bar) for v in devs)
            down = all(np.all(v < -bar) for v in devs)
            if not (up or down) or (kind == "next to dead gauge" and up):
                continue
            direction = 1 if up else -1
            run = sub.iloc[i:j]
            expl = [_explained(direction, run, sub.iloc[m], f) for m in nbs]
            out.append({"index": list(run["index"]), "DATEPRD": sub["DATEPRD"].iloc[i], "days": j - i,
                        "BHP": ", ".join(f"{v:.1f}" for v in run_y),
                        "previous": y[i - 1] if has_p else np.nan, "next": y[j] if has_n else np.nan,
                        "deviation (bar)": float(direction * min(np.abs(v).min() for v in devs)),
                        "day types": "/".join(run["day_type"]), "kind": kind,
                        "explained by": " | ".join(e or "-" for e in expl),
                        "unexplained": any(e == "" for e in expl)})
            break                                              # shortest deviating run starting at i
    return out


def isolated_drops(cal: pd.DataFrame, mask: pd.Series, cfg: dict) -> pd.DataFrame:
    """Iterative detection (see module docstring). Returns the flagged runs and, for the record, the
    deviating runs that remain unflagged because a matching rate or state change explains them."""
    f = cfg["flags"]
    rows = []
    for well, sub in cal[mask].sort_values("DATEPRD").groupby("well"):
        dead_dates = list(cal.loc[(cal["well"] == well) & cal["dead_gauge"], "DATEPRD"].to_numpy())
        sub = sub.reset_index()
        while True:
            found = _scan_well(sub, dead_dates, f)
            bad = [c for c in found if c["unexplained"]]
            if not bad:
                rows += [{**c, "well": well, "flagged": False} for c in found]
                break
            worst = max(bad, key=lambda c: abs(c["deviation (bar)"]))
            rows.append({**worst, "well": well, "flagged": True})
            sub = sub[~sub["index"].isin(worst["index"])].reset_index(drop=True)
    cols = ["index", "well", "DATEPRD", "days", "BHP", "previous", "next", "deviation (bar)", "day types", "kind",
            "explained by", "flagged"]
    out = pd.DataFrame(rows)
    return (out[cols].sort_values(["well", "DATEPRD"]).reset_index(drop=True) if len(out)
            else pd.DataFrame(columns=cols))


def hampel_isolated(cal: pd.DataFrame, mask: pd.Series, cfg: dict) -> pd.Series:
    """Isolated spikes among `mask` rows: further than max(k x 1.4826 x MAD, floor) from the centred median
    of its well and cycle AND above or below both consecutive neighbours by more than the floor."""
    f = cfg["flags"]
    win, floor = f["hampel_window"], f["hampel_floor_bar"]
    sub = cal[mask].sort_values(["well", "DATEPRD"])
    keys = [sub["well"], sub["cycle_id"]]
    y = sub[TARGET]
    med = y.groupby(keys).transform(lambda s: s.rolling(win, center=True, min_periods=5).median())
    mad = (y - med).abs().groupby(keys).transform(
        lambda s: s.rolling(win, center=True, min_periods=5).median()) * 1.4826
    thr = np.maximum(f["hampel_k"] * mad, floor)
    prev, nxt = y.groupby(keys).shift(1), y.groupby(keys).shift(-1)
    days = sub["DATEPRD"]
    consec = ((days - days.groupby(keys).shift(1)).dt.days == 1) & ((days.groupby(keys).shift(-1) - days).dt.days == 1)
    dp, dn = y - prev, y - nxt
    isolated = consec & (np.sign(dp) == np.sign(dn)) & (dp.abs() > floor) & (dn.abs() > floor)
    return (((y - med).abs() > thr) & isolated).reindex(cal.index, fill_value=False)


def add_flags(cal: pd.DataFrame, boundary: pd.Series, cfg: dict) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """Adds split (train / test from `boundary`, 'none' for a never-equipped well), the four flags,
    train_ok, score_ok and full_ok. Returns (calendar, thresholds, isolated-drop list)."""
    cal = cal.copy()
    first_test = cal["well"].map(boundary)
    cal["split"] = np.where(first_test.notna() & (cal["DATEPRD"] >= first_test), "test", "train")
    cal.loc[first_test.isna(), "split"] = "none"
    valid = cal[TARGET].notna()
    cal["is_frozen"] = frozen_flags(cal, cfg)
    thresholds = unphysical_threshold(cal, valid & (cal["split"] == "train") & ~cal["is_frozen"], cfg)
    cal["is_unphysical"] = valid & (cal[TARGET] > thresholds["unphysical_above"])
    base = valid & ~cal["is_frozen"] & ~cal["is_unphysical"]
    drops = isolated_drops(cal, base, cfg)
    flagged_idx = [i for lst in drops.loc[drops["flagged"], "index"] for i in lst]
    cal["is_isolated_drop"] = False
    cal.loc[flagged_idx, "is_isolated_drop"] = True
    base = base & ~cal["is_isolated_drop"]
    cal["is_hampel"] = hampel_isolated(cal, base & (cal["split"] == "train"), cfg)
    cal["train_ok"] = base & (cal["split"] == "train") & ~cal["is_hampel"]
    cal["score_ok"] = base & (cal["split"] == "test")
    cal["full_ok"] = base & ~hampel_isolated(cal, base, cfg)
    return cal, thresholds, drops


def flag_table(cal: pd.DataFrame) -> pd.DataFrame:
    g = cal.groupby("well")
    tab = pd.DataFrame({
        "valid gauge days": g[TARGET].count(),
        "frozen": g["is_frozen"].sum(),
        "unphysical": g["is_unphysical"].sum(),
        "isolated drop": g["is_isolated_drop"].sum(),
        "Hampel (train)": g["is_hampel"].sum(),
        "kept for training": g["train_ok"].sum(),
        "kept for scoring": g["score_ok"].sum(),
    }).astype(int)
    return tab[tab["valid gauge days"] > 0]
