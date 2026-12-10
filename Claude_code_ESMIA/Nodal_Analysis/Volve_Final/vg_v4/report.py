"""Full run of the final model (v4) against the v1 baseline.

Three chronological splits (70/30 main, 60/40 and 80/20 for robustness), comparison v1 / v4 with the same metric
code, history of every version on the 70/30 test, overfitting check, leave-one-well-out, ablation and
reconstruction. Writes results/<date>_<config hash>/ (read by the app), figures/full_series_v4.html and RESULTS.md.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from . import data, pipeline
from .config import ROOT, config_hash
from .data import TARGET
from .metrics import basic, comparison_table
from .v1_baseline import COLUMNS as V1_COLUMNS, production_days, v1_predictions

KEYS = ["well", "DATEPRD"]
METHODS = {"v1": "pred_gb", "v4": "pred_v4"}
BANDS = {"v1": ("q_low", "q_high"), "v4": ("band_low", "band_high")}
HISTORY = {"Training mean": "pred_mean", "Last value held": "pred_last", "Linear trend": "pred_trend",
           "v1 GB": "pred_gb", "v2 GB + anchor": "pred_v2", "v3 Splines + Ridge": "pred_v3",
           "Final (median of 3)": "pred_final", "v4 (final)": "pred_v4"}
HISTORY_BANDS = {"v1 GB": ("q_low", "q_high"), "v2 GB + anchor": ("v2_low", "v2_high"),
                 "Final (median of 3)": ("final_low", "final_high"), "v4 (final)": ("band_low", "band_high")}
ABLATION = {"A only (reservoir level)": "abl_A only", "A + B (tau 0.5 d)": "abl_A + B (tau 0.5 d)",
            "A + B (selected tau)": "abl_A + B (selected tau)", "+ anchor (failure mode)": "abl_+ anchor",
            "+ residual GB": "abl_+ residual"}
HISTORY_FILE = ROOT / "history" / "previous_versions_test_70_30.csv"
FIG_DIR = ROOT / "figures"


def _checksum(values: np.ndarray) -> str:
    return hashlib.sha256(np.round(np.asarray(values, float), 6).tobytes()).hexdigest()[:16]


def _app_tables(raw: pd.DataFrame, cal: pd.DataFrame, cfg: dict) -> dict:
    """Small tables of the data page: true shut-ins, gauge availability, days recovered."""
    rows = []
    for w, g in cal[cal["day_type"] == "shut-in"].sort_values("DATEPRD").groupby("well"):
        new = (g["DATEPRD"].diff().dt.days != 1).cumsum()
        for _, r in g.groupby(new):
            rows.append({"well": w, "start": r["DATEPRD"].min(), "end": r["DATEPRD"].max(), "days": len(r)})
    shutins = pd.DataFrame(rows)

    days = production_days(raw, cfg)
    avail = days[["well", "DATEPRD", "valid"]]
    valid = days[days["valid"]]
    summary = days.groupby("well").agg(producing_days=("DATEPRD", "size"))
    summary["valid_days"] = valid.groupby("well").size().reindex(summary.index).fillna(0).astype(int)
    summary["first_valid"] = valid.groupby("well")["DATEPRD"].min()
    summary["last_valid"] = valid.groupby("well")["DATEPRD"].max()
    summary["missing_days"] = summary["producing_days"] - summary["valid_days"]

    has = cal[cal[TARGET].notna()]
    rec = pd.DataFrame({
        "full days (v1)": has[has["day_type"] == "production"].groupby("well").size(),
        "shut-in days with BHP": has[has["day_type"] == "shut-in"].groupby("well").size(),
        "partial days with BHP": has[has["day_type"] == "partial"].groupby("well").size(),
        "median BHP full days (bar)": has[has["day_type"] == "production"].groupby("well")[TARGET].median(),
        "median BHP shut-in days (bar)": has[has["day_type"] == "shut-in"].groupby("well")[TARGET].median(),
    }).fillna(0)
    op = raw[(raw["WELL_TYPE"] == "OP") & raw["well"].isin(rec.index)]
    whp = {"median WHP shut-in days (bar)": float(op.loc[op["ON_STREAM_HRS"] == 0, "AVG_WHP_P"].median()),
           "median WHP full days (bar)": float(op.loc[op["ON_STREAM_HRS"] >= 23, "AVG_WHP_P"].median())}
    return {"shutins": shutins, "gauge_availability": avail, "gauge_summary": summary, "recovered_days": rec,
            "whp": whp}


def full_run(cfg: dict, out: Path, log=print) -> dict:
    t0 = time.time()
    raw, cal0, events, S = pipeline.base_data(cfg)
    log(f"[{time.time() - t0:5.1f} s] calendar and flow terms ready ({len(cal0):,} days)")
    leak = pipeline.leakage_check(raw, cfg)
    log(f"[{time.time() - t0:5.1f} s] leakage check {'passed' if leak['passed'] else 'FAILED'}")
    shares = [cfg["split"]["main_share"]] + list(cfg["split"]["robustness_shares"])
    runs, v1, v1_in = {}, {}, {}
    for share in shares:
        log(f"[{time.time() - t0:5.1f} s] split {share:.0%}/{1 - share:.0%}: simulated failures, selection and fit")
        runs[share] = pipeline.run_split(cfg, raw, cal0, S, share, log)
        v1[share], v1_in[share] = v1_predictions(raw, cfg, share)
    main = runs[shares[0]]
    history = pd.read_csv(HISTORY_FILE, parse_dates=["DATEPRD"])

    def with_v1(share: float) -> pd.DataFrame:
        return runs[share]["test"].merge(v1[share][KEYS + V1_COLUMNS], on=KEYS, how="left")

    # ---- main comparison: the 1,606 production test days of every version, and the clean ones ----
    test = with_v1(shares[0]).merge(history, on=KEYS, how="left")
    n_v1 = len(data.main_test_rows(raw, cfg, shares[0]))
    prod = test[(test["day_type"] == "production") & test[TARGET].notna()]
    assert len(prod) == n_v1, "production test days differ from the v1 ones"
    clean = prod[prod["score_ok"]]
    all_days = test[test["score_ok"]]
    m_all = comparison_table(prod, all_days, METHODS, BANDS)
    m_clean = comparison_table(clean, all_days, METHODS, BANDS)
    hist = comparison_table(clean, all_days, HISTORY, HISTORY_BANDS)

    per_well = pd.DataFrame([{"well": w, "method": name, **basic(g, col)}
                             for w, g in clean.groupby("well") for name, col in {**METHODS, "Last value held": "pred_last"}.items()])
    edges = cfg["report"]["horizon_bins_days"]
    labels = [f"{a}-{b} d" for a, b in zip(edges[:-1], edges[1:])] + [f"> {edges[-1]} d"]
    hb = pd.cut(clean["horizon"], edges + [10 ** 6], right=False, labels=labels)
    horizon = pd.DataFrame({name: (clean[col] - clean[TARGET]).abs().groupby(hb, observed=False).mean()
                            for name, col in METHODS.items()})
    horizon.insert(0, "days", clean.groupby(hb, observed=False).size())
    ablation = pd.DataFrame({name: {"MAE clean production days": basic(clean, col)["MAE (bar)"],
                                    "bias (bar)": basic(clean, col)["bias (bar)"],
                                    "MAE all scored test days": basic(all_days, col)["MAE (bar)"],
                                    **{f"MAE {w}": basic(clean[clean["well"] == w], col)["MAE (bar)"]
                                       for w in sorted(clean["well"].unique())}}
                             for name, col in ABLATION.items()}).T

    # ---- robustness and overfitting on the three splits ----
    rob_rows, over_rows = [], []
    for share in shares:
        t = with_v1(share)
        pc = t[(t["day_type"] == "production") & t[TARGET].notna() & t["score_ok"]]
        lab = f"{share:.0%}/{1 - share:.0%}"
        for name, col in {**METHODS, "Last value held": "pred_last"}.items():
            rob_rows.append({"method": name, "split": lab, "days": len(pc), **basic(pc, col)})
        ov = runs[share]["overfitting"].loc["all wells"]
        ins = v1_in[share]
        over_rows += [{"split": lab, "model": "v1", "in-sample (train)": float((ins["pred_gb"] - ins[TARGET]).abs().mean()),
                       "simulated failures (validation)": np.nan, "test": basic(pc, "pred_gb")["MAE (bar)"]},
                      {"split": lab, "model": "v4", "in-sample (train)": ov["in-sample (train)"],
                       "simulated failures (validation)": ov["simulated failures (validation)"],
                       "test": ov["test"]}]
    rob_long = pd.DataFrame(rob_rows)
    rob = rob_long.pivot(index="method", columns="split", values="MAE (bar)")
    rob = rob[[f"{s:.0%}/{1 - s:.0%}" for s in sorted(shares)]]
    rob["mean"] = rob.mean(axis=1)
    rob["std"] = rob.iloc[:, :len(shares)].std(axis=1)
    rob = rob.loc[["v1", "v4", "Last value held"]]
    over = pd.DataFrame(over_rows)
    over["test / in-sample"] = over["test"] / over["in-sample (train)"]
    ins = v1_in[shares[0]]
    over_well = main["overfitting"].rename(columns=lambda c: f"v4 {c}")
    over_well.insert(0, "v1 test", clean.assign(e=(clean["pred_gb"] - clean[TARGET]).abs()).groupby("well")["e"].mean())
    over_well.insert(0, "v1 in-sample (train)", (ins["pred_gb"] - ins[TARGET]).abs().groupby(ins["well"]).mean())
    over_well.loc["all wells", ["v1 in-sample (train)", "v1 test"]] = [
        float((ins["pred_gb"] - ins[TARGET]).abs().mean()), basic(clean, "pred_gb")["MAE (bar)"]]

    lowo, lowo_preds = pipeline.leave_one_well_out(main)
    rec = pipeline.reconstruct(main)
    life = pipeline.life_series(main)
    app = _app_tables(raw, main["cal"], cfg)
    log(f"[{time.time() - t0:5.1f} s] comparison, robustness, overfitting, leave-one-well-out and reconstruction done")

    # ---- model description ----
    fitted, st = main["fitted"], main["settings"]
    coef = pd.DataFrame({
        "tau (days)": {w: st.tau_of(w) for w in main["boundary"].index},
        "p0 (bar)": fitted.level.p0, "a (bar per 1e6 Sm3)": fitted.level.a,
        "m (bar per 1000 Sm3/d per log unit)": fitted.flow.coef["S"],
        **{f"{k} coefficient": v for k, v in fitted.flow.coef.items() if k != "S"},
        "anchor offset (bar)": main["offsets"],
        "shut-in points used": fitted.level.n_points}).loc[sorted(main["boundary"].index)]
    settings = {"point mode": st.point_mode, "t_pss (days, 0 = no cap)": st.t_pss, "flow form": st.flow_form,
                "rate term": st.rate_term, "wellhead term": st.wellhead, "alpha A": st.alpha_A, "alpha B": st.alpha_B,
                "tau per well": st.tau, "tau never-equipped": st.tau_default, "residual GB kept": st.residual,
                "residual GB params": st.gb if st.residual else {}, "anchor days": st.anchor_days,
                "anchor on": st.anchor_on, "parsimony bar": cfg["selection"]["parsimony_bar"],
                "voidage coefficient b": fitted.level.b, "field slope a": fitted.level.a_field,
                "sign corrections": fitted.flow.corrections}

    # ---- save ----
    out.mkdir(parents=True, exist_ok=True)
    files = {"test_series.csv": test, "life.csv": life, "reconstruction.csv": rec,
             "shutin_points_used.csv": fitted.points, "shutin_points_raw.csv": main["points_raw"],
             "metrics_per_well.csv": per_well, "robustness_long.csv": rob_long, "overfitting_splits.csv": over,
             "leave_one_well_out_series.csv": lowo_preds, "band.csv": main["band"],
             "shutins.csv": app["shutins"], "gauge_availability.csv": app["gauge_availability"]}
    for name, frame in files.items():
        frame.to_csv(out / name, index=False)
    indexed = {"coefficients.csv": coef, "metrics_1606.csv": m_all, "metrics_clean.csv": m_clean,
               "history.csv": hist, "error_by_horizon.csv": horizon, "ablation.csv": ablation,
               "robustness.csv": rob, "overfitting.csv": over_well, "leave_one_well_out.csv": lowo,
               "gauge_summary.csv": app["gauge_summary"], "recovered_days.csv": app["recovered_days"]}
    for name, frame in indexed.items():
        frame.to_csv(out / name)
    from .quality import flag_table
    flag_table(main["cal"]).to_csv(out / "flags.csv")
    drops = main["drops"].copy()
    drops["index"] = drops["index"].map(lambda v: " ".join(map(str, v)))
    drops.to_csv(out / "isolated_drops.csv", index=False)
    for name, tab in main["tables"].items():
        if name != "fold_residuals":
            tab.to_csv(out / f"validation_{name}.csv", index=name == "step4_tau")
    meta = {"created": time.strftime("%Y-%m-%d %H:%M"), "config_hash": config_hash(cfg),
            "run_seconds": round(time.time() - t0, 1), "settings": settings, "thresholds": main["thresholds"],
            "n_v1": n_v1, "n_clean": len(clean), "flagged_main_days": [
                f"{w} {d:%Y-%m-%d} ({b:.0f} bar)" for w, d, b in
                zip(prod.loc[~prod["score_ok"], "well"], prod.loc[~prod["score_ok"], "DATEPRD"],
                    prod.loc[~prod["score_ok"], TARGET])],
            "validation_mae": float(main["tables"]["final_folds"]["MAE"].mean()),
            "prediction_checksum": _checksum(test["pred_v4"].to_numpy()),
            "leakage": leak, "whp_medians": app["whp"],
            "robustness_settings": {f"{s:.0%}": {"flow form": runs[s]["settings"].flow_form,
                                                 "point mode": runs[s]["settings"].point_mode,
                                                 "residual": runs[s]["settings"].residual,
                                                 "tau": runs[s]["settings"].tau,
                                                 "anchor": f"{runs[s]['settings'].anchor_days} d {runs[s]['settings'].anchor_on}"}
                                    for s in shares},
            "boundary": {w: f"{d:%Y-%m-%d}" for w, d in main["boundary"].items()}}
    (out / "meta.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    (out / "config_v4.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    write_full_series_html(life, fitted.points, rec)
    write_results_md(meta, m_all, m_clean, hist, rob, over, lowo, ablation, horizon)
    log(f"[{time.time() - t0:5.1f} s] saved to {out}")
    return {"meta": meta, "m_clean": m_clean, "history": hist, "robustness": rob, "overfitting": over, "lowo": lowo}


def write_full_series_html(life: pd.DataFrame, points: pd.DataFrame, rec: pd.DataFrame) -> None:
    """Heavy interactive figure (every day of every well, one well at a time through a dropdown), opened
    inside Streamlit: measured BHP, v4, reservoir level, shut-in points and reconstruction."""
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig = go.Figure()
    wells = sorted(life["well"].unique()) + ["F-5"]
    owner = []
    for w in wells:
        lw = life[life["well"] == w].sort_values("DATEPRD")
        rw = rec[rec["well"] == w].sort_values("DATEPRD")
        pw = points[points["well"] == w]
        traces = [
            go.Scattergl(x=lw["DATEPRD"], y=lw[TARGET].where(lw["full_ok"]), mode="markers", name="measured BHP",
                         marker=dict(size=3, color="#FFFFFF")),
            go.Scattergl(x=lw["DATEPRD"], y=lw[TARGET].where(lw[TARGET].notna() & ~lw["full_ok"]), mode="markers",
                         name="flagged measurement", marker=dict(size=6, color="#F87171", symbol="x")),
            go.Scattergl(x=lw["DATEPRD"], y=lw["pred_v4"].where(lw["split"] == "train"), mode="lines",
                         name="v4 in-sample (before failure)", line=dict(color="#94A3B8", width=1)),
            go.Scattergl(x=lw["DATEPRD"], y=lw["pred_v4"].where(lw["split"] == "test"), mode="lines",
                         name="v4 after simulated failure", line=dict(color="#22D3EE", width=2)),
            go.Scattergl(x=lw["DATEPRD"], y=lw["p_res"], mode="lines", name="reservoir level P_res",
                         line=dict(color="#FACC15", width=1.5, dash="dash")),
            go.Scattergl(x=pw["point date"] if len(pw) else [], y=pw["p_res"] if len(pw) else [],
                         mode="markers", name="shut-in points (A)", marker=dict(size=9, color="#FACC15", symbol="diamond")),
            go.Scattergl(x=rw["DATEPRD"], y=rw["pred"], mode="lines", name="reconstruction",
                         line=dict(color="#A78BFA", width=2)),
        ]
        for tr in traces:
            tr.visible = w == wells[0]
            fig.add_trace(tr)
            owner.append(w)
    buttons = [dict(label=w, method="update", args=[{"visible": [o == w for o in owner]}, {"title": f"{w} – whole life"}])
               for w in wells]
    fig.update_layout(template="plotly_dark", height=620, title=f"{wells[0]} – whole life",
                      updatemenus=[dict(buttons=buttons, direction="down", x=0.0, y=1.12, xanchor="left")],
                      xaxis_title="Date", yaxis_title="Downhole pressure (bar)", legend=dict(orientation="h", y=-0.15))
    fig.write_html(FIG_DIR / "full_series_v4.html", include_plotlyjs=True, full_html=True)


def _md(df: pd.DataFrame, fmt: str = "{:.2f}") -> str:
    cols = list(df.columns)
    lines = ["| | " + " | ".join(map(str, cols)) + " |", "|---" * (len(cols) + 1) + "|"]
    for idx, row in df.iterrows():
        cells = ["–" if pd.isna(v) else (fmt.format(v) if isinstance(v, (float, np.floating)) else str(v)) for v in row]
        lines.append(f"| {idx} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_results_md(meta, m_all, m_clean, hist, rob, over, lowo, ablation, horizon) -> None:
    show = ["MAE (bar)", "RMSE (bar)", "bias (bar)", "Total-variation ratio", "MAE production days",
            "MAE partial days", "MAE restart days", "MAE shut-in days", "Band coverage (target 80 %)"]
    text = [
        "# Volve virtual downhole gauge – final results (v4 against the v1 baseline)", "",
        f"Generated by `python run_v4.py` on {meta['created']} (config hash `{meta['config_hash']}`, "
        f"{meta['run_seconds']:.0f} s, prediction checksum `{meta['prediction_checksum']}`). Same chronological split "
        "per well for every version; every v4 setting chosen on gauge failures simulated inside the training period.", "",
        f"## 1. v1 against v4 – {meta['n_v1']:,} production test days (70/30)", "", _md(m_all[show]), "",
        f"## 2. v1 against v4 – {meta['n_clean']:,} clean production test days", "", _md(m_clean[show]), "",
        "## 3. History of the versions (70/30, clean production days)", "",
        _md(hist[["MAE (bar)", "bias (bar)", "Total-variation ratio", "Band coverage (target 80 %)"]]), "",
        "## 4. Robustness – MAE on clean production test days (bar)", "", _md(rob), "",
        "## 5. Overfitting check – MAE on production days (bar)", "", _md(over.set_index(["split", "model"])), "",
        "## 6. Leave-one-well-out (never-equipped mode, no anchor)", "", _md(lowo), "",
        "## 7. Ablation (70/30)", "", _md(ablation), "",
        "## 8. Error against the horizon since the failure (clean production days)", "", _md(horizon), "",
        f"Chosen settings: `{json.dumps(meta['settings'], default=str)}`",
    ]
    (ROOT / "RESULTS.md").write_text("\n".join(text), encoding="utf-8")
