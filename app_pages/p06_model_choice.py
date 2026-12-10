"""Page 6 – virtual downhole gauge: loss, reward and overfitting check. Reads results/ (run_v4.py), trains nothing."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

gauge_note()
require_results()
meta = read_meta()
s = meta["settings"]
st.title("How the model is chosen: loss, reward and overfitting check")
st.markdown("### 1. What each block minimises (the loss)")
st.markdown(
    "| block | loss minimised | regularisation |\n|---|---|---|\n"
    "| A – reservoir level | squared error on the shut-in points | Ridge: each well's slope is pulled towards the "
    "field slope (penalty α_A × mean energy) |\n"
    "| B – drawdown | squared error on z = P_res − BHP over every valid training day | Ridge per well (α_B × the "
    "energy of its own column) + sign constraints (m > 0, rate ≥ 0) |\n"
    "| C – residual | squared error on the residual of A + B (gradient boosting) | depth, leaf size, L2, number "
    "of trees; monotone in wellhead pressure |\n"
    "| v1 (baseline) | squared error on full producing days (gradient boosting) | fixed a priori, never tuned |")

st.markdown("### 2. The selection rule (the reward)")
why("The test must stay untouched, so the choices need their own exam. We simulate gauge failures inside the "
    "training period: each well \"fails\" after 40 %, 50 % or 60 % of its training days, the model is trained "
    "on what precedes, anchored, and predicts the rest of the training period.")
fig = go.Figure()
for i, f in enumerate([0.4, 0.5, 0.6]):
    fig.add_bar(y=[f"fold {f:.0%}"], x=[f * 70], orientation="h", marker_color=V1_COLOUR, name="train",
                showlegend=i == 0)
    fig.add_bar(y=[f"fold {f:.0%}"], x=[70 - f * 70], orientation="h", marker_color=LEVEL_COLOUR,
                name="simulated failure: predicted and scored", showlegend=i == 0)
    fig.add_bar(y=[f"fold {f:.0%}"], x=[30], orientation="h", marker_color="#374151", name="test (never used)",
                showlegend=i == 0)
fig.update_layout(barmode="stack", xaxis_title="Share of each well's gauge days (%)", yaxis_title="")
st.plotly_chart(dark(fig, 260), width="stretch")
st.markdown(
    f"**Reward** = − mean MAE of the three simulated failures. **Parsimony**: a more complex option (less "
    f"shrinkage, a cap, a per-well τ, a deeper residual model, another anchor) is kept only if it improves the "
    f"reward by at least **{s['parsimony bar']:g} bar**; otherwise the simplest option within {s['parsimony bar']:g} "
    "bar of the best wins. Six steps, in this order: flow form → point correction × pseudo-steady cap → Ridge "
    "penalties → shared τ then per-well τ → residual model → anchor.")
steps = [("validation_step1_flow_form.csv", "Step 1 – form of the flow term", None),
         ("validation_step2_mode_tpss.csv", "Step 2 – shut-in point correction × pseudo-steady cap", None),
         ("validation_step3_alphas.csv", "Step 3 – Ridge penalties", None),
         ("validation_step4a_tau_shared.csv", "Step 4a – one shared τ", None),
         ("validation_step4_tau.csv", "Step 4b – τ per well (kept only if it gains ≥ the parsimony bar)", 0),
         ("validation_step5_residual.csv", "Step 5 – residual model", None),
         ("validation_step6_anchor.csv", "Step 6 – anchor window", None)]
for name, label, idx in steps:
    if (RESULTS / name).exists():
        with st.expander(label):
            st.dataframe(read_result(name, index_col=idx).round(2), width="stretch", hide_index=idx is None)
tau_txt = ", ".join(f"{w} {t:g} d" for w, t in s["tau per well"].items())
st.markdown(
    f"**Chosen:** flow form {s['flow form']}; point correction {s['point mode']}; pseudo-steady cap "
    f"{'none' if not s['t_pss (days, 0 = no cap)'] else str(int(s['t_pss (days, 0 = no cap)'])) + ' d'}; α_A "
    f"{s['alpha A']:g}, α_B {s['alpha B']:g}; τ {tau_txt}; residual GB "
    f"{'kept ' + json.dumps(s['residual GB params']) if s['residual GB kept'] else 'not kept'}; anchor "
    f"{s['anchor days']} days ({s['anchor on']}). Validation MAE {meta['validation_mae']:.1f} bar.")

st.markdown("### 3. Overfitting check")
why("A model that learns the noise of its training days errs little on them and much on new days. We compare, "
    "per model, the error on the training days (in-sample), on the simulated failures and on the test.")
ov = read_result("overfitting.csv", index_col=0)
ovs = read_result("overfitting_splits.csv")
fig = go.Figure()
for col, colour, name in [("v1 in-sample (train)", "#64748B", "v1 in-sample"), ("v1 test", V1_COLOUR, "v1 test"),
                          ("v4 in-sample (train)", "#155E75", "v4 in-sample"),
                          ("v4 simulated failures (validation)", LEVEL_COLOUR, "v4 simulated failures"),
                          ("v4 test", V4_COLOUR, "v4 test")]:
    fig.add_bar(x=ov.index, y=ov[col], name=name, marker_color=colour)
fig.update_layout(barmode="group", xaxis_title="Well", yaxis_title="MAE on production days (bar)")
st.plotly_chart(dark(fig, 420), width="stretch")
st.dataframe(ovs.set_index(["split", "model"]).round(2), width="stretch")
a = ov.loc["all wells"]
v1r = ovs[ovs["model"] == "v1"]["test / in-sample"]
v4r = ovs[ovs["model"] == "v4"]["test / in-sample"]
what(f"v1 errs by {a['v1 in-sample (train)']:.1f} bar on its training days and {a['v1 test']:.1f} bar on the test: "
     f"it learns its training days almost by heart (test / in-sample ratio {v1r.min():.0f}–{v1r.max():.0f} over the "
     f"three splits). v4 errs by {a['v4 in-sample (train)']:.1f} bar in-sample and {a['v4 test']:.1f} on the test "
     f"(ratio {v4r.min():.1f}–{v4r.max():.1f}): it overfits much less, but the gap is still large, mostly on F-11 "
     f"({ov.loc['F-11', 'v4 in-sample (train)']:.1f} → {ov.loc['F-11', 'v4 test']:.1f} bar) whose test inputs are "
     "outside its training range. The simulated failures are harder than the test (validation "
     f"{a['v4 simulated failures (validation)']:.1f} bar): they start early in each well's life, with few shut-in points.")
ba = HISTORY_DIR / "v4_correction_before_after.csv"
if ba.exists():
    st.markdown("### 4. The anti-overfitting pass")
    why("Before freezing v4 we added the parsimony rule, a wider τ grid, a grid on the residual model and on the "
        "anchor. The rule fixed in advance was: keep the corrected version if its validation error is lower.")
    b = pd.read_csv(ba, index_col=0)
    # mixed column (numbers and settings text) -> shown as text, numbers rounded to 2 decimals
    st.dataframe(b.T.map(lambda v: f"{v:.2f}" if isinstance(v, float) else str(v)), width="stretch")
    bb, aa = b.iloc[0], b.iloc[1]
    what(f"Validation {bb['validation MAE (simulated failures)']:.2f} → {aa['validation MAE (simulated failures)']:.2f} "
         f"bar, so the corrected version is kept, as decided in advance. On the test it is worse on 70/30 "
         f"({bb['test MAE 70/30']:.2f} → {aa['test MAE 70/30']:.2f}), better on 80/20 ({bb['test MAE 80/20']:.2f} → "
         f"{aa['test MAE 80/20']:.2f}) and equal on average ({bb['mean of the 3 splits']:.2f} → "
         f"{aa['mean of the 3 splits']:.2f}). We did not switch back: choosing on the test would make the score "
         "optimistic. Lesson: below about 1 bar, validation differences are noise.")
