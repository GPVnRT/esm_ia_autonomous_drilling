"""Before / after report: what the cleaning and the new data change, and what data is still missing.

"Before" = the first version of the project: Volve workbook only, Theo's filter (vg_model.py: producer,
>= 23 h, oil > 0, BHP > 50 bar) and Theo's 10 surface features.
"After"  = clean targets (gauge "live", full day) + the new features and external sources
(data_prep/build_datasets.py).

Run from Claude_code_ESMIA/Nodal_Analysis (after data_prep/build_datasets.py):
    .venv/bin/python reports/make_report_02b_before_after.py
Output: reports/02b_before_after_data.html (self-contained, plots embedded)
"""

from __future__ import annotations

import base64
import html
import io
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import HistGradientBoostingRegressor  # noqa: E402
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_report_02 import CSS as BASE_CSS  # noqa: E402

DATA = HERE.parents[2] / "database_drilling" / "processed" / "nodal_analysis"
OUT = HERE / "02b_before_after_data.html"

PRODUCERS = ["F-1 C", "F-11", "F-12", "F-14", "F-15 D"]
BEFORE_C, AFTER_C, NEW_C = "#c0504d", "#2e7d32", "#1f5fa8"
plt.rcParams.update({"figure.dpi": 100, "axes.grid": True, "grid.alpha": 0.3, "axes.spines.top": False,
                     "axes.spines.right": False, "legend.fontsize": 8})

THEO_FEATS = ["whp", "wht", "choke", "dp_choke", "oil", "water", "gas", "liquid", "wct", "gor"]
NEW_FEATS = ["days_on_production", "cum_oil", "cum_water", "field_wi_total_sum_90d", "field_cum_voidage_surface",
             "hydro_grad_bar_per_km", "td_tvd_m", "norne_vlp_bhp"]
LABELS = {
    "whp": "WHP", "wht": "WHT", "choke": "choke", "dp_choke": "ΔP choke", "oil": "oil volume", "water": "water volume",
    "gas": "gas volume", "liquid": "liquid volume", "wct": "water cut", "gor": "GOR",
    "gor_blanked": "GOR (allocated months blanked)", "days_on_production": "well age (days)",
    "cum_oil": "cumulative oil", "cum_water": "cumulative water", "field_wi_total_sum_90d": "injection, last 90 d",
    "field_cum_voidage_surface": "cumulative voidage", "hydro_grad_bar_per_km": "hydrostatic gradient",
    "td_tvd_m": "TD TVD (Sodir)", "norne_vlp_bhp": "Norne VLP BHP",
}
GB_PARAMS = dict(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=20, l2_regularization=1.0,
                 early_stopping=False, categorical_features="from_dtype", random_state=42)  # = vg_model.GB_PARAMS


def png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return f'<img src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}" alt="">'


def table(df: pd.DataFrame, fmt: str = "{:.2f}") -> str:
    return df.to_html(classes="dataframe", float_format=lambda v: fmt.format(v), na_rep="—", escape=False)


def load() -> pd.DataFrame:
    d = pd.read_csv(DATA / "volve_daily_all_flagged.csv", parse_dates=["date"], low_memory=False)
    d = d[d["well"].isin(PRODUCERS)].copy()
    d["liquid"] = d["oil"] + d["water"]
    d["gor_blanked"] = d["gor"].where(~d["gor_common_ratio"].astype(bool))
    d["dp"] = d["dhp"] - d["whp"]
    return d


def spearman_within(df: pd.DataFrame, feats: list[str], target: str) -> pd.DataFrame:
    """Per-well Spearman correlation of each feature with the target (rows = wells)."""
    return pd.DataFrame({w: g[feats + [target]].corr("spearman")[target].drop(target)
                         for w, g in df.groupby("well")}).T.reindex(PRODUCERS)


# ---------------------------------------------------------------------------------------------
def section_inventory(d: pd.DataFrame, before: pd.DataFrame, after: pd.DataFrame) -> str:
    inv = pd.DataFrame([
        ["Sources", "Volve production workbook", "+ ser-arthur's gauge classes, Sodir FactPages, Volve drilling logs, "
         "Norne VFP (VLP) tables, Petrobras 3W"],
        ["BHP target days (5 producers)", f"{len(before):,}", f"{len(after):,}"],
        ["Rule for a target day", "producer, ≥ 23 h, oil > 0, BHP > 50 bar",
         "producer, full day (≥ 23.5 h), gauge <b>live</b>, volumes OK, BHP > WHP"],
        ["Features for a BHP model", "10 surface measurements + well", "18 (+ well age, cumulative oil/water, field "
         "injection 90 d, cumulative voidage, hydrostatic gradient, TD TVD, Norne VLP BHP)"],
        ["GOR", "used as measured", "flagged when booked with one field-wide ratio (can be blanked)"],
        ["Well depths / trajectories", "none", "Sodir TD MD/TVD for 7 wells; MD→TVD for F-14, F-5, F-15"],
        ["Fluids", "none", "Sodir DSTs: oil 0.87–0.90 g/cm³, GOR 72–98, gas gravity 0.74, 111 °C"],
        ["Reservoir pressure (IPR)", "none", "588 shut-in readings, 'stabilised' flag, last Pr before each day"],
        ["Physics reference (VLP)", "none", "Norne Prosper VLP curves, 10 wells, 136,980 points"],
        ["Other wells, other operator", "none", "3W: 204 h of 1-min downhole + tree pressure, 4 wells, 4 productivity-loss events"],
    ], columns=["", "Before (first version)", "After (now)"]).set_index("")

    removed = before.index.difference(after.index)
    rm = d.loc[removed]
    why = rm["bhp_status"].value_counts().rename("days").to_frame()
    why["BHP range (bar)"] = rm.groupby("bhp_status")["dhp"].agg(lambda s: f"{s.min():.0f}–{s.max():.0f}")
    added = after.index.difference(before.index)

    fig, axs = plt.subplots(1, 2, figsize=(15, 4.2), gridspec_kw={"width_ratios": [1, 1.6]})
    n = pd.DataFrame({"before": before.groupby("well").size(), "after": after.groupby("well").size()}).reindex(PRODUCERS)
    n.plot.bar(ax=axs[0], color=[BEFORE_C, AFTER_C], rot=0)
    axs[0].set(title="BHP target days per well", ylabel="days")
    pos = np.arange(len(PRODUCERS))
    for k, (df, c, off) in enumerate([(before, BEFORE_C, -0.18), (after, AFTER_C, 0.18)]):
        bp = axs[1].boxplot([df.loc[df["well"] == w, "dhp"] for w in PRODUCERS], positions=pos + off, widths=0.32,
                            patch_artist=True, flierprops=dict(marker=".", markersize=3, markeredgecolor=c))
        for b in bp["boxes"]:
            b.set(facecolor=c, alpha=0.35, edgecolor=c)
    axs[1].set_xticks(pos, PRODUCERS)
    axs[1].set(title="BHP of the target days: before (red) vs after (green)", ylabel="BHP (bar)")
    plt.tight_layout()

    return f"""
<h2>1 · What data was added</h2>
<div class="card"><h3>Before vs after, in one table</h3>
<p class="take"><b>In short:</b> before, one workbook and a simple filter. After, the same workbook with untrustworthy
readings removed, 8 new features, and four new sources that give depth, fluids, reservoir pressure and physics (VLP curves).</p>
{table(inv)}</div>
<div class="card"><h3>Which target days changed</h3>
<p class="what">{len(removed)} days were targets before and are rejected now; {len(added)} day(s) are new targets.
The rejected days and their BHP range:</p>
{table(why, "{:.0f}")}
<p class="take"><b>Takeaway:</b> few days (≈ 2 %), but they are the worst ones: partial gauge outages read BHP 100–150 bar
too low, frozen gauges repeat yesterday's value. For a model they are wrong "truth".</p>
{png(fig)}</div>"""


def section_timeseries(d: pd.DataFrame, before: pd.DataFrame, after: pd.DataFrame) -> str:
    rm = before.loc[before.index.difference(after.index)]
    fig, axs = plt.subplots(2, 1, figsize=(14, 7))
    for ax, w in zip(axs, ["F-14", "F-12"]):
        a, r = after[after["well"] == w], rm[rm["well"] == w]
        ax.scatter(a["date"], a["dhp"], s=3, c=AFTER_C, label="kept (before and after)")
        ax.scatter(r["date"], r["dhp"], s=40, marker="x", c=BEFORE_C, label="target before, rejected now")
        ax.set(title=f"{w}: BHP target days", ylabel="BHP (bar)")
        ax.legend(loc="lower left")
    plt.tight_layout()
    return f"""
<div class="card"><h3>Where the rejected days sit</h3>
<p class="what">Green = target days kept; red crosses = target days before, rejected now.</p>
<p class="take"><b>Takeaway:</b> the crosses far below the green line are sensor faults, not reservoir behaviour.</p>
{png(fig)}</div>"""


def section_correlations(before: pd.DataFrame, after: pd.DataFrame) -> tuple[str, dict]:
    feats_after = THEO_FEATS + ["gor_blanked"] + NEW_FEATS
    sb = spearman_within(before, THEO_FEATS, "dhp")
    sa = spearman_within(after, feats_after, "dhp")
    pb = before[THEO_FEATS + ["dhp"]].corr("pearson")["dhp"].drop("dhp")
    pa = after[feats_after + ["dhp"]].corr("pearson")["dhp"].drop("dhp")
    summ = pd.DataFrame({
        "within-well |Spearman| before": sb.abs().median(),
        "within-well |Spearman| after": sa.abs().median(),
        "pooled Pearson before": pb, "pooled Pearson after": pa,
    }).reindex(feats_after)
    summ = summ.sort_values("within-well |Spearman| after", ascending=True)

    fig, axs = plt.subplots(1, 2, figsize=(15, 7.5), sharey=True)
    y = np.arange(len(summ))
    for ax, (b, a, title) in zip(axs, [("within-well |Spearman| before", "within-well |Spearman| after",
                                        "Link with BHP inside each well (median |Spearman|)"),
                                       ("pooled Pearson before", "pooled Pearson after",
                                        "Linear link with BHP, all wells pooled (Pearson)")]):
        new = summ[b].isna()
        ax.barh(y - 0.2, summ[b], height=0.38, color=BEFORE_C, label="before (Theo's target days)")
        ax.barh(y + 0.2, summ[a], height=0.38, color=np.where(new, NEW_C, AFTER_C), label="after (clean days)")
        ax.axvline(0, color="k", lw=0.6)
        ax.set_title(title)
    axs[0].set_yticks(y, [LABELS.get(f, f) + (" ★" if summ.loc[f].iloc[0] != summ.loc[f].iloc[0] else "")
                          for f in summ.index])
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (BEFORE_C, AFTER_C, NEW_C)]
    axs[1].legend(handles, ["before", "after, same feature", "after, new feature (★)"], loc="lower right")
    plt.tight_layout()

    # per-well Pearson change for Theo's features (where outliers bite)
    pw_b = pd.DataFrame({w: g[THEO_FEATS + ["dhp"]].corr()["dhp"].drop("dhp") for w, g in before.groupby("well")}).T
    pw_a = pd.DataFrame({w: g[THEO_FEATS + ["dhp"]].corr()["dhp"].drop("dhp") for w, g in after.groupby("well")}).T
    diff = (pw_a - pw_b).reindex(PRODUCERS)
    fig2, ax = plt.subplots(figsize=(12, 3.4))
    im = ax.imshow(diff.values, cmap="PuOr", vmin=-0.3, vmax=0.3, aspect="auto")
    ax.set_xticks(range(diff.shape[1]), [LABELS[c] for c in diff.columns], rotation=30, ha="right")
    ax.set_yticks(range(len(PRODUCERS)), PRODUCERS)
    for i in range(diff.shape[0]):
        for j in range(diff.shape[1]):
            ax.text(j, i, f"{diff.values[i, j]:+.2f}", ha="center", va="center", fontsize=8)
    ax.grid(False)
    ax.set_title("Change in Pearson correlation with BHP inside each well (after − before), same features")
    fig2.colorbar(im, ax=ax, shrink=0.8)

    big = diff.abs().stack().sort_values(ascending=False).head(3)
    big_txt = ", ".join(f"{w} / {LABELS[f]} ({diff.loc[w, f]:+.2f})" for (w, f), _ in big.items())

    # BHP - WHP (VLP part) vs water cut: before vs after
    rows = []
    for w in PRODUCERS:
        r = {"well": w}
        for name, df in (("before", before), ("after", after)):
            g = df[df["well"] == w].dropna(subset=["wct", "dp"])
            slope, icpt = np.polyfit(g["wct"], g["dp"], 1)
            resid = g["dp"] - (icpt + slope * g["wct"])
            r[f"slope {name} (bar/WCT)"] = slope
            r[f"fit R² {name}"] = 1 - resid.var() / g["dp"].var()
            r[f"Pearson {name}"] = g[["wct", "dp"]].corr().iloc[0, 1]
        rows.append(r)
    vlp = pd.DataFrame(rows).set_index("well")

    gor_b = sb["gor"].abs().median()
    gor_a = sa["gor_blanked"].abs().median()
    facts = {"gor_b": gor_b, "gor_a": gor_a, "vlp": vlp, "summ": summ}
    out = f"""
<h2>2 · What it changes in the correlations</h2>
<div class="card"><h3>Correlation of each feature with BHP, before vs after</h3>
<p class="what">Left: strength of the link <i>inside</i> each well (median over the 5 wells of |Spearman|, robust to outliers).
Right: Pearson (linear, sensitive to outliers) with all wells pooled. Blue bars ★ = features that did not exist before.
TD TVD is constant inside a well, so it only has a pooled value.</p>
<p class="take"><b>Takeaway:</b> for the features that existed before, the correlations barely move: the cleaning removes
only ≈ 2 % of days. What changes is <b>what we can correlate with</b>: the Norne VLP BHP becomes the strongest single
predictor (≈ 0.8 inside wells), ahead of water cut and the hydrostatic gradient (≈ 0.5).</p>
{png(fig)}
{table(summ.iloc[::-1])}</div>
<div class="card"><h3>Where the cleaning moves the correlations</h3>
<p class="what">After − before, Pearson correlation with BHP, inside each well. Purple = stronger after, orange = weaker.</p>
<p class="take"><b>Takeaway:</b> the biggest shifts are {html.escape(big_txt)}. Pearson reacts because a few 100-bar
outliers weigh a lot in a linear fit; the ranking-based Spearman hardly changes.</p>
{png(fig2)}</div>
<div class="card"><h3>The VLP part (BHP − WHP) against water cut</h3>
<p class="what">Linear fit of BHP − WHP on water cut, per well, before and after. Physics expects a slope of 40–100 bar.</p>
<p class="take"><b>Takeaway:</b> the slopes stay inside the physics band in both versions (51–85 bar). The cleaning
tightens the fit only where the gauge faults were: F-14, R² {vlp.loc["F-14", "fit R² before"]:.2f} →
{vlp.loc["F-14", "fit R² after"]:.2f}. The other wells don't change.</p>
{table(vlp)}</div>"""
    return out, facts


def section_benchmark(d: pd.DataFrame) -> tuple[str, pd.DataFrame]:
    clean = d[d["bhp_target_ok"]]
    split = clean.groupby("well")["date"].apply(lambda s: s.sort_values().iloc[int(round(0.7 * len(s)))])
    d = d.assign(is_test=d["date"] >= d["well"].map(split))
    test = d[d["is_test"] & d["bhp_target_ok"]]
    feats_d = [c if c != "gor" else "gor_blanked" for c in THEO_FEATS] + NEW_FEATS[:-1]
    cases = {
        "Before: Theo filter + Theo features": (d["theo_target_ok"], THEO_FEATS),
        "Clean targets": (d["bhp_target_ok"], THEO_FEATS),
        "+ new features": (d["bhp_target_ok"], THEO_FEATS + NEW_FEATS[:-1]),
        "+ GOR blanked when allocated": (d["bhp_target_ok"], feats_d),
        "+ Norne VLP feature": (d["bhp_target_ok"], feats_d + ["norne_vlp_bhp"]),
    }
    rows, per_well = [], {}
    for name, (mask, feats) in cases.items():
        tr = d[mask & ~d["is_test"]]
        X = lambda df: df[feats].assign(well=pd.Categorical(df["well"], categories=PRODUCERS))  # noqa: E731
        p = HistGradientBoostingRegressor(**GB_PARAMS).fit(X(tr), tr["dhp"]).predict(X(test))
        rows.append({"case": name, "train days": len(tr), "MAE (bar)": mean_absolute_error(test["dhp"], p),
                     "RMSE (bar)": mean_squared_error(test["dhp"], p) ** 0.5, "R²": r2_score(test["dhp"], p)})
        per_well[name] = pd.Series(np.abs(p - test["dhp"].to_numpy()), index=test.index).groupby(test["well"]).mean()
    bench = pd.DataFrame(rows).set_index("case")
    pw = pd.DataFrame(per_well).T[PRODUCERS]

    fig, axs = plt.subplots(1, 2, figsize=(15, 4.2))
    colors = [BEFORE_C, "#a5d6a7", "#66bb6a", AFTER_C, NEW_C]
    axs[0].barh(bench.index[::-1], bench["MAE (bar)"][::-1], color=colors[::-1])
    for i, v in enumerate(bench["MAE (bar)"][::-1]):
        axs[0].text(v + 0.1, i, f"{v:.2f}", va="center", fontsize=9)
    axs[0].set(xlabel="MAE on the same clean test days (bar)", title="Model error, step by step")
    pw.T.plot.bar(ax=axs[1], rot=0, color=colors)
    axs[1].set(ylabel="MAE (bar)", title="Per well")
    plt.tight_layout()
    out = f"""
<h2>3 · What it changes for a model</h2>
<div class="card"><h3>Theo's gradient boosting, before vs after</h3>
<p class="what">Same model settings as <code>vg_model.py</code>; per well, first 70 % of clean days to train, last 30 % to test
(like a gauge failure). Every case is scored on the <b>same</b> clean test days: only the training data changes.</p>
<p class="take"><b>Takeaway:</b> MAE {bench['MAE (bar)'].iloc[0]:.2f} → {bench['MAE (bar)'].iloc[3]:.2f} bar
({(bench['MAE (bar)'].iloc[3] / bench['MAE (bar)'].iloc[0] - 1) * 100:+.0f} %). The Norne VLP feature helps F-1 C, F-12 and
F-14 but hurts F-11 and F-15 D: overall a draw. One split, one seed: gaps under ≈ 0.5 bar are noise.</p>
{png(fig)}{table(bench)}{table(pw, "{:.1f}")}</div>"""
    return out, bench


def section_missing() -> str:
    miss = pd.DataFrame([
        ["Gauge depth (TVD) of each producer", "Turns the hydrostatic proxy into the real ρ·g·h term; the key to "
         "predicting a well the model has never seen (today: R² < 0)", "Volve Data Village (Databricks): completion "
         "reports / well schematics", "★★★"],
        ["Tubing inner diameter, completion design", "Friction term of the VLP (rate²/ID⁵)", "Data Village: completion "
         "reports, EDM well technical data", "★★★"],
        ["PVT report (bubble point, Bo, Rs, viscosity)", "True mixture density downhole; Vogel IPR below Pb; voidage in "
         "reservoir volumes", "Data Village: PVT / fluid reports, Eclipse model PVT tables", "★★★"],
        ["Volve's own VFP (VLP) tables", "Replace the Norne VLP feature by Volve's own curves: physics prior without the "
         "25–66 bar offset", "Data Village: Eclipse reservoir model (look for VFPPROD)", "★★"],
        ["Surveys of F-1 C, F-11 B, F-12, F-15 D", "MD→TVD for every producer (only F-14, F-5, F-15 now)",
         "Data Village: well technical data / directional surveys", "★★"],
        ["Well tests, PLT, build-ups", "Reservoir pressure, PI and skin per well: the IPR side", "Data Village: well test "
         "reports", "★★"],
        ["Measured (test-separator) gas per well", "Replace the allocated GOR, so GOR means something per well",
         "Data Village: production reports (to check)", "★"],
        ["Injector → producer connectivity", "Which injector supports which producer (fault blocks): better "
         "injection → WOR model", "Data Village: reservoir model / geology reports", "★"],
    ], columns=["Missing data", "What it would bring", "Where", "Priority"]).set_index("Missing data")
    return f"""
<h2>4 · What data is still missing</h2>
<div class="card"><h3>To add next (all in the Volve Data Village, via Databricks Marketplace)</h3>
<p class="what">How to get it: Databricks account (university e-mail) → Marketplace → provider Equinor → Volve → "Get instant
access" → wait up to 1 h for the catalog. Then add the files to <code>data_prep/download_external.py</code>.</p>
{table(miss)}
<p class="take"><b>Takeaway:</b> the three ★★★ items are what a physics-based VLP needs. With them, BHP = WHP +
ρ(water cut, GOR, PVT)·g·TVD + friction(rate, tubing ID) can be computed for every well, including F-5 which never had a gauge.</p></div>"""


def section_howto() -> str:
    snippet = html.escape('''from pathlib import Path
import matplotlib.pyplot as plt
import pandas as pd

DATA = Path("../../database_drilling/processed/nodal_analysis")      # from Nodal_Analysis/
d = pd.read_csv(DATA / "volve_bhp_model_ready.csv", parse_dates=["date"])   # clean target days only
# all days, with flags:  pd.read_csv(DATA / "volve_daily_all_flagged.csv", parse_dates=["date"], low_memory=False)

fig, ax = plt.subplots(figsize=(8, 5))
for well, g in d.groupby("well"):
    ax.scatter(g["wct"], g["dhp"] - g["whp"], s=3, label=well)
ax.set(xlabel="water cut", ylabel="BHP − WHP (bar)")
ax.legend()''')
    return f"""
<h2>5 · How to make new plots</h2>
<div class="card"><h3>Recipe</h3>
<ol>
<li>Open a new notebook in <code>Claude_code_ESMIA/Nodal_Analysis/</code> (e.g. <code>03_my_plots.ipynb</code>), kernel
<b>Python (Nodal_Analysis)</b>.</li>
<li>Load a file from <code>database_drilling/processed/nodal_analysis/</code>; the column list is in its <code>README.md</code>.</li>
<li>Pick rows with the flags: <code>bhp_target_ok</code> (clean target), <code>theo_target_ok</code> (old filter),
<code>gor_common_ratio</code> (allocated GOR), <code>gauge</code> (gauge state).</li>
<li>Never use <code>dht</code>, <code>dp_tubing</code>, <code>dp_tubing_calc</code>, <code>pr_last_shutin_bar</code> or
<code>pi_liquid</code> as model inputs: they come from the downhole gauge itself.</li>
<li>Changed the data? Re-run <code>.venv/bin/python data_prep/build_datasets.py</code>, then the notebooks, then the reports
(<code>reports/make_report_02.py</code>, <code>reports/make_report_02b_before_after.py</code>).</li>
</ol>
<pre style="background:#f3f4f6;padding:12px;border-radius:8px;overflow-x:auto;font-size:13px">{snippet}</pre>
<p class="what">Plots worth making next: BHP − WHP vs water cut coloured by GOR regime; WOR vs cumulative injection per producer;
IPR (BHP vs rate) per year with the shut-in Pr; model error vs time after the train/test split; Norne VLP vs measured BHP
with a per-well offset removed.</p></div>"""


def main() -> None:
    d = load()
    before = d[d["theo_target_ok"]]
    after = d[d["bhp_target_ok"]]
    s1 = section_inventory(d, before, after)
    s1b = section_timeseries(d, before, after)
    s2, facts = section_correlations(before, after)
    s3, bench = section_benchmark(d)
    key = [
        (f"{len(before):,} → {len(after):,}", "BHP target days (bad gauge days removed)"),
        ("10 → 18", "features for a BHP model"),
        ("1 → 5", "data sources"),
        (f"{bench['MAE (bar)'].iloc[0]:.2f} → {bench['MAE (bar)'].iloc[3]:.2f} bar", "model error (MAE), same test days"),
    ]
    keyhtml = "".join(f"<div><b>{v}</b>{html.escape(t)}</div>" for v, t in key)
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Volve BHP — before / after the new data</title><style>{BASE_CSS}
pre{{white-space:pre}} ol li{{margin:4px 0;font-size:14px}}</style></head><body>
<header><h1>Volve downhole pressure: before vs after the new data</h1>
<p>What was added, what it changes in the correlations and the model, and what is still missing ·
full plots in <a style="color:#cfe3ff" href="02_clean_dataset_and_correlations.html">report 02</a></p></header>
<main><div class="key">{keyhtml}</div>{s1}{s1b}{s2}{s3}{section_missing()}{section_howto()}</main>
<footer>Before = first version: Volve workbook + Theo's filter and features (volve_app_Theo/vg_model.py). After = data_prep/build_datasets.py.
Data: Volve (Equinor Open Data Licence — Equinor ASA and the Volve licence partners) · Sodir FactPages (NLOD 2.0) ·
Norne benchmark (ODbL, Statoil/NTNU) · Petrobras 3W (CC BY 4.0) · Gauge classes: ser-arthur/volve-field-data-analysis (Apache 2.0).
Generated by reports/make_report_02b_before_after.py.</footer></body></html>"""
    OUT.write_text(page, encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")
    print(facts["summ"].iloc[::-1].round(2).to_string())
    print(facts["vlp"].round(2).to_string())
    print(f"GOR within-well |rho|: before {facts['gor_b']:.2f}, after (blanked) {facts['gor_a']:.2f}")
    print(bench.round(2).to_string())


if __name__ == "__main__":
    main()
