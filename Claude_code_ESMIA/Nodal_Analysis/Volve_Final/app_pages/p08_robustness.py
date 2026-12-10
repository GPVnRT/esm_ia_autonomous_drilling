"""Page 8 – virtual downhole gauge: robustness, ablation and leave-one-well-out. Reads results/ (run_v4.py), trains nothing."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

gauge_note()
require_results()
st.title("Robustness and ablation")
st.markdown("Does the v4 result hold when the failure lasts longer, when the split changes, when a block is removed, "
            "or when a well has no gauge of its own at all?")

st.markdown("### 1. Error against the horizon since the failure")
why("A gauge failure lasts years: the error should not explode with the time since the last measurement.")
hz = read_result("error_by_horizon.csv", index_col=0)
fig = go.Figure()
for name in ["v1", "v4"]:
    fig.add_scatter(x=hz.index, y=hz[name], mode="lines+markers", name=name, line=dict(color=COLOURS[name], width=3))
fig.update_layout(xaxis_title="Days since the failure", yaxis_title="MAE (bar)")
st.plotly_chart(dark(fig, 360), width="stretch")
grow = lambda name: "grows" if hz[name].iloc[-1] > 1.2 * hz[name].iloc[0] else "does not grow"
what(f"v4: {hz['v4'].iloc[0]:.1f} bar in the first month, {hz['v4'].iloc[-1]:.1f} bar beyond "
     f"{hz.index[-1].replace('> ', '')} – its error {grow('v4')} with the horizon. v1: {hz['v1'].iloc[0]:.1f} → "
     f"{hz['v1'].iloc[-1]:.1f} bar – its error {grow('v1')}. Just after the failure v1 is "
     + ("better" if hz["v1"].iloc[0] < hz["v4"].iloc[0] else "worse") + "; years later "
     + ("v4 is better." if hz["v4"].iloc[-1] < hz["v1"].iloc[-1] else "v1 is still better."))

st.markdown("### 2. Robustness: three different splits")
why("A single split can flatter one model. 60/40 and 80/20 were never used for any decision; both models are "
    "retrained from scratch on each.")
rob = read_result("robustness.csv", index_col=0)
st.dataframe(rob.round(2), width="stretch")
what(f"Mean over the three splits: v1 {rob.loc['v1', 'mean']:.1f} bar (spread {rob.loc['v1', 'std']:.1f}), v4 "
     f"{rob.loc['v4', 'mean']:.1f} bar (spread {rob.loc['v4', 'std']:.1f}), last value held "
     f"{rob.loc['Last value held', 'mean']:.1f}. Neither model wins everywhere: with one field and five wells, "
     "differences of 1–2 bar are within the split-to-split spread.")

st.markdown("### 3. Ablation: what each block brings")
ab = read_result("ablation.csv", index_col=0)
st.dataframe(ab.round(1), width="stretch")
a = ab["MAE clean production days"]
what(" → ".join(f"{k} {v:.1f}" for k, v in a.items()) + " bar. The reservoir level alone is far off; the flow term "
     "and above all the anchor bring the largest gains; the residual model corrects what remains.")

st.markdown("### 4. Can v4 work on a well that never had a gauge? (leave-one-well-out)")
why("Each equipped well in turn is removed, v4 is fitted on the others and predicts it without any anchor – "
    "exactly the situation of F-5. The naive baseline is the median pressure of the other wells.")
lo = read_result("leave_one_well_out.csv", index_col=0)
st.dataframe(lo.round(1), width="stretch")
better = int((lo["MAE v4 (bar)"] < lo["MAE baseline: median BHP of the other wells"]).sum())
what(f"Without its own gauge, v4 errs by {lo['MAE v4 (bar)'].min():.0f}–{lo['MAE v4 (bar)'].max():.0f} bar and beats "
     f"the naive baseline on {better} of {len(lo)} wells. The level of a well cannot be transferred from the others: "
     "the F-5 reconstruction (page 9) is an order of magnitude only.")
