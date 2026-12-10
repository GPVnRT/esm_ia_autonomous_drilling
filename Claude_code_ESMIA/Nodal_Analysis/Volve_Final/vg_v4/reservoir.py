"""Step A – reservoir level per well, P_res,well(t), from the measured shut-ins of the TRAINING period.

1. shutin_points: one reservoir-pressure point per long shut-in (>= min_shutin_days): the BHP of its last
   valid day, replaced by the Horner extrapolation p* when the shut-in is long enough (>= min_horner_days),
   the Horner fit is decreasing in Horner time and the correction stays in [0, max_horner_correction].
2. fit_level: P_res,well(t) = p0_well + a_well * cum_well(t) + b * net_voidage(t), linear (extrapolable),
   a_well = a_field + delta_well with delta_well shrunk towards 0 by a Ridge penalty (generalised Ridge,
   one penalty per coefficient, closed form in numpy): a well with few shut-ins borrows the field slope.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data import TARGET


def shutin_points(cal: pd.DataFrame, usable: pd.Series, cfg: dict, cutoff: pd.Series | None = None) -> pd.DataFrame:
    """One row per true shut-in with at least one usable measured day. `usable` = rows allowed (train_ok);
    `cutoff` (well -> date) keeps only days strictly before that date (simulated failure)."""
    r = cfg["reservoir"]
    c = cal
    if cutoff is not None:
        c = cal[cal["DATEPRD"] < cal["well"].map(cutoff).fillna(pd.Timestamp.max)]
    rows = []
    for well, w in c.groupby("well"):
        w = w.sort_values("DATEPRD")
        sf_prev = w["shut_frac"].shift(1)
        off = w["shut_frac"] >= 1
        run_id = (off != off.shift()).cumsum()
        flowing = w[(w["shut_frac"] <= 0) & usable.reindex(w.index, fill_value=False)]
        for _, run in w[off].groupby(run_id[off]):
            start = run.index[0]
            dt0 = float(sf_prev[start]) if pd.notna(sf_prev[start]) and 0 < sf_prev[start] < 1 else 0.0
            # only true shut-in days (0 h on stream): not "hours on stream but zero volume", not gaps
            measured = run[usable.reindex(run.index, fill_value=False) & (run["day_type"] == "shut-in")]
            length = int(run["shutin_elapsed"].max())
            if measured.empty:
                continue
            last = measured.iloc[-1]
            if last["shutin_elapsed"] < r["min_shutin_days"]:
                continue
            p_last = float(last[TARGET])
            before = flowing[(flowing["DATEPRD"] < run["DATEPRD"].iloc[0])
                             & (flowing["DATEPRD"] >= run["DATEPRD"].iloc[0] - pd.Timedelta(days=5))]
            p_flow = float(before[TARGET].iloc[-1]) if len(before) else np.nan
            below_flow = pd.notna(p_flow) and p_last < p_flow   # a build-up cannot end below the flowing BHP
            row = {"well": well, "cal_index": int(last.name),
                   "start": run["DATEPRD"].iloc[0], "end": run["DATEPRD"].iloc[-1],
                   "length (days)": length, "point date": last["DATEPRD"],
                   "dt last (days)": float(last["shutin_elapsed"] - 0.5 + dt0), "tp (days)": last["tp"],
                   "measured days": len(measured), "p flowing before": p_flow, "p last day": p_last,
                   "p Horner": np.nan,
                   "Horner slope": np.nan, "method": "last day", "note": "",
                   "cum_well": float(last["cum_well"]), "net_voidage": float(last["net_voidage"])}
            if last["shutin_elapsed"] >= r["min_horner_days"]:
                pts = measured[measured["shutin_elapsed"] > r["horner_skip_days"]]
                if pd.isna(last["tp"]):
                    row["note"] = "no tp (first shut-in)"
                elif len(pts) < r["horner_min_points"]:
                    row["note"] = f"only {len(pts)} Horner points"
                else:
                    tp = min(float(last["tp"]), r["tp_max_days"])
                    dt = pts["shutin_elapsed"].to_numpy() - 0.5 + dt0
                    x = np.log10((tp + dt) / dt)
                    slope, p_star = np.polyfit(x, pts[TARGET].to_numpy(), 1)
                    row["p Horner"], row["Horner slope"] = float(p_star), float(slope)
                    corr = p_star - p_last
                    if slope >= 0:
                        row["note"] = "Horner rejected: pressure not rising"
                    elif not 0 <= corr <= r["max_horner_correction_bar"]:
                        row["note"] = f"Horner rejected: correction {corr:+.1f} bar"
                    else:
                        row["method"] = "Horner"
            row["p_res"] = row["p Horner"] if row["method"] == "Horner" else p_last
            if below_flow:
                row["method"], row["note"], row["p_res"] = "rejected", "last shut-in BHP below flowing BHP", np.nan
            rows.append(row)
    return pd.DataFrame(rows)


@dataclass
class LevelModel:
    p0: dict
    a: dict
    a_field: float
    b: float
    n_points: dict = field(default_factory=dict)
    b_well: dict = field(default_factory=dict)   # wells without points: pooled field level (own b)

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        p0 = frame["well"].map(self.p0).to_numpy(float)
        a = frame["well"].map(self.a).fillna(self.a_field).to_numpy(float)
        b = frame["well"].map(self.b_well).fillna(self.b).to_numpy(float)
        return p0 + a * frame["cum_well"].to_numpy(float) + b * frame["net_voidage"].to_numpy(float)


def fit_level(points: pd.DataFrame, wells: list[str], cfg: dict, alpha_well: float | None = None) -> LevelModel:
    """Generalised Ridge: columns [p0_w ...] [cum] [cum x 1(w) ...] [net_voidage], one penalty per column.
    The well-slope penalty is alpha_well x the MEAN energy (sum of squares) of the cum x 1(w) columns, the
    same for every well: a well with few shut-ins or little cumulative production (small energy) is pulled
    harder towards the field slope. Wells without any point get the mean p0 of the others and the field
    slope (never-equipped mode)."""
    r = cfg["reservoir"]
    alpha_well = r["ridge_alpha_well_slope"] if alpha_well is None else alpha_well
    points = points[points["p_res"].notna()] if len(points) else points
    have = [w for w in wells if (points["well"] == w).any()] if len(points) else []
    if not have:
        raise ValueError("no shut-in point to fit the reservoir level")
    nw = len(have)
    onehot = np.column_stack([(points["well"] == w).to_numpy(float) for w in have])
    cum = points["cum_well"].to_numpy(float)
    dev = onehot * cum[:, None]
    X = np.column_stack([onehot, cum, dev, points["net_voidage"].to_numpy(float)])
    energy = float(np.mean((dev ** 2).sum(axis=0))) or 1.0
    pen = np.concatenate([np.full(nw, r["ridge_alpha_p0"]), [r["ridge_alpha_field_slope"]],
                          np.full(nw, alpha_well * energy), [r["ridge_alpha_voidage"]]])
    y = points["p_res"].to_numpy(float)
    beta = np.linalg.solve(X.T @ X + np.diag(pen), X.T @ y)
    p0 = dict(zip(have, beta[:nw]))
    a_field = float(beta[nw])
    a = {w: a_field + d for w, d in zip(have, beta[nw + 1:2 * nw + 1])}
    b = float(beta[-1])
    # never-equipped wells: pooled field level fitted on all points with ONE intercept (the per-well p0
    # absorb the voidage term differently depending on each well's start date and are not transferable)
    Xp = np.column_stack([np.ones(len(y)), cum, points["net_voidage"].to_numpy(float)])
    bp = np.linalg.solve(Xp.T @ Xp + np.diag([r["ridge_alpha_p0"], r["ridge_alpha_field_slope"],
                                              r["ridge_alpha_voidage"]]), Xp.T @ y)
    b_well = {}
    for w in wells:
        if w not in p0:
            p0[w], a[w], b_well[w] = float(bp[0]), float(bp[1]), float(bp[2])
    return LevelModel(p0=p0, a=a, a_field=a_field, b=b, b_well=b_well,
                      n_points={w: int((points["well"] == w).sum()) for w in wells})


def level_table(points: pd.DataFrame, model: LevelModel, wells: list[str],
                at_dates: pd.DataFrame | None = None) -> pd.DataFrame:
    """Per well: points, Horner-corrected points, mean correction, fitted p0 / a, point RMSE, the well's own
    unshrunk OLS slope (p_res vs cum) for comparison, and the fitted level on the rows of `at_dates`
    (one row per well, e.g. the failure date)."""
    rejected = points[points["p_res"].isna()] if len(points) else points
    points = points[points["p_res"].notna()] if len(points) else points
    pred = model.predict(points) if len(points) else np.array([])
    level_at = {}
    if at_dates is not None:
        level_at = dict(zip(at_dates["well"], model.predict(at_dates)))
    rows = []
    for w in wells:
        m = (points["well"] == w).to_numpy() if len(points) else np.array([], bool)
        p = points[m]
        hor = p[p["method"] == "Horner"]
        ols = np.polyfit(p["cum_well"], p["p_res"], 1)[0] if len(p) >= 3 and p["cum_well"].std() > 0 else np.nan
        rows.append({"well": w, "points": len(p),
                     "rejected": int((rejected["well"] == w).sum()) if len(rejected) else 0,
                     "Horner points": len(hor),
                     "mean Horner correction (bar)": float((hor["p Horner"] - hor["p last day"]).mean()) if len(hor) else np.nan,
                     "first point": p["point date"].min() if len(p) else pd.NaT,
                     "last point": p["point date"].max() if len(p) else pd.NaT,
                     "p_res range (bar)": f"{p['p_res'].min():.0f}–{p['p_res'].max():.0f}" if len(p) else "",
                     "p0 (bar)": model.p0[w], "a (bar per 1e6 Sm3)": model.a[w],
                     "own OLS slope": ols,
                     "point RMSE (bar)": float(np.sqrt(np.mean((pred[m] - p["p_res"]) ** 2))) if len(p) else np.nan,
                     "P_res at failure date (bar)": level_at.get(w, np.nan)})
    return pd.DataFrame(rows).set_index("well")
