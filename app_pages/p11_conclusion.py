"""Page 11 – virtual downhole gauge: conclusion. Reads results/ (run_v4.py), trains nothing."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

gauge_note()
require_results()
st.title("Conclusion")
mt = read_result("metrics_clean.csv", index_col=0)
rob = read_result("robustness.csv", index_col=0)
ov = read_result("overfitting.csv", index_col=0)

st.markdown("### Key figures (70/30 test, clean production days)")
c1, c2, c3, c4 = st.columns(4)
c1.metric("MAE v4 (bar)", f"{mt.loc['v4', 'MAE (bar)']:.1f}",
          delta=f"{mt.loc['v4', 'MAE (bar)'] - mt.loc['v1', 'MAE (bar)']:+.1f} vs v1", delta_color="inverse")
c2.metric("Band coverage v4 (target 80 %)", f"{mt.loc['v4', 'Band coverage (target 80 %)']:.0%}",
          delta=f"v1: {mt.loc['v1', 'Band coverage (target 80 %)']:.0%}", delta_color="off")
c3.metric("Total-variation ratio v4 (ideal 1)", f"{mt.loc['v4', 'Total-variation ratio']:.2f}",
          delta=f"v1: {mt.loc['v1', 'Total-variation ratio']:.2f}", delta_color="off")
c4.metric("Mean MAE, 3 splits (bar)", f"{rob.loc['v4', 'mean']:.1f}",
          delta=f"v1: {rob.loc['v1', 'mean']:.1f}", delta_color="off")

st.markdown("### What we learned")
st.markdown(
    f"**What works.** A virtual gauge from surface data only, without leakage, that follows every day type: "
    f"production, partial, restart and shut-in. v4 errs by {mt.loc['v4', 'MAE (bar)']:.1f} bar on the clean "
    f"production test days (v1 {mt.loc['v1', 'MAE (bar)']:.1f}), its curves are much closer to the smoothness of the "
    f"measurements (total-variation ratio {mt.loc['v4', 'Total-variation ratio']:.2f}, ideal 1, against "
    f"{mt.loc['v1', 'Total-variation ratio']:.2f} for v1), "
    f"its band holds ({mt.loc['v4', 'Band coverage (target 80 %)']:.0%} against "
    f"{mt.loc['v1', 'Band coverage (target 80 %)']:.0%}) and it overfits much less "
    f"(in-sample {ov.loc['all wells', 'v4 in-sample (train)']:.1f} → test {ov.loc['all wells', 'v4 test']:.1f} bar, "
    f"v1 {ov.loc['all wells', 'v1 in-sample (train)']:.1f} → {ov.loc['all wells', 'v1 test']:.1f}). Every setting "
    "comes from a rule fixed in advance; flagged measurements are excluded, never deleted.\n\n"
    f"**What does not work.** On average over three splits v4 ({rob.loc['v4', 'mean']:.1f} bar) is not more "
    f"accurate than v1 ({rob.loc['v1', 'mean']:.1f}); F-11 stays the hardest well (inputs outside its training "
    "range); the simulated failures do not represent the test well enough to separate settings closer than about "
    "1 bar; without its own gauge (F-5) the reconstruction is an order of magnitude.\n\n"
    "**Limits.** One field, five equipped wells; daily averages; no formation volume factors; the net voidage is "
    "a field proxy; 2 shut-in points for F-11 and none for F-5.\n\n"
    "**Next steps.** Pressure surveys or hourly data to constrain the reservoir level; validation folds designed "
    "like a long gauge failure (late in the well's life); more wells or fields.")
