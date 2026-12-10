"""Page 10 – virtual downhole gauge: from v1 to v4. Reads results/ (run_v4.py), trains nothing."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

gauge_note()
require_results()
st.title("From v1 to v4")
why("Every version on the same simulated failure and the same clean production test days, with the same metric "
    "code (v2, v3 and the intermediate final version are recalled from their saved test predictions).")
hist = read_result("history.csv", index_col=0)
st.dataframe(hist[["MAE (bar)", "bias (bar)", "Total-variation ratio", "MAE shut-in days",
                   "Band coverage (target 80 %)"]].round(2), width="stretch", column_config=percent_columns(hist))
colours = [BASE_COLOUR] * 3 + [V1_COLOUR, style.OIL, "#A78BFA", LEVEL_COLOUR, V4_COLOUR]
fig = go.Figure()
fig.add_bar(x=hist.index, y=hist["MAE (bar)"], marker_color=colours[:len(hist)], text=hist["MAE (bar)"].round(1),
            textposition="outside")
fig.update_layout(xaxis_title="", yaxis_title="MAE, clean production test days (bar)", showlegend=False)
st.plotly_chart(dark(fig, 380), width="stretch")
st.markdown(
    "| version | key idea | what we saw on the test curves → next step |\n|---|---|---|\n"
    "| v1 GB | gradient boosting on same-day surface data, full producing days only | saw-tooth curves, no "
    "shut-in days, level offsets after the failure |\n"
    "| v2 GB + anchor | regime features (days since restart, shut-in length) + anchor on the last gauge days | "
    "the anchor removes offsets; still no physics of the build-up |\n"
    "| v3 Splines + Ridge | superposition term Σ Δq · log(t − tᵢ) + smooth splines | build-ups follow the "
    "shut-in length; restart days under-estimated |\n"
    "| Final (median of 3) | hourly rates, quality flags, median of three models, empirical band | robust but less "
    "accurate than v3 on producing days |\n"
    "| v4 | BHP = reservoir level (shut-in points) − drawdown (superposition with τ) + residual; anchor; "
    "selection with parsimony | physical decomposition, every day type, band that holds |")
h = hist["MAE (bar)"]
what(f"Best accuracy on the producing days: {h.idxmin()} ({h.min():.1f} bar); v4 {h['v4 (final)']:.1f} bar, v1 "
     f"{h['v1 GB']:.1f}, last value held {h['Last value held']:.1f}. We kept v4 as the final model for what it adds "
     "beyond this one number: every day type, physical components that can be checked (reservoir level, τ, "
     "build-up), a calibrated band and less overfitting.")
st.markdown("### The role of human visual analysis")
st.markdown(
    "Every version started from looking at the test curves well by well, not from the average score: the "
    "saw-tooth shut-in cycles of F-1 C and F-15 D (→ v2, v3), the frozen F-15 D gauge (→ quality flags), the "
    "isolated drops of F-14 caused by hours of zeros in the daily average (→ v4 flag), the rates of F-11 that "
    "double while its pressure rises (→ the spline form of B). The model choices themselves were then made by "
    "rules fixed in advance, so that what we saw on the test never tuned the score.")
with st.expander("Code tour – each module in one line"):
    st.markdown(
        "- `vg_v4/data.py` – daily calendar, hourly rate events (partial days split), chronological split.\n"
        "- `vg_v4/quality.py` – frozen, unphysical, Hampel and isolated-drop flags.\n"
        "- `vg_v4/reservoir.py` – step A: shut-in points (last day / Horner / model correction) and the level model.\n"
        "- `vg_v4/flow.py` – step B: exact daily mean of the superposition kernel ln(1 + Δt/τ).\n"
        "- `vg_v4/model.py` – fit of A, B and the residual GB, anchor, uncertainty band, range flags.\n"
        "- `vg_v4/validate.py` – simulated gauge failures and the six-step selection with parsimony.\n"
        "- `vg_v4/v1_baseline.py` – v1 (gradient boosting) and the three engineer's baselines.\n"
        "- `vg_v4/pipeline.py`, `vg_v4/report.py` – one split end to end, the three splits, the files read here.\n"
        "- `run_v4.py` – runs everything once; `tests/test_v4.py` – leakage, causality, build-up, repeatability.")
