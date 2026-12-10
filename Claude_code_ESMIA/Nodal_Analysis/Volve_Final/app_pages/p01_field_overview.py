"""Page 1 – original dashboard by ser-arthur (github.com/ser-arthur/volve-field-data-analysis, Apache 2.0).

Code copied unchanged from the original app; only the sidebar filters moved to common.sidebar_filters()."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

start_date, end_date, is_monthly = sidebar_filters()

st.title(text.FIELD_TITLE)
st.markdown(text.FIELD_INTRO)
tables = load_field()
days = tables["days"]
start, end = pd.Timestamp(start_date), pd.Timestamp(end_date)
h = field.headline(days, start, end)

st.markdown(text.SUMMARY_HEADING)
help_text = text.FIELD_CARD_HELP
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Oil rate (Sm³/d)", f"{h.oil_rate:,.0f}", help=help_text["oil_rate"])
c2.metric("Water cut (%)", f"{h.water_cut:.1f}", help=help_text["water_cut"])
c3.metric("VRR, surface volumes", f"{h.vrr:.2f}", help=help_text["vrr"])
c4.metric("Cumulative VRR", f"{h.cum_vrr:.2f}", help=help_text["cum_vrr"])
c5.metric("Cumulative oil (million Sm³)", f"{h.cum_oil:.2f}", help=help_text["cum_oil"])
st.caption(
    text.summary_caption(
        period_label(h), h.period is not None, wells_label(h.producers), wells_label(h.injectors), h.end
    )
)

series = in_window(tables["monthly"] if is_monthly else tables["daily"], start, end, is_monthly)
stops = tables["stops"]

st.markdown("---")
st.markdown("### 1. Production")
st.caption(text.field_production_plotted(is_monthly))
st.plotly_chart(
    figures.production(series, tables["arrivals"], tables["crossing"], stops, start, end, is_monthly),
    width="stretch",
)
shows(text.FIELD_PRODUCTION_SHOWS)

st.markdown("### 2. Voidage Replacement")
st.caption(text.voidage_plotted(is_monthly))
st.plotly_chart(figures.voidage(series, stops, start, end, is_monthly), width="stretch")
shows(text.VOIDAGE_SHOWS, text.VOIDAGE_LIMIT)

st.markdown("### 3. Water Cut and Gas-Oil Ratio")
st.caption(text.phase_plotted(is_monthly))
st.plotly_chart(figures.phase(series, tables["regimes"], stops, start, end), width="stretch")
shows(text.PHASE_SHOWS, text.PHASE_ALLOCATION, text.PHASE_MAY_2008)

st.markdown("### 4. Injection Efficiency")
st.caption(text.EFFICIENCY_PLOTTED)
c1, c2 = st.columns(2)
with c1:
    st.plotly_chart(figures.cumulative_injection(tables["cumulative"].loc[start:end]), width="stretch")
with c2:
    efficiency = tables["efficiency"]
    st.plotly_chart(
        figures.efficiency_by_year(efficiency[(efficiency.index >= start.year) & (efficiency.index <= end.year)]),
        width="stretch",
    )
shows(text.EFFICIENCY_SHOWS)

st.markdown("### 5. Oil Rate Against Cumulative Oil")
st.caption(text.RATE_CUMULATIVE_PLOTTED)
curve = tables["curve"]
month_start = curve["month"].dt.start_time
st.plotly_chart(
    figures.rate_against_cumulative(curve[(month_start >= start.to_period("M").start_time) & (month_start <= end)]),
    width="stretch",
)
shows(text.RATE_CUMULATIVE_SHOWS)
