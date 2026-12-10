"""Validation that looks like the test: simulated gauge failures INSIDE the training period.

For each fraction f (0.4, 0.5, 0.6), every well "fails" after the first f of its training full producing days:
the model is trained on what precedes, anchored on the last valid days, and predicts ALL the rest of the
training period (a long horizon, like the real test). Every choice is made on the mean of these failures.

Selection rule ("reward"): reward = - mean MAE of the simulated failures, with a parsimony rule against
overfitting the validation itself: a more complex option is kept only if it beats the simplest option within
`parsimony_bar` (0.3 bar) of the best one. Steps:
1. form of the flow term, 2. point correction x pseudo-steady cap, 3. Ridge penalties of A and B (prefer the
strongest shrinkage), 4. one shared tau, then a per-well tau only where it gains >= parsimony_bar,
5. residual GB: hyperparameter grid (prefer the most regularised), kept only if it gains >= parsimony_bar,
6. anchor window and anchor day type (default 14 days, all day types, unless another gains >= parsimony_bar).
The test period is never used.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import TARGET
from .model import Context, Settings, anchor_offsets, day_group, field_tau, fit_v4, predict
from .reservoir import shutin_points


@dataclass
class Fold:
    fraction: float
    cutoff: pd.Series
    train_idx: np.ndarray
    eval_idx: np.ndarray
    points: pd.DataFrame


def failure_cutoffs(cal: pd.DataFrame, fraction: float) -> pd.Series:
    """Per well, date of the simulated failure: after the first `fraction` of its training full producing days."""
    prod = cal[cal["train_ok"] & (cal["day_type"] == "production")].sort_values("DATEPRD")
    out = {}
    for w, g in prod.groupby("well"):
        k = int(np.round(fraction * len(g)))
        out[w] = g["DATEPRD"].iloc[min(k, len(g) - 1)]
    return pd.Series(out)


def make_folds(ctx: Context) -> list[Fold]:
    cal, cfg = ctx.cal, ctx.cfg
    folds = []
    for f in cfg["validation"]["failure_points"]:
        cut = failure_cutoffs(cal, f)
        c = cal["well"].map(cut)
        before = c.notna() & (cal["DATEPRD"] < c)
        train_mask = cal["train_ok"] & before
        eval_mask = cal["train_ok"] & c.notna() & ~before
        points = shutin_points(cal, train_mask, cfg)
        folds.append(Fold(f, cut, cal.index[train_mask].to_numpy(), cal.index[eval_mask].to_numpy(), points))
    return folds


def run_fold(ctx: Context, fold: Fold, settings: Settings) -> pd.DataFrame:
    fitted = fit_v4(ctx, fold.train_idx, fold.points, settings)
    offsets = anchor_offsets(ctx, fitted, fold.train_idx)
    pr = predict(ctx, fitted, fold.eval_idx, offsets)
    rows = ctx.cal.loc[fold.eval_idx]
    return pd.DataFrame({"well": rows["well"], "fraction": fold.fraction,
                         "horizon": (rows["DATEPRD"] - rows["well"].map(fold.cutoff)).dt.days,
                         "group": day_group(rows), "day_type": rows["day_type"],
                         "residual": rows[TARGET] - pr["pred"], "pred": pr["pred"]}, index=fold.eval_idx)


def score(ctx: Context, folds: list[Fold], settings: Settings) -> tuple[float, list, pd.DataFrame]:
    frames = [run_fold(ctx, f, settings) for f in folds]
    maes = [float(fr["residual"].abs().mean()) for fr in frames]
    return float(np.mean(maes)), maes, pd.concat(frames)


def pick(table: pd.DataFrame, complexity, bar: float) -> pd.Series:
    """Parsimony rule: among the rows whose MAE is within `bar` of the best, the least complex one
    (`complexity`: row -> sortable tuple); ties broken by the MAE."""
    best = table["MAE"].min()
    cand = table[table["MAE"] <= best + bar + 1e-12].copy()
    cand["_c"] = [complexity(r) for _, r in cand.iterrows()]
    return cand.sort_values(["_c", "MAE"]).iloc[0].drop("_c")


def _row(folds, maes, m, **keys) -> dict:
    return {**keys, "MAE": m, **{f"fold {f.fraction:.0%}": v for f, v in zip(folds, maes)}}


def _mark(table: pd.DataFrame, chosen: pd.Series, keys: list) -> pd.DataFrame:
    hit = np.ones(len(table), bool)
    for k in keys:
        hit &= (table[k] == chosen[k]).to_numpy()
    return table.assign(chosen=np.where(hit, "yes", ""))


def select(ctx: Context, folds: list[Fold], log=print) -> tuple[Settings, dict]:
    cfg = ctx.cfg
    bar = cfg["selection"]["parsimony_bar"]
    equipped = sorted(ctx.cal.loc[ctx.cal["train_ok"], "well"].unique())
    base = Settings(tau_default=cfg["flow"]["tau_fixed_days"], alpha_A=cfg["reservoir"]["ridge_alpha_well_slope"],
                    alpha_B=cfg["flow"]["alpha_well_grid"][1], anchor_days=cfg["validation"]["anchor_days"],
                    t_pss=float(cfg["flow"]["t_pss_grid_days"][1]))
    tables = {}

    # 1. form of the flow term (simplest: linear, liquid rate, no wellhead term)
    rows = []
    for form, rate, whp in [("linear", "liquid", False), ("linear", "liquid", True), ("linear", "oil + water", False),
                            ("linear", "oil + water", True), ("splines", "liquid", False),
                            ("splines", "oil + water", False)]:
        m, maes, _ = score(ctx, folds, base.copy(flow_form=form, rate_term=rate, wellhead=whp))
        rows.append(_row(folds, maes, m, **{"flow form": form, "rate term": rate, "wellhead pressure term": whp}))
    t = pd.DataFrame(rows)
    best = pick(t, lambda r: (r["flow form"] == "splines", r["rate term"] != "liquid", bool(r["wellhead pressure term"])), bar)
    base = base.copy(flow_form=best["flow form"], rate_term=best["rate term"], wellhead=bool(best["wellhead pressure term"]))
    tables["step1_flow_form"] = _mark(t, best, ["flow form", "rate term", "wellhead pressure term"])
    log(f"  step 1: flow form {base.flow_form}, rate {base.rate_term}, wellhead {base.wellhead} -> {best['MAE']:.2f} bar")

    # 2. shut-in point correction x pseudo-steady cap (simplest: last day, no cap)
    rows = []
    for mode in cfg["reservoir"]["point_modes"]:
        for t_pss in cfg["flow"]["t_pss_grid_days"]:
            m, maes, _ = score(ctx, folds, base.copy(point_mode=mode, t_pss=float(t_pss)))
            rows.append(_row(folds, maes, m, **{"point mode": mode, "t_pss (days, 0 = no cap)": t_pss}))
    t = pd.DataFrame(rows)
    order = {"last day": 0, "Horner": 1, "model": 2}
    best = pick(t, lambda r: (order[r["point mode"]], r["t_pss (days, 0 = no cap)"] != 0), bar)
    base = base.copy(point_mode=best["point mode"], t_pss=float(best["t_pss (days, 0 = no cap)"]))
    tables["step2_mode_tpss"] = _mark(t, best, ["point mode", "t_pss (days, 0 = no cap)"])
    log(f"  step 2: point mode {base.point_mode}, t_pss {base.t_pss:g} -> {best['MAE']:.2f} bar")

    # 3. Ridge penalties (simplest = strongest shrinkage towards the field values)
    rows = []
    for aA in cfg["reservoir"]["alpha_well_grid"]:
        for aB in cfg["flow"]["alpha_well_grid"]:
            m, maes, _ = score(ctx, folds, base.copy(alpha_A=aA, alpha_B=aB))
            rows.append(_row(folds, maes, m, **{"alpha A (level)": aA, "alpha B (flow)": aB}))
    t = pd.DataFrame(rows)
    best = pick(t, lambda r: (-np.log10(r["alpha A (level)"]) - np.log10(r["alpha B (flow)"]),), bar)
    base = base.copy(alpha_A=float(best["alpha A (level)"]), alpha_B=float(best["alpha B (flow)"]))
    tables["step3_alphas"] = _mark(t, best, ["alpha A (level)", "alpha B (flow)"])
    log(f"  step 3: alpha A {base.alpha_A:g}, alpha B {base.alpha_B:g} -> {best['MAE']:.2f} bar")

    # 4. one shared tau, then a per-well tau only where it gains >= bar (coordinate descent)
    grid = [float(x) for x in cfg["flow"]["tau_grid_days"]]
    rows = []
    for tv in grid:
        m, maes, _ = score(ctx, folds, base.copy(tau={w: tv for w in equipped}, tau_default=tv))
        rows.append(_row(folds, maes, m, **{"tau (days)": tv}))
    ts = pd.DataFrame(rows)
    shared = float(pick(ts, lambda r: (0,), 0.0)["tau (days)"])
    tables["step4a_tau_shared"] = _mark(ts, pd.Series({"tau (days)": shared}), ["tau (days)"])
    tau = {w: shared for w in equipped}
    current = float(ts.loc[ts["tau (days)"] == shared, "MAE"].iloc[0])
    log(f"  step 4a: shared tau {shared:g} d -> {current:.2f} bar")
    rows = []
    for w in equipped:
        results = {shared: current}
        for tv in grid:
            if tv != shared:
                results[tv], _, _ = score(ctx, folds, base.copy(tau={**tau, w: tv}, tau_default=shared))
        own = min(results, key=results.get)
        gain = current - results[own]
        accept = own != shared and gain >= bar
        if accept:
            tau[w], current = own, results[own]
        rows.append({"well": w, **{f"tau {tv:g} d": results[tv] for tv in grid}, "best own tau (days)": own,
                     "gain vs shared (bar)": gain, "chosen tau (days)": tau[w]})
    tables["step4_tau"] = pd.DataFrame(rows).set_index("well")
    base = base.copy(tau=tau, tau_default=shared)
    log(f"  step 4b: tau per well {tau} -> {current:.2f} bar")

    # 5. residual GB: grid, the most regularised within bar of the best, kept only if it gains >= bar
    g = cfg["residual"]["grid"]
    rows = [_row(folds, [np.nan] * len(folds), current, model="none")]
    for d in g["max_depth"]:
        for leaf in g["min_samples_leaf"]:
            for it in g["max_iter"]:
                for l2 in g["l2_regularization"]:
                    gbp = {"max_depth": d, "min_samples_leaf": leaf, "max_iter": it, "l2_regularization": l2}
                    m, maes, _ = score(ctx, folds, base.copy(residual=True, gb=gbp))
                    rows.append(_row(folds, maes, m, model="residual GB", **gbp))
    t = pd.DataFrame(rows)
    gbt = t[t["model"] == "residual GB"]
    best = pick(gbt, lambda r: (r["max_depth"], -r["min_samples_leaf"], r["max_iter"], -r["l2_regularization"]), bar)
    gain = current - best["MAE"]
    keep = gain >= max(bar, cfg["residual"]["min_gain_bar"])
    gbp = {k: (int(best[k]) if k != "l2_regularization" else float(best[k]))
           for k in ["max_depth", "min_samples_leaf", "max_iter", "l2_regularization"]}
    chosen = t.index == (best.name if keep else 0)
    tables["step5_residual"] = t.assign(chosen=np.where(chosen, "yes", ""))
    if keep:
        base, current = base.copy(residual=True, gb=gbp), float(best["MAE"])
    log(f"  step 5: residual GB {gbp} {best['MAE']:.2f} bar (gain {gain:+.2f}) -> {'kept' if keep else 'not kept'}")

    # 6. anchor window and day type (default unless another gains >= bar)
    rows = []
    for n in cfg["validation"]["anchor_days_grid"]:
        for on in cfg["validation"]["anchor_on_grid"]:
            m, maes, _ = score(ctx, folds, base.copy(anchor_days=int(n), anchor_on=on))
            rows.append(_row(folds, maes, m, **{"anchor days": int(n), "anchor on": on}))
    t = pd.DataFrame(rows)
    default = (t["anchor days"] == base.anchor_days) & (t["anchor on"] == "all")
    m_def = float(t.loc[default, "MAE"].iloc[0])
    bi = t["MAE"].idxmin()
    best = t.loc[bi] if m_def - t.loc[bi, "MAE"] >= bar else t.loc[default].iloc[0]
    base = base.copy(anchor_days=int(best["anchor days"]), anchor_on=best["anchor on"])
    tables["step6_anchor"] = _mark(t, best, ["anchor days", "anchor on"])
    log(f"  step 6: anchor {base.anchor_days} days on {base.anchor_on} -> {best['MAE']:.2f} bar")

    final_mae, final_maes, resid = score(ctx, folds, base)
    tables["final_folds"] = pd.DataFrame({"fold": [f"{f.fraction:.0%}" for f in folds], "MAE": final_maes})
    tables["fold_residuals"] = resid
    return base, tables