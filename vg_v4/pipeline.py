"""v4 pipeline: one split end to end (flags, simulated-failure selection, fit, anchored test prediction,
band, ablation, overfitting check), the F-12 / F-5 reconstruction, the leave-one-well-out evaluation and the
leakage check."""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import data, flow, quality, validate
from .data import TARGET
from .model import (Context, add_model_columns, field_tau, anchor_offsets, apply_band, day_group, fit_band, fit_v4, predict,
                    range_reference, out_of_range)
from .reservoir import shutin_points

KEEP = ["well", "DATEPRD", "day_type", "is_restart", "shut_frac", "q_liq", "cycle_id", "days_since_restart",
        "shutin_elapsed", "split", TARGET, "is_frozen", "is_unphysical", "is_isolated_drop", "is_hampel",
        "train_ok", "score_ok", "full_ok"]


def base_data(cfg: dict) -> tuple:
    """Raw sheet, calendar with target and model columns, and the flow-term cache (independent of the split)."""
    raw = data.load_raw(cfg)
    cal, events = data.build_calendar(raw, cfg)
    cal = add_model_columns(data.add_target(cal, raw, cfg))
    S = flow.flow_cache(cal, events, cfg["flow"]["tau_grid_days"], cfg["flow"]["t_pss_grid_days"])
    return raw, cal, events, S


def run_split(cfg: dict, raw: pd.DataFrame, cal0: pd.DataFrame, S: dict, share: float, log=print) -> dict:
    boundary = data.split_boundaries(raw, cfg, share)
    cal, thresholds, drops = quality.add_flags(cal0, boundary, cfg)
    ctx = Context(cal=cal, S=S, cfg=cfg, wells=data.producers(raw, cfg))
    folds = validate.make_folds(ctx)
    settings, tables = validate.select(ctx, folds, log)

    train_idx = cal.index[cal["train_ok"]].to_numpy()
    points_raw = shutin_points(cal, cal["train_ok"], cfg)
    fitted = fit_v4(ctx, train_idx, points_raw, settings)
    offsets = anchor_offsets(ctx, fitted, train_idx)

    test_mask = (cal["split"] == "test") & ~cal["is_gap"] & cal["well"].isin(boundary.index)
    test_idx = cal.index[test_mask].to_numpy()
    rows = cal.loc[test_idx]
    pr = predict(ctx, fitted, test_idx, offsets)
    horizon = (rows["DATEPRD"] - rows["well"].map(boundary)).dt.days.to_numpy()
    band = fit_band(tables["fold_residuals"], cfg)
    lo, hi = apply_band(rows, pr["pred"].to_numpy(), horizon, band, cfg)
    test = rows[KEEP].copy()
    test["horizon"] = horizon
    test["group"] = day_group(rows)
    for c in ["p_res", "dp_flow", "resid"]:
        test[c] = pr[c].to_numpy()
    test["pred_v4"] = pr["pred"].to_numpy()
    test["band_low"], test["band_high"] = lo, hi
    test["out_of_range"] = out_of_range(rows, range_reference(cal, train_idx, settings.residual))

    # ablation: A alone -> A + B (tau 0.5 d) -> A + B (selected tau) -> + anchor -> + residual
    s_fixed = settings.copy(tau={}, tau_default=cfg["flow"]["tau_fixed_days"], residual=False)
    f_fixed = fit_v4(ctx, train_idx, points_raw, s_fixed)
    f_well = fitted if not settings.residual else fit_v4(ctx, train_idx, points_raw, settings.copy(residual=False))
    f_res = fitted if settings.residual else fit_v4(ctx, train_idx, points_raw, settings.copy(residual=True))
    test["abl_A only"] = f_well.level.predict(rows)
    test["abl_A + B (tau 0.5 d)"] = predict(ctx, f_fixed, test_idx)["pred"].to_numpy()
    test["abl_A + B (selected tau)"] = predict(ctx, f_well, test_idx)["pred"].to_numpy()
    test["abl_+ anchor"] = predict(ctx, f_well, test_idx,
                                   anchor_offsets(ctx, f_well, train_idx))["pred"].to_numpy()
    test["abl_+ residual"] = predict(ctx, f_res, test_idx,
                                     anchor_offsets(ctx, f_res, train_idx))["pred"].to_numpy()

    return {"share": share, "cal": cal, "ctx": ctx, "boundary": boundary, "thresholds": thresholds, "drops": drops,
            "folds": folds, "settings": settings, "tables": tables, "fitted": fitted, "offsets": offsets,
            "points_raw": points_raw, "band": band, "test": test,
            "overfitting": overfitting_table(ctx, fitted, train_idx, tables["fold_residuals"], test)}


def overfitting_table(ctx, fitted, train_idx: np.ndarray, fold_residuals: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
    """MAE on production days, per well: in-sample (fitted on the whole training period, predicting it),
    simulated failures (validation) and test. A large in-sample / test gap = overfitting or extrapolation."""
    cal = ctx.cal
    tr = cal.loc[train_idx]
    tr = tr[tr["day_type"] == "production"]
    e_in = (predict(ctx, fitted, tr.index.to_numpy())["pred"] - tr[TARGET]).abs()
    fr = fold_residuals[fold_residuals["day_type"] == "production"]
    te = test[(test["day_type"] == "production") & test["score_ok"]]
    e_te = (te["pred_v4"] - te[TARGET]).abs()
    out = pd.DataFrame({"in-sample (train)": e_in.groupby(tr["well"]).mean(),
                        "simulated failures (validation)": fr["residual"].abs().groupby(fr["well"]).mean(),
                        "test": e_te.groupby(te["well"]).mean()})
    out.loc["all wells"] = [e_in.mean(), fr["residual"].abs().mean(), e_te.mean()]
    out["test / in-sample"] = out["test"] / out["in-sample (train)"]
    out.index.name = "well"
    return out


def life_series(res: dict) -> pd.DataFrame:
    """Whole life of each equipped well: fitted reservoir level, in-sample prediction before the failure,
    anchored prediction after it."""
    ctx, cal, fitted, offsets = res["ctx"], res["cal"], res["fitted"], res["offsets"]
    m = ~cal["is_gap"] & cal["well"].isin(res["boundary"].index)
    idx = cal.index[m].to_numpy()
    pr = predict(ctx, fitted, idx)
    life = cal.loc[idx, KEEP].copy()
    after = (life["split"] == "test").to_numpy()
    off = life["well"].map(offsets).fillna(0).to_numpy() * after
    life["p_res"] = pr["p_res"].to_numpy() + off
    life["pred_v4"] = pr["pred"].to_numpy() + off
    return life


def reconstruct(res: dict) -> pd.DataFrame:
    """F-12 after its gauge failed (failure mode: trained on every valid, unflagged day of every well, anchored
    on F-12's last valid days) and F-5 (never-equipped mode: no anchor, field slopes)."""
    ctx, cal, settings = res["ctx"], res["cal"], res["settings"]
    cfg = ctx.cfg
    train_idx = cal.index[cal["full_ok"]].to_numpy()
    fitted = fit_v4(ctx, train_idx, shutin_points(cal, cal["full_ok"], cfg), settings)
    offsets = anchor_offsets(ctx, fitted, cal.index[cal["full_ok"] & (cal["well"] == "F-12")].to_numpy())
    last12 = cal.loc[cal["full_ok"] & (cal["well"] == "F-12"), "DATEPRD"].max()
    m = ~cal["is_gap"] & (((cal["well"] == "F-12") & (cal["DATEPRD"] > last12)) | (cal["well"] == "F-5"))
    idx = cal.index[m].to_numpy()
    pr = predict(ctx, fitted, idx, offsets)
    rows = cal.loc[idx]
    out = rows[["well", "DATEPRD", "day_type", "shut_frac", "q_liq", TARGET]].copy()
    out["mode"] = np.where(rows["well"] == "F-12", "failure (anchored)", "never equipped")
    out["horizon"] = (rows["DATEPRD"] - last12).dt.days.where(rows["well"] == "F-12")
    for c in ["p_res", "dp_flow", "pred"]:
        out[c] = pr[c].to_numpy()
    lo, hi = apply_band(rows, pr["pred"].to_numpy(), out["horizon"].fillna(10_000).to_numpy(), res["band"], cfg)
    out["band_low"], out["band_high"] = lo, hi
    out["out_of_range"] = out_of_range(rows, range_reference(cal, train_idx, settings.residual))
    return out


def leave_one_well_out(res: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Never-equipped mode evaluated on the equipped wells: each well in turn is removed, the model is fitted on
    the other wells (every valid unflagged day) and predicts the removed well without any anchor."""
    ctx, cal, settings = res["ctx"], res["cal"], res["settings"]
    cfg = ctx.cfg
    rows, preds = [], []
    for w in res["boundary"].index:
        mask = cal["full_ok"] & (cal["well"] != w)
        tau = {k: v for k, v in settings.tau.items() if k != w}
        s = settings.copy(tau=tau, tau_default=field_tau(tau.values(), cfg["flow"]["tau_grid_days"]))
        fitted = fit_v4(ctx, cal.index[mask].to_numpy(), shutin_points(cal, mask, cfg), s)
        ev = cal[cal["full_ok"] & (cal["well"] == w)]
        pr = predict(ctx, fitted, ev.index.to_numpy())
        grp = day_group(ev)
        others = cal[mask]
        base = pd.Series(grp).map(others[TARGET].groupby(day_group(others)).median()).to_numpy()
        e = pr["pred"].to_numpy() - ev[TARGET].to_numpy()
        eb = base - ev[TARGET].to_numpy()
        prod = grp == "production"
        rows.append({"well removed": w, "days": len(ev), "MAE v4 (bar)": float(np.abs(e).mean()),
                     "bias v4 (bar)": float(e.mean()), "MAE v4 production days": float(np.abs(e[prod]).mean()),
                     "MAE v4 shut-in days": float(np.abs(e[grp == "shut-in"]).mean()) if (grp == "shut-in").any() else np.nan,
                     "MAE baseline: median BHP of the other wells": float(np.abs(eb).mean())})
        preds.append(pd.DataFrame({"well": w, "DATEPRD": ev["DATEPRD"].to_numpy(), TARGET: ev[TARGET].to_numpy(),
                                   "pred_lowo": pr["pred"].to_numpy(), "group": grp}))
    return pd.DataFrame(rows).set_index("well removed"), pd.concat(preds, ignore_index=True)


LEAKAGE_FEATURES = ["shut_frac", "q_liq", "q_eff_liq", "day_type", "days_since_restart", "shutin_elapsed",
                    "shutin_duration_before", "tp", "cycle_id", "is_restart", "AVG_WHP_P", "AVG_WHT_P",
                    "AVG_CHOKE_SIZE_P", "water_cut", "GOR", "cum_well", "net_voidage", "lgor", "whp_flow", "q_eff_k"]


def leakage_check(raw: pd.DataFrame, cfg: dict) -> dict:
    """Recompute every input with the downhole pressure, AVG_DP_TUBING and the downhole temperature replaced by
    random numbers: the inputs (calendar features and flow term) must be identical."""
    rng = np.random.default_rng(cfg["seed"])
    noisy = raw.copy()
    for column in data.FORBIDDEN:
        noisy[column] = rng.normal(200, 50, len(raw))
    key = (float(cfg["flow"]["tau_fixed_days"]), 0.0)
    out = []
    for r in (raw, noisy):
        cal, events = data.build_calendar(r, cfg)
        cal = add_model_columns(cal)
        out.append((cal, flow.flow_cache(cal, events, [key[0]], [key[1]])[key]))
    same = out[0][0][["well", "DATEPRD"] + LEAKAGE_FEATURES].equals(out[1][0][["well", "DATEPRD"] + LEAKAGE_FEATURES])
    same_s = bool(np.array_equal(out[0][1], out[1][1]))
    return {"passed": bool(same and same_s and not set(data.INPUT_COLUMNS) & set(data.FORBIDDEN)),
            "rows": len(out[0][0]), "features": LEAKAGE_FEATURES + ["superposition term S"],
            "forbidden": list(data.FORBIDDEN)}