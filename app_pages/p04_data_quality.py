"""Page 4 – virtual downhole gauge: data and signal quality. Reads results/ (run_v4.py), trains nothing."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

gauge_note()
require_results()
meta = read_meta()
st.title("Data and signal quality")
st.markdown(
    "Daily production file of the oil producers. A downhole pressure of 50 bar or less is a dead or missing "
    "gauge. v4 also uses the **shut-in and partial days**, and every doubtful measurement is **flagged, never "
    "deleted**: flagged days are excluded from training and scoring but stay in the data and on the charts.")

st.markdown("### 1. When did each well have a working downhole gauge?")
why("The model can only learn where the target exists, and it is meant to fill the days without it.")
avail = read_result("gauge_availability.csv", dates=("DATEPRD",))
summary = read_result("gauge_summary.csv", index_col=0, dates=("first_valid", "last_valid"))
fig = go.Figure()
for status, colour, label in [(True, style.OIL, "valid gauge reading"), (False, style.EVENT, "no valid reading")]:
    part = avail[avail["valid"] == status]
    fig.add_scatter(x=part["DATEPRD"], y=part["well"], mode="markers", name=label,
                    marker=dict(color=colour, size=6, symbol="line-ns-open"))
fig.update_layout(xaxis_title="Date", yaxis_title="Producer (full producing days)",
                  yaxis=dict(categoryorder="array", categoryarray=sorted(summary.index, reverse=True)))
st.plotly_chart(dark(fig, 360), width="stretch")
f12, f5 = summary.loc["F-12"], summary.loc["F-5"]
what(f"Of {int(summary['producing_days'].sum()):,} full producing days, {int(summary['valid_days'].sum()):,} have a "
     f"valid reading. F-12's gauge gave its last valid reading on {f12['last_valid']:%d %B %Y}; after that, "
     f"{int(f12['missing_days']):,} producing days have no downhole pressure. F-5 produced "
     f"{int(f5['producing_days'])} days with no valid reading at all. These are the days to fill (page 9).")

st.markdown("### 2. Shut-in and partial days recovered")
why("v1 kept only days with at least 23 h on stream. Yet the gauge keeps recording during shut-ins and partial "
    "days, and those are exactly the days that show the pressure build-up – the physics v4 is built on.")
rec = read_result("recovered_days.csv", index_col=0)
rec["extra days"] = rec["shut-in days with BHP"] + rec["partial days with BHP"]
st.dataframe(rec.round(0), width="stretch")
whp = meta["whp_medians"]
what(f"{int(rec['extra days'].sum()):,} extra days carry a measured pressure "
     f"(+{rec['extra days'].sum() / rec['full days (v1)'].sum():.0%} of the data). On shut-in days the median "
     f"pressure is {rec['median BHP shut-in days (bar)'].median():.0f} bar against "
     f"{rec['median BHP full days (bar)'].median():.0f} bar while flowing: the build-up is recorded. The wellhead "
     f"sensor reads {whp['median WHP shut-in days (bar)']:.0f} bar on shut-in days against "
     f"{whp['median WHP full days (bar)']:.0f} bar while flowing: it is downstream of the choke, not the tubing "
     "shut-in pressure, so a shut-in needs a build-up term in the model (page 5).")

st.markdown("### 3. Quality flags: signal processing on the gauge record")
why("A downhole gauge is a sensor: it can freeze, send impossible values, spike, or – on a daily file – average "
    "a few hours of zeros into a sudden false drop. Four detectors, each with a physical reason, run before any "
    "model; their thresholds are fixed in config_v4.json.")
st.markdown(
    "| detector | signal-processing idea | rule |\n|---|---|---|\n"
    "| frozen gauge | a constant signal while the input moves carries no information | same BHP on ≥ 3 days "
    "while a shut-in is under way or the rate moves by > 5 % |\n"
    "| unphysical value | a reading above the reservoir's initial pressure is impossible | BHP > max(initial "
    f"pressure estimate, training 99.9th percentile) + 10 bar = {meta['thresholds']['unphysical_above']:.0f} bar |\n"
    "| Hampel spike | robust outlier filter: median and MAD (median absolute deviation) of a moving window, "
    "insensitive to the outliers themselves | |x − median₁₅ d| > max(3 × 1.4826 × MAD, 5 bar), above or below "
    "both neighbours |\n"
    "| isolated drop | the daily value is an average: a gauge that reads 0 for a few hours drags the day "
    "down | 1–2 days ≥ 25 bar away from both valid neighbours, not explained by a matching change of rate or "
    "state, largest first |")
flags = read_result("flags.csv", index_col=0)
st.dataframe(flags, width="stretch")
life = read_result("life.csv", dates=("DATEPRD",))
flag_cols = {"is_isolated_drop": "isolated drop", "is_frozen": "frozen", "is_unphysical": "unphysical",
             "is_hampel": "Hampel spike"}
wq = st.selectbox("Well", sorted(life["well"].unique()), index=sorted(life["well"].unique()).index("F-14"),
                  key="flag_well")
lw = life[(life["well"] == wq) & life[TARGET].notna()]
fig = go.Figure()
add_shutins(fig, wq, lw["DATEPRD"].min(), lw["DATEPRD"].max())
okq = lw[lw["full_ok"]]
fig.add_scatter(x=okq["DATEPRD"], y=okq[TARGET], mode="markers", name="measured BHP (kept)",
                marker=dict(color=MEASURED_COLOUR, size=3))
symbols = {"is_isolated_drop": ("x", FLAG_COLOUR), "is_frozen": ("square", "#FB923C"),
           "is_unphysical": ("triangle-up", "#F472B6"), "is_hampel": ("diamond", "#A78BFA")}
for col, label in flag_cols.items():
    hit = lw[lw[col].fillna(False).astype(bool)]
    if len(hit):
        fig.add_scatter(x=hit["DATEPRD"], y=hit[TARGET], mode="markers", name=label,
                        marker=dict(color=symbols[col][1], size=8, symbol=symbols[col][0]))
fig.update_layout(xaxis_title="Date", yaxis_title="Downhole pressure (bar)")
st.plotly_chart(dark(fig, 420), width="stretch")
counts = {label: int(lw[col].fillna(False).astype(bool).sum()) for col, label in flag_cols.items()}
what(f"{wq}: " + ", ".join(f"{n} {k}" for k, n in counts.items()) + " day(s). Over all wells: "
     + ", ".join(f"{int(flags[c].sum())} {c}" for c in ["frozen", "unphysical", "isolated drop", "Hampel (train)"]
        if c in flags.columns) + f" days, out of {int(flags['valid gauge days'].sum()):,} valid gauge days. Of the {meta['n_v1']:,} production "
     f"test days, {len(meta['flagged_main_days'])} are flagged ("
     + (", ".join(meta["flagged_main_days"]) or "none") + "): scores are given on both day sets.")
dr = read_result("isolated_drops.csv", dates=("DATEPRD",))
with st.expander(f"Isolated-drop candidates: {int(dr['flagged'].sum())} flagged, "
                 f"{int((~dr['flagged']).sum())} explained by a rate or state change"):
    st.dataframe(dr.drop(columns="index").assign(DATEPRD=dr["DATEPRD"].dt.date).round(1), hide_index=True,
                 width="stretch")

st.markdown("### 4. Leakage check")
lk = meta["leakage"]
(st.success if lk["passed"] else st.error)(
    f"{'Passed' if lk['passed'] else 'FAILED'}: the {len(lk['features'])} inputs of the {lk['rows']:,} calendar days "
    f"are identical when {', '.join(lk['forbidden'])} are replaced by random numbers. No input reads the gauge.")
