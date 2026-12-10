"""Page 5 – virtual downhole gauge: the model (v4). Reads results/ (run_v4.py), trains nothing."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

gauge_note()
require_results()
meta = read_meta()
s = meta["settings"]
st.title("The model (v4): reservoir level − flow drawdown + anchor")
st.latex(r"\text{BHP}_w(t) = \underbrace{P_{\text{res},w}(t)}_{\text{A: reservoir level}}"
         r" - \underbrace{\Delta P_{\text{flow},w}(t)}_{\text{B: drawdown}} + \underbrace{r(t)}_{\text{C: residual}}")
st.info(
    "1. BHP = reservoir level of the well − flow drawdown (+ a small learned residual).\n\n"
    "2. Reservoir level: one pressure point per long shut-in, then a straight line in the well's cumulative "
    "production plus the field injection balance; a well with few shut-ins borrows the field slope.\n\n"
    "3. Drawdown: superposition of every hourly rate change with a wellbore-storage time τ, plus smooth "
    "effects of wellhead pressure, water cut and GOR.\n\n"
    f"4. After a gauge failure the level is re-anchored on the last {s['anchor days']} valid days; a "
    "never-equipped well uses the field level.\n\n"
    "5. Every choice is made on gauge failures simulated inside the training period (page 6).\n\n"
    "6. The uncertainty band comes from the errors of these simulated failures, by horizon and day type.")

st.markdown("### 1. Superposition: why a shut-in produces a build-up")
why("The diffusion equation is linear: each rate change Δq starts its own pressure response, and the responses "
    "add up. v4 uses the response of a well with wellbore storage, F(Δt) = ln(1 + Δt/τ): τ is the time the "
    "wellbore needs to stop dominating. The chart applies it to 100 days at constant rate followed by a "
    "30-day shut-in, for several τ.")
st.latex(r"\Delta P_{\text{flow}}(t) = m \sum_i \Delta q_i \, F(t - t_i), \qquad "
         r"F(\Delta t) = \ln\!\left(1 + \frac{\min(\Delta t,\, t_{pss})}{\tau}\right)")
t = np.arange(0, 130, 0.25)
fig = go.Figure()
for tau, colour in [(0.05, "#F472B6"), (0.5, V4_COLOUR), (2.0, LEVEL_COLOUR), (10.0, BASE_COLOUR)]:
    dp = np.log1p(t / tau) - np.where(t > 100, np.log1p(np.clip(t - 100, 0, None) / tau), 0.0)
    fig.add_scatter(x=t, y=300 - 12 * dp, mode="lines", name=f"τ = {tau:g} d", line=dict(color=colour, width=2))
fig.add_vrect(x0=100, x1=130, fillcolor=SHUTIN_FILL, line_width=0, layer="below")
fig.update_layout(xaxis_title="Days (shut-in from day 100, grey)", yaxis_title="Illustrative BHP (bar)")
st.plotly_chart(dark(fig, 380), width="stretch")
what("The opening creates a drawdown that keeps deepening like log(time); the shut-in adds a response of −q "
     "that cancels it, so the pressure builds up – fast first, then slowly, exactly like a build-up test. A small "
     "τ gives an almost instantaneous dive and recovery; a large τ smooths both. The rates are hourly (a partial "
     "day flows for its hours on stream) and the kernel is averaged exactly over each day, like the daily gauge.")

st.markdown("### 2. Step A – the reservoir level of each well")
why("The level the pressure would reach after a very long shut-in. Each diamond is one long shut-in of the "
    "training period, corrected for the build-up still missing at its end; the dashed line is the fitted level, "
    "re-anchored after the simulated failure (red line).")
life = read_result("life.csv", dates=("DATEPRD",))
pts = read_result("shutin_points_used.csv", dates=("point date",))
coef = read_result("coefficients.csv", index_col=0)
w = st.selectbox("Well", sorted(life["well"].unique()), key="level_well")
lw = daily(life[life["well"] == w])
fig = go.Figure()
fig.add_scatter(x=lw["DATEPRD"], y=lw[TARGET].where(lw["full_ok"].fillna(False).astype(bool)), mode="markers",
                name="measured BHP", marker=dict(color=MEASURED_COLOUR, size=3))
fig.add_scatter(x=lw["DATEPRD"], y=lw["p_res"], mode="lines", name="reservoir level P_res (A)",
                line=dict(color=LEVEL_COLOUR, width=2, dash="dash"), connectgaps=False)
pw = pts[pts["well"] == w]
fig.add_scatter(x=pw["point date"], y=pw["p_res"], mode="markers", name="shut-in points used",
                marker=dict(color=LEVEL_COLOUR, size=11, symbol="diamond"))
fig.add_scatter(x=pw["point date"], y=pw["p last day"], mode="markers", name="last shut-in day (raw)",
                marker=dict(color=LEVEL_COLOUR, size=7, symbol="diamond-open"))
fig.add_vline(x=pd.Timestamp(meta["boundary"][w]), line=dict(color=FLAG_COLOUR, dash="dot"))
fig.update_layout(xaxis_title="Date", yaxis_title="Pressure (bar)")
st.plotly_chart(dark(fig, 440), width="stretch")
c = coef.loc[w]
what(f"{w}: {int(c['shut-in points used'])} shut-in points; level slope {c['a (bar per 1e6 Sm3)']:+.1f} bar per "
     f"10⁶ Sm³ produced, τ = {c['tau (days)']:g} d, anchor offset after the failure {c['anchor offset (bar)']:+.1f} "
     "bar. The level is only as good as the shut-ins: a well with 2 points (F-11) or none (F-5) relies on the field.")
with st.expander("Coefficients per well"):
    st.dataframe(coef.round(2), width="stretch")

st.markdown("### 3. Inputs and excluded variables")
inputs = pd.DataFrame({
    "block": ["A", "A", "B", "B", "B", "C"],
    "input": ["cumulative liquid production of the well", "field net voidage (injection F-4 + F-5 − production)",
              "superposition sum S(t; τ) of the hourly rates", "liquid rate of the day",
              "smooth (spline) effects of wellhead pressure while flowing, water cut, log GOR",
              "residual gradient boosting (monotone in wellhead pressure)"],
    "meaning": ["depletion of the well's drainage area", "pressure support by injection",
                "build-up and drawdown, any shut-in length", "instantaneous drawdown and skin",
                "wellbore side of the same BHP: hydrostatic head and friction",
                "what A and B miss, on WHP, WHT, choke, water cut, GOR, rate, shut-in clock and S"]})
excluded = pd.DataFrame({
    "excluded": ["AVG_DOWNHOLE_PRESSURE", "AVG_DP_TUBING", "AVG_DOWNHOLE_TEMPERATURE"],
    "why": ["the target itself", "= BHP − WHP: the answer in disguise",
            "measured by the same gauge: it disappears exactly when the gauge fails"]})
c1, c2 = st.columns([3, 2])
c1.dataframe(inputs, hide_index=True, width="stretch")
c2.dataframe(excluded, hide_index=True, width="stretch")
