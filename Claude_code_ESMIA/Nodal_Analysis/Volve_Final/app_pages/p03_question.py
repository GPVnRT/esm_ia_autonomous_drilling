"""Page 3 – virtual downhole gauge: question and approach. Reads results/ (run_v4.py), trains nothing."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

gauge_note()

st.title("Question and approach: from WOR forecasting to a virtual downhole gauge")
st.markdown(
    "Pages 1 and 2 describe what happened on Volve. The following pages ask what machine learning can add. "
    "Volve is one of the very few fields whose full daily production record is public: eight years, seven "
    "wells, pressures, temperatures, chokes and volumes. Our first target, the future water-oil ratio (WOR), "
    "did not give reliable results. It led us to a second target, the downhole pressure estimated from surface "
    "data – a *virtual downhole gauge* – which answers a real need on this field.")

st.markdown("### First attempt: forecasting the WOR")
st.markdown(
    "We tried to forecast each producer's WOR 6 months ahead from its history and from the water injected by "
    "F-4 and F-5. Models were trained on months before 2014 and scored on 2014–2016. The error is measured on "
    "log10(WOR): 0.3 means a WOR right within a factor of 2.")
recap = WOR_RECAP.copy()
recap["WOR right within a factor of"] = recap.iloc[:, 1].map(lambda e: f"×{10 ** e:.2f}")
st.dataframe(recap, hide_index=True, width="stretch")
st.caption("Results of our previous app, recalled here, not recomputed.")
st.markdown(
    f"- At 6 months machine learning reduced the error from {WOR_BEST_BASELINE} to {WOR_BEST_ML}, i.e. a WOR "
    f"still only right within a factor of {10 ** WOR_BEST_ML:.1f}; adding the injection made it **worse**.\n"
    "- **Diagnosis**: the future WOR depends on reservoir physics the file does not contain (water front, "
    "permeability, faults), and one value per well and month gives only about 120 training rows.")

st.markdown("### New target: the downhole pressure, from surface data")
st.latex(r"\text{BHP} = \text{WHP} + \underbrace{\rho_{\text{mix}}\, g\, h}_{\text{hydrostatic: water cut, GOR}}"
         r" + \underbrace{\Delta p_{\text{friction}}}_{\text{rate}}")
st.markdown(
    "- The relation is physical and there are **thousands of daily samples** with a working gauge.\n"
    "- It answers a **real need**: the gauge of F-12, Volve's largest producer, failed in 2010 and was never "
    "replaced, and F-5 never had one. Without the bottomhole pressure (BHP), drawdown and productivity cannot "
    "be followed.")

st.markdown("### Approach")
st.markdown(
    "- **Simulated gauge failure**: for each well, the first 70 % of its gauge days (in date order) are known, "
    "the last 30 % are hidden and predicted. Every version uses the same split, so the scores compare.\n"
    "- **Two models are kept in this app**: **v1**, our first virtual gauge (gradient boosting on same-day "
    "surface data), as the baseline, and **v4**, the final model (reservoir level + flow superposition + "
    "anchor). v2, v3 and the intermediate \"final\" version are summarised on page 10.\n"
    "- **No leakage**: the downhole temperature and AVG_DP_TUBING (= BHP − WHP) come from the gauge itself and "
    "are never used; a test replaces them, and the target, by noise and checks that the inputs do not move.\n"
    "- **No choice on the test**: every setting of v4 is chosen on gauge failures simulated inside the training "
    "period, with a rule fixed in advance (page 6). The test is looked at once, at the end.\n"
    "- **Human visual analysis**: after each version we looked at the test curves well by well; what we saw "
    "drove the next version (page 10).")
st.markdown(
    "### Guide to the following pages\n"
    "| page | content |\n|---|---|\n"
    "| 4. Data and signal quality | gauge availability, recovered shut-in days, quality flags, leakage check |\n"
    "| 5. The model (v4) | reservoir level, superposition, residual, anchor |\n"
    "| 6. How the model is chosen | loss, reward on simulated failures, parsimony, overfitting check |\n"
    "| 7. Results: v1 against v4 | main scores, error per well, test curves with the band, F-1 C restarts |\n"
    "| 8. Robustness and ablation | horizon, three splits, ablation, leave-one-well-out |\n"
    "| 9. Reconstruction F-12 and F-5 | the final use of the virtual gauge, whole-life interactive figure |\n"
    "| 10. From v1 to v4 | every version on the same test, role of visual analysis |\n"
    "| 11. Conclusion | key figures, what works, limits, next steps |\n"
    "| 12. Volve field in 3D | interactive 3D model of the field (wells, logs, formation tops) |\n"
    "| 13. Safe drilling | geomechanical mud-weight window and drilling status per metre |")
