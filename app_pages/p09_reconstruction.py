"""Page 9 – virtual downhole gauge: reconstruction of F-12 and F-5. Reads results/ (run_v4.py), trains nothing."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

gauge_note()
require_results()
st.title("Reconstruction of F-12 and F-5")
st.markdown("### 1. Reconstruction of F-12 (failure mode) and F-5 (never equipped)")
why("The final use. v4 is retrained on every valid, unflagged day of every well. F-12 is anchored on its last "
    "gauge days; F-5 never had a gauge, so it uses the field level and the field τ, without anchor.")
rc = read_result("reconstruction.csv", dates=("DATEPRD",))
wr = st.selectbox("Well", ["F-12", "F-5"], key="rec_well")
rw = daily(rc[rc["well"] == wr])
fig = go.Figure()
add_shutins(fig, wr, rw["DATEPRD"].min(), rw["DATEPRD"].max())
add_band(fig, rw, "band_low", "band_high", "rgba(167, 139, 250, 0.15)", "10–90 % band")
fig.add_scatter(x=rw["DATEPRD"], y=rw["pred"], mode="lines", name="v4 reconstruction", connectgaps=False,
                line=dict(color="#A78BFA", width=2))
fig.add_scatter(x=rw["DATEPRD"], y=rw["p_res"], mode="lines", name="reservoir level", connectgaps=False,
                line=dict(color=LEVEL_COLOUR, width=1.5, dash="dash"))
if wr == "F-12":
    life = read_result("life.csv", dates=("DATEPRD",))
    meas = life[(life["well"] == "F-12") & life["full_ok"]]
    fig.add_scatter(x=meas["DATEPRD"], y=meas[TARGET], mode="markers", name="measured BHP (before the failure)",
                    marker=dict(color=MEASURED_COLOUR, size=3))
fig.update_layout(xaxis_title="Date", yaxis_title="Downhole pressure (bar)")
st.plotly_chart(dark(fig, 460), width="stretch")
r = rc[rc["well"] == wr]
what(f"{wr} ({r['mode'].iloc[0]}): {len(r):,} days reconstructed, from {r['pred'].min():.0f} to "
     f"{r['pred'].max():.0f} bar; {r['out_of_range'].mean():.0%} of the days have inputs outside the training range."
     + (" F-5 has no gauge to anchor on: page 8 (leave-one-well-out) shows what to expect from such a well."
        if wr == "F-5" else ""))

if FULL_SERIES_HTML.exists():
    st.markdown("### 2. Whole life of every well (interactive figure)")
    with st.expander("Open the interactive figure (every day of every well; choose the well in its dropdown)"):
        st.iframe(FULL_SERIES_HTML, height=680)
