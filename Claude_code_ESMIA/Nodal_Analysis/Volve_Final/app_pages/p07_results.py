"""Page 7 – virtual downhole gauge: results, v1 against v4. Reads results/ (run_v4.py), trains nothing."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

gauge_note()
require_results()
meta = read_meta()
st.title("Results: v1 against v4")
st.markdown("### 1. Main table (70/30 test)")
why("The same production test days for both models and the same metric code. Besides the mean error (MAE): the "
    "total-variation ratio (is the prediction as nervous as the measurement? ideal 1), the error per day type, "
    "and whether the band contains the truth as often as it claims (80 %).")
scope = st.radio("Scored days", [f"{meta['n_clean']:,} clean production days", f"{meta['n_v1']:,} production days"],
                 horizontal=True, key="scope")
mt = read_result("metrics_clean.csv" if scope.startswith(f"{meta['n_clean']:,}") else "metrics_1606.csv", index_col=0)
st.dataframe(mt.round(2), width="stretch", column_config=percent_columns(mt))
m = mt["MAE (bar)"]
what(f"v4 errs by {m['v4']:.1f} bar against {m['v1']:.1f} for v1 on the production days"
     + (" – **v4 is better**." if m["v4"] < m["v1"] else " – **v4 does not beat v1 on this metric**.")
     + f" v4 is much smoother (ratio {mt.loc['v4', 'Total-variation ratio']:.2f} against "
     f"{mt.loc['v1', 'Total-variation ratio']:.2f}), it also predicts shut-in days "
     f"({mt.loc['v4', 'MAE shut-in days']:.1f} bar) and restart days ({mt.loc['v4', 'MAE restart days']:.1f} bar), "
     f"which v1 cannot, and its band covers {mt.loc['v4', 'Band coverage (target 80 %)']:.0%} of the days against "
     f"{mt.loc['v1', 'Band coverage (target 80 %)']:.0%} for v1.")

st.markdown("### 2. Error per well")
why("A model can win on average and lose on a well.")
pw = read_result("metrics_per_well.csv")
piv = pw.pivot(index="well", columns="method", values="MAE (bar)")
fig = go.Figure()
for name in ["Last value held", "v1", "v4"]:
    fig.add_bar(x=piv.index, y=piv[name], name=name, marker_color=COLOURS[name])
fig.update_layout(barmode="group", xaxis_title="Well", yaxis_title="MAE, clean production test days (bar)")
st.plotly_chart(dark(fig, 400), width="stretch")
best = piv[["v1", "v4"]].idxmin(axis=1)
what("Better model per well: " + ", ".join(f"{w} → {b} ({piv.loc[w, b]:.1f} bar)" for w, b in best.items())
     + f". v4's worst well is {piv['v4'].idxmax()} ({piv['v4'].max():.1f} bar): its test water cut and rate are "
     "far outside its training range.")

st.markdown("### 3. Test period, well by well, with the band")
why("Measured pressure (white), v4 (cyan) and its 10–90 % band; v1 (orange) on demand. Red crosses: flagged "
    "measurements (not scored). Orange dots: inputs outside the well's training range. Grey: true shut-ins.")
ts = read_result("test_series.csv", dates=("DATEPRD",))
c1, c2, c3 = st.columns(3)
wt = c1.selectbox("Well", sorted(ts["well"].unique()), key="test_well")
show_v1 = c2.checkbox("Show v1 and its band", value=True, key="show_v1")
show_oor = c3.checkbox("Show out-of-range days", value=False, key="show_oor")
tw = ts[ts["well"] == wt]
twd = daily(tw)
fig = go.Figure()
add_shutins(fig, wt, tw["DATEPRD"].min(), tw["DATEPRD"].max())
add_band(fig, twd, "band_low", "band_high", "rgba(34, 211, 238, 0.15)", "v4 10–90 % band")
ok = tw[tw["score_ok"]]
bad = tw[tw[TARGET].notna() & ~tw["score_ok"]]
fig.add_scatter(x=ok["DATEPRD"], y=ok[TARGET], mode="markers", name="measured BHP",
                marker=dict(color=MEASURED_COLOUR, size=4))
if len(bad):
    fig.add_scatter(x=bad["DATEPRD"], y=bad[TARGET], mode="markers", name="flagged",
                    marker=dict(color=FLAG_COLOUR, size=7, symbol="x"))
if show_v1:
    fig.add_scatter(x=twd["DATEPRD"], y=twd["pred_gb"], mode="markers", name="v1 (full producing days only)",
                    marker=dict(color=V1_COLOUR, size=4))
fig.add_scatter(x=twd["DATEPRD"], y=twd["pred_v4"], mode="lines", name="v4", connectgaps=False,
                line=dict(color=V4_COLOUR, width=2.5))
if show_oor:
    oor = tw[tw["out_of_range"]]
    fig.add_scatter(x=oor["DATEPRD"], y=oor["pred_v4"], mode="markers", name="inputs out of training range",
                    marker=dict(color=OOR_COLOUR, size=4))
fig.update_layout(xaxis_title="Date", yaxis_title="Downhole pressure (bar)")
st.plotly_chart(dark(fig, 480), width="stretch")
prod = ok[ok["day_type"] == "production"]
inside = ((ok[TARGET] >= ok["band_low"]) & (ok[TARGET] <= ok["band_high"])).mean()
what(f"{wt}: on production days v4 {(prod['pred_v4'] - prod[TARGET]).abs().mean():.1f} bar, v1 "
     f"{(prod['pred_gb'] - prod[TARGET]).abs().mean():.1f} bar. v4 also covers the {int((ok['day_type'] != 'production').sum())} "
     f"shut-in and partial days ({(ok.loc[ok['day_type'] != 'production', 'pred_v4'] - ok.loc[ok['day_type'] != 'production', TARGET]).abs().mean():.1f} bar), "
     f"where v1 has no prediction. The v4 band contains {inside:.0%} of the scored days; "
     f"{tw['out_of_range'].mean():.0%} of the days have inputs outside the training range.")

st.markdown("### 4. Zoom on two F-1 C cycles: shut-in, build-up and restart")
why("The physical test of the model: does it rebuild the pressure during a shut-in and fall back at the restart? "
    "Two restarts of the test period, 25 days before to 15 days after.")
f1 = ts[ts["well"] == "F-1 C"].sort_values("DATEPRD")
rs = f1.loc[f1["is_restart"], "DATEPRD"].tolist()
rs = [d for i, d in enumerate(rs) if i == 0 or (d - rs[i - 1]).days > 20][:2]
for col, day in zip(st.columns(2), rs):
    z = daily(f1[(f1["DATEPRD"] >= day - pd.Timedelta(days=25)) & (f1["DATEPRD"] <= day + pd.Timedelta(days=15))])
    fig = go.Figure()
    add_shutins(fig, "F-1 C", z["DATEPRD"].min(), z["DATEPRD"].max())
    fig.add_scatter(x=z["DATEPRD"], y=z[TARGET], mode="markers+lines", name="measured",
                    line=dict(color=MEASURED_COLOUR, width=1))
    fig.add_scatter(x=z["DATEPRD"], y=z["pred_gb"], mode="markers", name="v1", marker=dict(color=V1_COLOUR, size=6))
    fig.add_scatter(x=z["DATEPRD"], y=z["pred_v4"], mode="lines", name="v4", line=dict(color=V4_COLOUR, width=2.5))
    fig.update_layout(title=f"Restart of {day:%d %b %Y}", xaxis_title="Date", yaxis_title="BHP (bar)")
    col.plotly_chart(dark(fig, 400), width="stretch")
what("During the shut-in (grey) v1 has no prediction at all – it only knows full producing days – while v4 "
     "follows the build-up. At the restart, both must guess the new flowing level; v4 knows the drawdown starts "
     "again from the built-up pressure.")
