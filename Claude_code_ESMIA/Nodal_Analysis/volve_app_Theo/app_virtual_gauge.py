"""Volve Field Analytics + virtual downhole gauge (ESM 2026, IFP School).

Run:  python -m streamlit run app_virtual_gauge.py

Pages 1 and 2 ("Field Overview", "Well Diagnostics") are the original dashboard by ser-arthur
(github.com/ser-arthur/volve-field-data-analysis, Apache 2.0), copied unchanged: its analysis
package (volve/) and chart/text package (dashboard/) are imported from the original project folder.
Pages 3 to 6 are the ESM 2026 group additions; their data preparation and models live in
vg_model.py, this file only handles layout and text.
Page 7 is the Volve 3D field model (Three.js); its code lives in
Claude_code_ESMIA/Volve_3D/volve3d_views.py, shared with the page of Claude_code_ESMIA/app.py.

Data: Volve production data, Equinor and the Volve licence partners, Equinor Open Data Licence.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# --- Import paths: this folder (vg_model.py) and the original project's packages (pages 1 and 2) ---
APP_DIR = Path(__file__).parent
ORIGINAL_DIR = APP_DIR / "Fichier Input" / "volve-field-data-analysis-main"
sys.path.insert(0, str(ORIGINAL_DIR))
sys.path.insert(0, str(APP_DIR))
import vg_model as vg  # noqa: E402
from dashboard import figures, style, text, well_figures  # noqa: E402
from volve import data, events, field, pressure, states, wells  # noqa: E402

# --- Volve 3D field view (page 7): shared module in Claude_code_ESMIA/Volve_3D ---
VOLVE_3D_DIR = Path(__file__).resolve().parents[2] / "Volve_3D"
sys.path.insert(0, str(VOLVE_3D_DIR))
import volve3d_views  # noqa: E402

# ---------------------------------------------------------------------------------------------
# Constants of the new pages
# ---------------------------------------------------------------------------------------------
PAGE_STORY = "3. From WOR forecasting to a virtual gauge"
PAGE_DATA = "4. Data and gauge availability"
PAGE_BENCH = "5. Virtual gauge: benchmark"
PAGE_RECON = "6. Reconstruction and conclusion"
PAGE_3D = "7. Volve 3D field"
SIDEBAR_NOTE = ("Pages 3–7: ESM 2026 group (IFP School) additions. They use the full history; "
                "date range and resolution filters do not apply.")

# Results of our first attempt (6-month WOR forecast, previous app production2.py).
# Hard-coded on purpose: they come from another app and are only recalled here.
WOR_RECAP = pd.DataFrame({
    "Method": ["Last value held", "12-month trend", "Gradient boosting without injection",
               "Gradient boosting with injection"],
    "Error on log10(WOR), 2014–2016 test months": [0.405, 0.361, 0.302, 0.341],
})
WOR_BEST_ML, WOR_BEST_BASELINE = 0.302, 0.361

METHOD_COLOURS = {"mean": "#6B7280", "last": "#9CA3AF", "trend": "#D1D5DB",
                  "linear": style.WATER, "gb": style.VRR}
MEASURED_COLOUR = "#FFFFFF"

# ==========================================
# 1. CONFIGURATION & STYLING  (original app)
# ==========================================
st.set_page_config(layout="wide", page_title=text.APP_TITLE, page_icon=text.PAGE_ICON)

st.markdown(
    """
    <style>
    /* Room above each section heading */
    [data-testid="stMain"] h3 { padding-top: 2.25rem; }

    /* Metric Cards (Dark Console) */
    div[data-testid="stMetric"] {
        background-color: #161B22;
        border: 1px solid #30363D;
        padding: 15px;
        border-radius: 8px;
        transition: transform 0.2s, border-color 0.2s;
    }
    div[data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        border-color: #4B5563;
    }
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] p {
        color: #8B949E !important;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        color: #FAFAFA !important;
        font-family: "Space Grotesk", sans-serif;
        font-variant-numeric: tabular-nums;
        font-weight: 600;
        letter-spacing: -0.02em;
        font-size: clamp(1.5rem, 2.3vw, 2.25rem);
    }

    /* Card labels wrap instead of being cut off, and values line up along the bottom */
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) [data-testid="stVerticalBlock"],
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) [data-testid="stElementContainer"] {
        height: 100%;
    }
    div[data-testid="stMetric"],
    div[data-testid="stMetric"] > div {
        height: 100%;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] [data-testid="stMarkdownContainer"],
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] p {
        white-space: normal;
        overflow: visible;
        text-overflow: clip;
        text-wrap: balance;
    }
    </style>
""",
    unsafe_allow_html=True,
)


@st.cache_data
def load_field():
    # Only change from the original: the workbook path (vg.DATA_FILE, next to this script)
    days = states.classify(data.load_daily(vg.DATA_FILE))
    return {
        "days": days,
        "monthly": field.field_series(days, monthly=True),
        "daily": field.field_series(days, monthly=False),
        "stops": field.field_stops(days, min_days=5),
        "arrivals": field.water_arrival(days)["arrival"],
        "crossing": field.water_cut_crossing(field.field_monthly(days), 50),
        "regimes": field.gor_regimes(days),
        "cumulative": field.cumulative_volumes(days),
        "efficiency": field.injection_efficiency(days),
        "curve": field.well_rate_vs_cumulative(days),
    }


@st.cache_data
def load_wells():
    days = load_field()["days"]
    readings = pressure.shut_in_readings(days)
    return {
        "roles": wells.wells_by_role(days),
        "lives": wells.lives(days),
        "readings": readings,
        "periods": pressure.shut_in_periods(days, readings),
        "flowing": pressure.flowing(days),
        "failed_from": days[days["gauge"] == "failed"].groupby("well")["date"].min().to_dict(),
    }


@st.cache_data
def well_series(well, role, monthly):
    return wells.well_series(load_field()["days"], well, role, monthly)


@st.cache_data
def well_stops(well, role):
    return wells.stops(load_field()["days"], well, role)


def in_window(series, start, end, monthly):
    if monthly:
        month_end = series.index + pd.offsets.MonthEnd(0)
        return series[(month_end >= start) & (series.index <= end)]
    return series.loc[start:end]


def period_label(h):
    if h.period is not None:
        return h.period.strftime("%B %Y")
    if h.start.month == h.end.month and h.start.year == h.end.year:
        return f"{h.start.day}–{h.end.day} {h.end.strftime('%B %Y')}"
    return f"{h.start.strftime('%d %b %Y')} to {h.end.strftime('%d %b %Y')}"


def wells_label(names):
    return ", ".join(names) if names else "none"


def in_range(frame, start, end, column="date"):
    return frame[frame[column].between(start, end)]


def shows(*paragraphs):
    """The 'What it shows' text under a chart; empty paragraphs are skipped."""
    paragraphs = [p for p in paragraphs if p]
    if paragraphs:
        st.markdown(f"{text.SHOWS} {paragraphs[0]}")
        for paragraph in paragraphs[1:]:
            st.markdown(paragraph)


# ---------------------------------------------------------------------------------------------
# Helpers of the new pages
# ---------------------------------------------------------------------------------------------
def why(paragraph: str) -> None:
    """'Why this chart' paragraph, placed before every new chart."""
    st.markdown(f"**Why this chart.** {paragraph}")


def what(paragraph: str) -> None:
    """'What we see' paragraph, placed after every new chart (numbers computed, never hard-coded)."""
    st.markdown(f"**What we see.** {paragraph}")


def dark(fig: go.Figure, height: int = 420) -> go.Figure:
    """Same dark look as the original dashboard's charts."""
    fig.update_layout(template="plotly_dark", paper_bgcolor=style.BACKGROUND, plot_bgcolor=style.BACKGROUND,
                      height=height, margin=dict(l=70, r=30, t=40, b=60),
                      legend=dict(orientation="h", y=-0.22))
    return fig


def name(method: str) -> str:
    return vg.METHODS[method]


# ==========================================
# 2. SIDEBAR NAVIGATION  (original app + pages 3 to 6)
# ==========================================
st.sidebar.title(text.APP_TITLE)
page = st.sidebar.radio(text.PAGE_LABEL,
                        [text.FIELD_PAGE, text.WELL_PAGE, PAGE_STORY, PAGE_DATA, PAGE_BENCH, PAGE_RECON,
                         PAGE_3D])

st.sidebar.markdown("---")

on_stream = load_field()["days"]
on_stream = on_stream[on_stream["hours"] > 0]["date"]
min_date = on_stream.min().date()
max_date = on_stream.max().date()
start_date, end_date = st.sidebar.slider(
    text.RANGE_LABEL, value=(min_date, max_date), min_value=min_date, max_value=max_date, format="YYYY-MM-DD"
)

resolution = st.sidebar.radio(text.RESOLUTION_LABEL, [text.MONTHLY, text.DAILY], index=0)
is_monthly = resolution == text.MONTHLY

st.sidebar.markdown("---")
st.sidebar.caption(text.CREDIT)
st.sidebar.caption(SIDEBAR_NOTE)

# ==========================================
# PAGE 1: FIELD OVERVIEW  (original app, unchanged)
# ==========================================
if page == text.FIELD_PAGE:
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

# ==========================================
# PAGE 2: WELL DIAGNOSTICS  (original app, unchanged)
# ==========================================
elif page == text.WELL_PAGE:
    st.title(text.WELL_TITLE)
    st.markdown(text.WELL_INTRO)
    tables = load_field()
    days = tables["days"]
    well_tables = load_wells()
    start, end = pd.Timestamp(start_date), pd.Timestamp(end_date)
    unit = "Sm³/d, monthly average" if is_monthly else "Sm³/d"

    c_sel1, c_sel2 = st.columns([1, 3])
    with c_sel1:
        well_type = st.radio("Well type:", ["Producers", "Injectors"])
    role = wells.PRODUCER if well_type == "Producers" else wells.INJECTOR
    with c_sel2:
        well_list = well_tables["roles"][role]
        default_ix = well_list.index("F-14") if "F-14" in well_list else 0
        selected_well = st.selectbox("Well:", well_list, index=default_ix)

    life = well_tables["lives"].set_index(["well", "role"]).loc[(selected_well, role)]
    summary = wells.summary(days, selected_well, role, start, end)
    lo = max(start, life["start"])
    hi = min(end, life["end"])

    def well_heading():
        st.markdown(f"### {selected_well}")
        if summary is None:
            st.info(text.well_outside_range(selected_well, role, life["start"], life["end"]))
            return False
        volume = "Oil produced" if role == wells.PRODUCER else "Water injected"
        rate = "Oil rate while flowing" if role == wells.PRODUCER else "Injection rate while injecting"
        help_text = text.WELL_CARD_HELP
        c1, c2, c3 = st.columns(3)
        c1.metric(f"{volume} (million Sm³)", f"{summary['volume']:.2f}", help=help_text[volume])
        c2.metric("Uptime (% of hours)", f"{summary['uptime']:.1f}", help=help_text["Uptime"])
        c3.metric(f"{rate} (Sm³/d)", f"{summary['rate']:,.0f}", help=help_text[rate])
        st.caption(text.well_caption(selected_well, role, summary["start"], summary["end"]))
        return True

    if role == wells.PRODUCER:
        tab1, tab2, tab3 = st.tabs(["Individual Well", "Comparison", "Reservoir Pressure"])

        with tab1:
            if well_heading():
                series = in_window(well_series(selected_well, role, is_monthly), lo, hi, is_monthly)
                stops = well_stops(selected_well, role)
                arrival = tables["arrivals"]
                arrivals = {selected_well: arrival[selected_well]} if selected_well in arrival else {}
                marked = events.for_well(selected_well, lo, hi)

                st.markdown("### 1. Production")
                has_arrival = bool(arrivals) and lo <= arrivals[selected_well].start_time <= hi
                st.caption(text.well_production_plotted(selected_well, is_monthly, has_arrival, bool(marked)))
                st.plotly_chart(
                    figures.production(
                        series, arrivals, None, stops, lo, hi, is_monthly, figures.WELL_STOP_LABEL, marked
                    ),
                    width="stretch",
                )
                for event in marked:
                    st.markdown(f"**{event.when}.** {event.note}")

                st.markdown("### 2. Water Cut and Gas-Oil Ratio")
                st.caption(text.well_phase_plotted(selected_well))
                st.plotly_chart(
                    figures.phase(series, tables["regimes"], stops, lo, hi, figures.WELL_STOP_LABEL),
                    width="stretch",
                )

                st.markdown("### 3. Water Cut Against Cumulative Oil")
                st.caption(text.well_cut_cumulative_plotted(bool(marked)))
                st.plotly_chart(
                    well_figures.water_cut_against_cumulative(series, selected_well, marked),
                    width="stretch",
                )

                st.markdown("### 4. Downhole Pressure")
                flowing = in_range(well_tables["flowing"], lo, hi)
                flowing = flowing[flowing["well"] == selected_well]
                shut_in = in_range(well_tables["readings"], lo, hi)
                shut_in = shut_in[shut_in["well"] == selected_well]
                if flowing.empty and shut_in.empty:
                    st.info(text.no_gauge(selected_well))
                else:
                    st.caption(text.WELL_PRESSURE_PLOTTED)
                    hours = well_series(selected_well, role, False).loc[lo:hi, "hours"]
                    st.plotly_chart(
                        well_figures.well_pressure(
                            flowing,
                            shut_in,
                            hours,
                            well_tables["failed_from"].get(selected_well),
                            selected_well,
                            lo,
                            hi,
                        ),
                        width="stretch",
                    )
                    periods = well_tables["periods"]
                    mine = periods[(periods["well"] == selected_well) & periods["start"].between(lo, hi)]
                    speed = pressure.build_up_speed(mine, well_tables["readings"])
                    build_up = None
                    if not speed.empty:
                        row = speed.iloc[0]
                        build_up = text.build_up_sentence(
                            selected_well, int(row["periods"]), row["day_2_change"], row["day_3_change"]
                        )
                    failed_from = well_tables["failed_from"].get(selected_well)
                    failed = text.gauge_failed(failed_from) if failed_from is not None and failed_from <= hi else None
                    shows(text.WELL_PRESSURE_GENERAL, build_up, failed)

        with tab2:
            producers = well_tables["roles"][wells.PRODUCER]
            all_series = {
                w: in_window(well_series(w, wells.PRODUCER, is_monthly), start, end, is_monthly) for w in producers
            }
            all_series = {w: s for w, s in all_series.items() if len(s)}

            c1, c2 = st.columns(2)
            with c1:
                st.markdown("### 1. Oil Rate by Well")
                st.caption(text.comparison_rate_plotted(is_monthly))
                st.plotly_chart(
                    well_figures.lines_by_well(
                        {w: s["oil"] for w, s in all_series.items()}, f"Oil rate ({unit})", "%{y:,.0f} Sm³/d"
                    ),
                    width="stretch",
                )
            with c2:
                st.markdown("### 2. Water Cut by Well")
                st.caption(text.comparison_cut_plotted(is_monthly))
                field_series = in_window(tables["monthly"] if is_monthly else tables["daily"], start, end, is_monthly)
                st.plotly_chart(
                    well_figures.lines_by_well(
                        {w: s["water_cut"] for w, s in all_series.items()},
                        "Water cut (%)",
                        "%{y:.1f}%",
                        reference=field_series["water_cut"],
                    ),
                    width="stretch",
                )
            shows(text.COMPARISON_SHOWS)

            st.markdown("### 3. Well Rankings")
            st.caption(text.RANKINGS_PLOTTED)
            uptime = wells.uptime(days, wells.PRODUCER, start, end)
            c1, c2 = st.columns(2)
            with c1:
                st.plotly_chart(
                    well_figures.bars_by_well(uptime, "oil", "Oil produced in the range (million Sm³)", ".2f"),
                    width="stretch",
                )
            with c2:
                st.plotly_chart(
                    well_figures.bars_by_well(
                        uptime, "uptime", "Uptime over each well's own life (% of hours)", ".1f", top=100
                    ),
                    width="stretch",
                )

            st.markdown("### 4. Oil Rate While Flowing, by Year")
            st.caption(text.RATE_BY_YEAR_PLOTTED)
            st.plotly_chart(
                well_figures.rate_while_flowing(wells.rate_while_flowing(days, start, end)),
                width="stretch",
            )
            shows(text.RATE_BY_YEAR_SHOWS)

            st.markdown("### 5. Activity by Well")
            st.caption(text.ACTIVITY_PLOTTED)
            st.plotly_chart(
                well_figures.activity(wells.activity(days, start, end), wells.activity_rows(days)), width="stretch"
            )

        with tab3:
            readings = in_range(well_tables["readings"], start, end)
            st.markdown(text.RESERVOIR_INTRO)

            st.markdown("### 1. Shut-In Pressure by Well")
            if readings.empty:
                st.info(text.NO_SHUT_IN)
            else:
                st.caption(text.SHUT_IN_PLOTTED)
                st.plotly_chart(well_figures.shut_in_by_well(readings), width="stretch")
                shows(text.SHUT_IN_SHOWS)

            st.markdown("### 2. Build-Up After Shutting In")
            st.caption(text.BUILD_UP_PLOTTED)
            periods = well_tables["periods"]
            periods = periods[(periods["readings"] >= 5) & periods["start"].between(start, end)]
            labels = {
                f"{p.well}, from {p.start:%d %b %Y} ({p.days} days)": i
                for i, p in zip(periods.index, periods.itertuples())
            }
            preferred = [
                key for key in labels if key.startswith(("F-14, from 14 Aug 2012", "F-15 D, from 26 Nov 2014"))
            ]
            chosen = st.multiselect(text.BUILD_UP_CHOICE, list(labels), default=preferred or list(labels)[:2])
            if chosen:
                curves = {}
                for key in chosen:
                    period = periods.loc[labels[key]]
                    curves[key] = (period["well"], pressure.build_up(well_tables["readings"], period))
                st.plotly_chart(well_figures.build_ups(curves), width="stretch")
            in_range_periods = well_tables["periods"][well_tables["periods"]["start"].between(start, end)]
            speed = pressure.build_up_speed(in_range_periods, well_tables["readings"])
            if not speed.empty:
                st.dataframe(
                    speed.rename(
                        columns={
                            "well": "Well",
                            "periods": "Periods (3+ readings)",
                            "day_2_change": "Median change, day 1 to 2 (bar)",
                            "day_3_change": "Median change, day 2 to 3 (bar)",
                            "longest_days": "Longest period (days)",
                        }
                    ),
                    hide_index=True,
                    column_config={
                        "Median change, day 1 to 2 (bar)": st.column_config.NumberColumn(format="%.2f"),
                        "Median change, day 2 to 3 (bar)": st.column_config.NumberColumn(format="%.2f"),
                    },
                )
            shows(text.BUILD_UP_SHOWS)

            st.markdown("### 3. Same-Day Shut-In Readings")
            pairs = pressure.same_day(readings)
            if pairs.empty:
                st.info(text.NO_SAME_DAY)
            else:
                st.caption(text.SAME_DAY_PLOTTED)
                st.plotly_chart(well_figures.same_day(readings), width="stretch")
                table = (
                    pairs.assign(pair=pairs["well_a"] + " and " + pairs["well_b"])
                    .groupby("pair")
                    .agg(
                        days=("date", "size"),
                        median=("difference", "median"),
                        largest=("difference", lambda d: d.abs().max()),
                        first=("date", "min"),
                        last=("date", "max"),
                    )
                    .reset_index()
                )
                st.dataframe(
                    table.rename(
                        columns={
                            "pair": "Wells (first minus second)",
                            "days": "Shared days",
                            "median": "Median difference (bar)",
                            "largest": "Largest difference (bar)",
                            "first": "First",
                            "last": "Last",
                        }
                    ),
                    hide_index=True,
                    column_config={
                        "Median difference (bar)": st.column_config.NumberColumn(format="%.1f"),
                        "Largest difference (bar)": st.column_config.NumberColumn(format="%.1f"),
                        "First": st.column_config.DateColumn(format="D MMM YYYY"),
                        "Last": st.column_config.DateColumn(format="D MMM YYYY"),
                    },
                )
                shows(text.SAME_DAY_SHOWS)

    else:
        if well_heading():
            series = in_window(well_series(selected_well, role, is_monthly), lo, hi, is_monthly)
            st.markdown("### 1. Injection")
            st.caption(text.injection_plotted(is_monthly))
            st.plotly_chart(
                well_figures.injection(series, well_stops(selected_well, role), lo, hi, is_monthly),
                width="stretch",
            )

# ==========================================
# PAGE 3: FROM WOR FORECASTING TO A VIRTUAL DOWNHOLE GAUGE
# ==========================================
elif page == PAGE_STORY:
    st.title("From WOR forecasting to a virtual downhole gauge")
    st.markdown(
        "Pages 1 and 2 describe what happened on Volve. The following pages ask what machine learning can add. "
        "Volve is one of the very few fields whose full daily production record is public: eight years, seven "
        "wells, pressures, temperatures, chokes and volumes. That makes it a realistic test bench for a question "
        "every operator faces: which quantities can be learned from the data that is already recorded, and which "
        "cannot? This section tells the story honestly. Our first target, the future water-oil ratio (WOR), did "
        "not give reliable results. We explain why, and how it led us to a second target, the downhole pressure "
        "estimated from surface data (a *virtual downhole gauge*), which works and answers a real need on this "
        "field. Page 4 shows the data, page 5 the benchmark against engineering baselines, page 6 the "
        "reconstruction of the pressures that were never measured.")

    st.markdown("### First attempt: forecasting the WOR")
    st.markdown(
        "We tried to forecast each producer's WOR 6 months ahead from its history and from the water injected by "
        "F-4 and F-5, delayed by the lag found between injector and producer. Models were trained on months before "
        "2014 and scored on 2014–2016. The error is measured on log10(WOR): 0.3 means a WOR right within a factor "
        "of 2.")
    recap = WOR_RECAP.copy()
    recap["WOR right within a factor of"] = recap.iloc[:, 1].map(lambda e: f"×{10 ** e:.2f}")
    st.dataframe(recap, hide_index=True, width="stretch")
    st.caption("Results of our previous app (production2.py), recalled here, not recomputed.")
    st.markdown(
        f"- Machine learning only beat the simple rules at 6, 9 and 12 months, never at 3 months; at 6 months it "
        f"reduced the error from {WOR_BEST_BASELINE} to {WOR_BEST_ML}, i.e. a WOR still only right within a factor "
        f"of {10 ** WOR_BEST_ML:.1f}.\n"
        "- Adding the injection usually made the model **worse**, not better.\n"
        "- The injection simulator reacted strongly when the injection was changed, but the model with injection "
        "was not more accurate: that reaction cannot be trusted to decide how much water to inject.")

    st.markdown("### Diagnosis")
    st.markdown(
        "- **The future WOR depends on reservoir physics that the file does not contain**: where the water front "
        "is, the permeability between wells, the faults. No surface measurement of today tells when water will "
        "break through tomorrow.\n"
        "- **Too few samples**: one value per well and per month gives about 120 training rows. A flexible model "
        "learns noise.\n"
        "- **The injection acts as a proxy for time**: injection rates changed over the years while every well "
        "matured, so the model used them as a calendar rather than as a cause.")

    st.markdown("### New target: the downhole pressure, from surface data")
    st.markdown(
        "The bottomhole pressure (BHP) of a flowing well is tied to surface measurements **on the same day** by "
        "physics:")
    st.latex(r"\text{BHP} = \text{WHP} + \underbrace{\rho_{\text{mix}}\, g\, h}_{\text{hydrostatic: water cut, GOR}}"
             r" + \underbrace{\Delta p_{\text{friction}}}_{\text{rate}}")
    st.markdown(
        "This target suits machine learning much better:\n"
        "- the relation is immediate and physical, not a forecast of an unobserved future;\n"
        "- there are **thousands of daily samples** with a working gauge, instead of about 120 months;\n"
        "- it answers a **real business need**: the gauge of F-12, Volve's largest producer, failed in "
        "October 2010 and was never replaced, and F-5 never had one. Without BHP, the drawdown and the "
        "productivity of these wells cannot be followed.\n\n"
        "We also tested a *virtual flow meter* (the daily rate estimated from the sensors); it did not beat the "
        "simple rule \"last well test held constant\", so we did not keep it.")

# ==========================================
# PAGE 4: DATA AND GAUGE AVAILABILITY
# ==========================================
elif page == PAGE_DATA:
    df = vg.production_days()
    summary = vg.gauge_summary()
    st.title("Data and gauge availability")
    st.markdown(
        f"We keep the **full producing days of the oil producers**: production rows of type OP, at least "
        f"{vg.MIN_HOURS} hours on stream and some oil produced. That leaves {len(df):,} well-days. A downhole "
        f"pressure of {vg.MIN_VALID_BHP:.0f} bar or less is a dead or missing gauge and is treated as missing. "
        "Numeric columns are coerced, so a corrupted cell becomes missing instead of breaking the column. Three "
        "features are derived: liquid rate (oil + water), water cut (water / liquid) and GOR (gas / oil).")

    st.markdown("### 1. When did each well have a working downhole gauge?")
    why("Before learning anything, we need to know where the target exists. The model can only learn on days with "
        "a valid gauge reading, and it is meant to fill the days without one. We expect most wells to be almost "
        "complete, F-12 to lose its gauge in 2010 and F-5 never to have one.")
    fig = go.Figure()
    for status, colour, label in [(True, style.OIL, "valid gauge reading"), (False, style.EVENT, "no valid reading")]:
        part = df[df["valid"] == status]
        fig.add_scatter(x=part["DATEPRD"], y=part["well"], mode="markers", name=label,
                        marker=dict(color=colour, size=6, symbol="line-ns-open"))
    fig.update_layout(xaxis_title="Date", yaxis_title="Producer",
                      yaxis=dict(categoryorder="array", categoryarray=list(reversed(vg.wells()))))
    st.plotly_chart(dark(fig, 360), width="stretch")
    f12, f5 = summary.loc["F-12"], summary.loc["F-5"]
    complete = summary.drop(index=["F-12", "F-5"])
    share = complete["valid_days"].sum() / complete["producing_days"].sum()
    what(f"Of {summary['producing_days'].sum():,} producing days, {summary['valid_days'].sum():,} have a valid "
         f"reading. F-12's gauge gave its last valid reading on {f12['last_valid']:%d %B %Y}: after that, "
         f"{f12['missing_days']:,} producing days ({f12['missing_days'] / f12['producing_days']:.0%} of its life) "
         f"have no downhole pressure. F-5 produced {f5['producing_days']} days in 2016 with no valid reading at all. "
         f"The other wells ({', '.join(complete.index)}) have a reading on {share:.1%} of their producing days. "
         f"These {summary['missing_days'].sum():,} missing days are what the virtual gauge must fill.")

    st.markdown("### 2. Downhole pressure against wellhead pressure")
    why("If BHP were just WHP plus a constant, a lookup would do and no model would be needed. Physics says the "
        "fluid column between the two gauges weighs more when it holds more water. We expect points with the same "
        "WHP to have a higher BHP when the water cut is high.")
    valid = df[df["valid"] & df["AVG_WHP_P"].notna()]
    fig = go.Figure(go.Scattergl(
        x=valid["AVG_WHP_P"], y=valid[vg.TARGET], mode="markers",
        marker=dict(size=4, color=valid["water_cut"], colorscale="Viridis", cmin=0, cmax=1, opacity=0.6,
                    colorbar=dict(title="Water cut", tickformat=".0%")),
        text=valid["well"], hovertemplate="%{text}<br>WHP %{x:.1f} bar<br>BHP %{y:.1f} bar<extra></extra>"))
    fig.update_layout(xaxis_title="Wellhead pressure, WHP (bar)", yaxis_title="Downhole pressure, BHP (bar)")
    st.plotly_chart(dark(fig, 460), width="stretch")
    r = valid["AVG_WHP_P"].corr(valid[vg.TARGET])
    band = vg.bhp_at_similar_whp(df)
    text_b = (f"Across {len(valid):,} valid days, BHP and WHP have a correlation of only {r:.2f}: WHP alone does "
              "not set the downhole pressure. ")
    if band:
        diff = band["bhp_high_wc"] - band["bhp_low_wc"]
        text_b += (f"At similar wellhead pressures ({band['whp_low']:.0f} to {band['whp_high']:.0f} bar), the median "
                   f"BHP is {band['bhp_low_wc']:.0f} bar on days with a water cut below 20 % ({band['n_low']} days) "
                   f"and {band['bhp_high_wc']:.0f} bar above 70 % ({band['n_high']} days), a difference of "
                   f"{diff:.0f} bar. ")
        text_b += ("That is the heavier water column predicted by physics, so water cut and rates must be features "
                   "of the model, not only WHP." if diff > 0 else
                   "Unexpectedly, the high water-cut days do not show a higher BHP here: other effects (rate, choke, "
                   "well) dominate in this band.")
    what(text_b)

# ==========================================
# PAGE 5: VIRTUAL DOWNHOLE GAUGE — BENCHMARK
# ==========================================
elif page == PAGE_BENCH:
    train, test = vg.split_valid_days()
    result = vg.benchmark()
    overall = vg.scores(result)
    per_well = vg.scores(result, "well")
    gain = vg.improvement(overall)
    mae = overall["MAE (bar)"]

    st.title("Virtual downhole gauge: benchmark")
    st.markdown(
        "**Target:** the daily downhole pressure, `AVG_DOWNHOLE_PRESSURE` (bar).  \n"
        "**Features, surface data only:** wellhead pressure and temperature, choke opening and pressure drop "
        "across the choke, oil, water and gas volumes, liquid rate, water cut, GOR, and the well (categorical).")
    st.warning(
        "**Leakage avoided.** `AVG_DP_TUBING` is never used: it is BHP − WHP, so it contains the answer. "
        "`AVG_DOWNHOLE_TEMPERATURE` is never used either: it comes from the same downhole gauge and disappears "
        "exactly when the gauge fails, which is when the virtual gauge is needed.")
    split = pd.DataFrame({
        "train days": train.groupby("well").size(), "test days": test.groupby("well").size(),
        "test from": test.groupby("well")["DATEPRD"].min().dt.strftime("%d %b %Y"),
        "test to": test.groupby("well")["DATEPRD"].max().dt.strftime("%d %b %Y")})
    st.markdown(
        f"**Split simulating a gauge failure.** For each well, its valid days in date order: the first "
        f"{vg.TRAIN_SHARE:.0%} are known ({len(train):,} days), the last {1 - vg.TRAIN_SHARE:.0%} are hidden as if "
        f"the gauge had failed ({len(test):,} days). No shuffling, and no hyperparameter was tuned on the test days "
        "(they are fixed a priori).")
    st.dataframe(split, width="stretch")
    st.markdown(
        "**Five methods.** Three engineer's baselines, computed per well from its training days only: "
        f"(1) the training mean; (2) the last known value held constant, i.e. the mean of the last "
        f"{vg.LAST_VALUE_DAYS} training days, what an engineer would do after a failure; (3) the linear trend of "
        f"the last {vg.TREND_DAYS} training days, extrapolated. Two models on the surface features: (4) a linear "
        "regression with the well one-hot encoded; (5) gradient boosting with the well as a categorical feature.")

    st.markdown("### 1. Error of the five methods")
    why("This is the main result: does a model using today's surface data estimate the downhole pressure better "
        "than an engineer holding the last known value? We expect the trend to drift, the mean to be poor, and "
        "the models to win because they see the water cut and the rates of the day.")
    order = list(vg.METHODS)
    fig = go.Figure(go.Bar(
        x=[mae[m] for m in order], y=[name(m) for m in order], orientation="h",
        marker_color=[METHOD_COLOURS[m] for m in order],
        text=[f"{mae[m]:.1f} bar · R² {overall.loc[m, 'R²']:.2f}" for m in order], textposition="outside"))
    fig.update_layout(xaxis_title="Mean absolute error on the test days (bar)", yaxis_autorange="reversed",
                      xaxis_range=[0, mae.max() * 1.35], showlegend=False)
    st.plotly_chart(dark(fig, 340), width="stretch")
    best = mae.idxmin()
    text_a = (f"The best method overall is **{name(best)}**, with a mean error of {mae[best]:.1f} bar "
              f"(R² {overall.loc[best, 'R²']:.2f}). The best model, {name(gain['best_ml'])} ({gain['mae_ml']:.1f} "
              f"bar), against the best baseline, {name(gain['best_base'])} ({gain['mae_base']:.1f} bar): ")
    if gain["pct"] > 0:
        text_a += f"**{gain['pct']:.0f} % lower error**. "
    else:
        text_a += f"the models do **not** beat the baseline ({-gain['pct']:.0f} % higher error). "
    text_a += (f"The training mean ({mae['mean']:.1f} bar) and the extrapolated trend ({mae['trend']:.1f} bar) are "
               "the weakest: the pressure does change after the training period, and a straight line drifts away "
               "from it.")
    if mae["linear"] > mae["last"]:
        text_a += (f" The linear regression ({mae['linear']:.1f} bar) does not beat the last value held "
                   f"({mae['last']:.1f} bar): the relation is not linear enough for it.")
    what(text_a)

    st.markdown("### 2. Error per well")
    why("An average can hide a well where the model fails. A virtual gauge must be checked well by well before it "
        "is trusted on any of them. We expect gradient boosting to win on most wells, but not necessarily all.")
    table = per_well["MAE (bar)"].unstack()[order]
    fig = go.Figure(go.Heatmap(
        z=table.to_numpy(), x=[name(m) for m in order], y=list(table.index), colorscale="Reds",
        text=table.round(1).to_numpy(), texttemplate="%{text}", colorbar=dict(title="MAE (bar)"),
        hovertemplate="%{y} · %{x}<br>MAE %{z:.1f} bar<extra></extra>"))
    fig.update_layout(xaxis_title="Method", yaxis_title="Producer", yaxis_autorange="reversed")
    st.plotly_chart(dark(fig, 380), width="stretch")
    with st.expander("R² per well"):
        st.dataframe(per_well["R²"].unstack()[order].rename(columns=vg.METHODS).round(2), width="stretch")
    winners = table.idxmin(axis=1)
    gb_wins = [w for w in table.index if winners[w] == "gb"]
    exceptions = [f"{w} ({name(winners[w])}: {table.loc[w, winners[w]]:.1f} bar against {table.loc[w, 'gb']:.1f} "
                  f"for gradient boosting)" for w in table.index if winners[w] != "gb"]
    test_share = result.groupby("well").size() / len(result)
    text_b = f"Gradient boosting is the best method on {len(gb_wins)} of {len(table)} wells ({', '.join(gb_wins) or 'none'}). "
    if exceptions:
        text_b += ("The gain is **not uniform**. Another method wins on " + "; ".join(exceptions) + ". ")
    if gb_wins and len(gb_wins) < len(table) / 2:
        text_b += (f"Its overall lead therefore comes from {', '.join(gb_wins)}, which "
                   f"{'holds' if len(gb_wins) == 1 else 'hold'} "
                   f"{test_share[gb_wins].sum():.0%} of the test days; the linear regression is the better choice on "
                   f"{sum(winners == 'linear')} wells. ")
    if "F-12" in table.index and table.loc["F-12", "linear"] < table.loc["F-12", "gb"]:
        text_b += ("On F-12, the test period is the months before the gauge failed, when its water cut was rising "
                   "fast beyond anything seen in training: trees cannot extrapolate outside the values they learned, "
                   "a linear relation can. This matters for page 6, where F-12 is reconstructed.")
    what(text_b)

    st.markdown("### 3. Measured and estimated pressure on the test period")
    why("Errors become concrete on a time series: we see whether a method follows the ups and downs of the real "
        "pressure or only its level, and whether it drifts with time after the simulated failure.")
    c1, c2 = st.columns([1, 2])
    well = c1.selectbox("Well", list(table.index), index=list(table.index).index("F-14") if "F-14" in table.index else 0)
    shown = c2.multiselect("Methods", order, default=["gb", "last", "linear"], format_func=name)
    w = result[result["well"] == well]
    fig = go.Figure()
    fig.add_scatter(x=w["DATEPRD"], y=w["q_high"], mode="lines", line=dict(width=0), showlegend=False,
                    hoverinfo="skip")
    fig.add_scatter(x=w["DATEPRD"], y=w["q_low"], mode="lines", line=dict(width=0), fill="tonexty",
                    fillcolor="rgba(230, 159, 0, 0.18)", name="gradient boosting 10–90 % band")
    fig.add_scatter(x=w["DATEPRD"], y=w[vg.TARGET], mode="markers", name="measured BHP",
                    marker=dict(color=MEASURED_COLOUR, size=4))
    for m in shown:
        fig.add_scatter(x=w["DATEPRD"], y=w[f"pred_{m}"], mode="lines", name=name(m),
                        line=dict(color=METHOD_COLOURS[m], width=2))
    fig.update_layout(xaxis_title="Date", yaxis_title="Downhole pressure (bar)")
    st.plotly_chart(dark(fig, 440), width="stretch")
    mae_w = table.loc[well]
    bias = float((w["pred_gb"] - w[vg.TARGET]).mean())
    what(f"On {well}, over {len(w)} test days from {w['DATEPRD'].min():%b %Y} to {w['DATEPRD'].max():%b %Y}, the most "
         f"accurate method is {name(mae_w.idxmin())} ({mae_w.min():.1f} bar). Gradient boosting errs by "
         f"{mae_w['gb']:.1f} bar on average, with a mean bias of {bias:+.1f} bar "
         f"({'over' if bias > 0 else 'under'}-estimation), against {mae_w['last']:.1f} bar for the last value held. "
         + ("Here the model follows the measured variations that a constant cannot."
            if mae_w["gb"] < mae_w["last"] else
            "Here the model does not do better than holding the last value: on this well the surface data of the "
            "test period are not enough to beat a constant."))

    st.markdown("### 4. Distribution of the errors")
    why("A mean error says nothing about large misses. For a gauge, an occasional 40-bar error matters more than "
        "many 2-bar ones. We compare the residuals of gradient boosting with those of the best baseline; a good "
        "virtual gauge has a narrow distribution centred on zero.")
    base = gain["best_base"]
    fig = go.Figure()
    for m in [base, "gb"]:
        fig.add_histogram(x=result[f"pred_{m}"] - result[vg.TARGET], name=name(m), opacity=0.65, nbinsx=80,
                          marker_color=METHOD_COLOURS[m])
    fig.update_layout(barmode="overlay", xaxis_title="Residual = estimated − measured BHP (bar)",
                      yaxis_title="Number of test days")
    st.plotly_chart(dark(fig, 380), width="stretch")
    stats = {}
    for m in [base, "gb"]:
        res = result[f"pred_{m}"] - result[vg.TARGET]
        stats[m] = (float(res.median()), float((res.abs() <= 10).mean()), float(res.abs().quantile(0.9)))
    what(f"Gradient boosting is within ±10 bar on {stats['gb'][1]:.0%} of the test days, against "
         f"{stats[base][1]:.0%} for {name(base).lower()}. Its median residual is {stats['gb'][0]:+.1f} bar "
         f"(baseline: {stats[base][0]:+.1f} bar), and 90 % of its errors stay below {stats['gb'][2]:.0f} bar "
         f"(baseline: {stats[base][2]:.0f} bar). "
         + ("The tail of large errors is shorter with the model. " if stats["gb"][2] < stats[base][2] else
            "The tail of large errors is not shorter with the model: some days remain badly estimated. ")
         + ("Both distributions are shifted below zero: the downhole pressure rose after the training period "
            "(pressure support by injection, page 1), and both methods under-estimate it."
            if stats["gb"][0] < -3 and stats[base][0] < -3 else ""))

    st.markdown("### 5. Which surface measurements does the model use?")
    why("A model can be accurate for the wrong reasons. Permutation importance shuffles one feature at a time on "
        "the test days and measures how much the error grows. If the model follows the physics, the features that "
        "set the weight of the fluid column (water cut, water volume) and the friction (rates) should matter.")
    imp = vg.permutation_importances()
    labels = {"AVG_WHP_P": "Wellhead pressure", "AVG_WHT_P": "Wellhead temperature",
              "AVG_CHOKE_SIZE_P": "Choke opening", "DP_CHOKE_SIZE": "Pressure drop across choke",
              "BORE_OIL_VOL": "Oil volume", "BORE_WAT_VOL": "Water volume", "BORE_GAS_VOL": "Gas volume",
              "liquid": "Liquid rate", "water_cut": "Water cut", "GOR": "GOR", "well": "Well"}
    fig = go.Figure(go.Bar(x=imp.values, y=[labels[f] for f in imp.index], orientation="h",
                           marker_color=[style.VRR if v > 0 else "#6B7280" for v in imp.values]))
    fig.update_layout(xaxis_title="Increase of the test MAE when the feature is shuffled (bar)", showlegend=False)
    st.plotly_chart(dark(fig, 420), width="stretch")
    top = imp.sort_values(ascending=False)
    negative = [labels[f] for f in imp.index if imp[f] < 0]
    whp_rank = list(top.index).index("AVG_WHP_P") + 1
    text_e = ("The three most useful measurements are " +
              ", ".join(f"{labels[f].lower()} (+{top[f]:.1f} bar)" for f in top.index[:3]) + ". ")
    if {"water_cut", "BORE_WAT_VOL"} & set(top.index[:3]):
        text_e += "Water features rank at the top, consistent with the weight of the fluid column in the physics. "
    if whp_rank > 3:
        text_e += (f"Surprisingly, the wellhead pressure only ranks {whp_rank} of {len(top)} (+{top['AVG_WHP_P']:.1f} "
                   "bar): within one well it varies little over the test period, and part of its information is "
                   "carried by the choke and the rates. ")
    if negative:
        text_e += (f"Shuffling {', '.join(negative)} slightly *reduces* the error: these features add noise on the "
                   "test period; the field-wide GOR allocation shown on page 1 is a likely reason for GOR.")
    what(text_e)

# ==========================================
# PAGE 6: RECONSTRUCTING MISSING PRESSURES + GENERAL CONCLUSION
# ==========================================
elif page == PAGE_RECON:
    rec = vg.reconstruct()
    result = vg.benchmark()
    overall = vg.scores(result)
    gain = vg.improvement(overall)
    coverage = vg.band_coverage(result)
    err80 = vg.error_quantile(result, 0.8)
    missing = rec[~rec["valid"]]
    per_well_missing = missing.groupby("well").size()

    st.title("Reconstructing missing pressures with ML")
    st.markdown(
        f"The gradient boosting model is now retrained on **all {int(rec['valid'].sum()):,} valid days** and "
        f"applied to the {len(missing):,} producing days without a valid gauge reading: "
        + ", ".join(f"{w} ({n} days)" for w, n in per_well_missing.sort_values(ascending=False).items()) + ".")
    st.markdown(
        f"**Uncertainty.** Two extra gradient boosting models predict the 10th and 90th percentiles of BHP. In the "
        f"benchmark of page 5, this band contained only **{coverage:.0%}** of the measured test days instead of "
        "80 %: it captures the day-to-day scatter, not the error of applying the model months after its training "
        f"data. So we also show an empirical band, ± {err80:.0f} bar, the error that gradient boosting did not "
        "exceed on 80 % of the simulated failures. The linear regression, which extrapolated better on F-12 in the "
        "benchmark, is drawn as a cross-check.")

    st.markdown("### 1. Measured and reconstructed downhole pressure")
    why("This is what the virtual gauge delivers: a downhole pressure for every producing day, including the years "
        "when it was never measured. We expect the reconstruction to continue smoothly from the last measured "
        "values, and we need to see where it is an extrapolation (shaded) rather than an interpolation.")
    candidates = list(per_well_missing.sort_values(ascending=False).index)
    well = st.selectbox("Well", candidates, index=candidates.index("F-12") if "F-12" in candidates else 0)
    w = rec[rec["well"] == well]
    fig = go.Figure()
    for start, end in vg.flag_runs(w["DATEPRD"], w["out_of_range"]):
        fig.add_vrect(x0=start, x1=end + pd.Timedelta(days=1), fillcolor="rgba(248, 113, 113, 0.12)",
                      line_width=0, layer="below")
    fig.add_scatter(x=w["DATEPRD"], y=w["bhp_pred"] + err80, mode="lines", line=dict(width=0), showlegend=False,
                    hoverinfo="skip")
    fig.add_scatter(x=w["DATEPRD"], y=w["bhp_pred"] - err80, mode="lines", line=dict(width=0), fill="tonexty",
                    fillcolor="rgba(230, 159, 0, 0.10)", name=f"empirical band (± {err80:.0f} bar)")
    fig.add_scatter(x=w["DATEPRD"], y=w["bhp_high"], mode="lines", line=dict(width=0), showlegend=False,
                    hoverinfo="skip")
    fig.add_scatter(x=w["DATEPRD"], y=w["bhp_low"], mode="lines", line=dict(width=0), fill="tonexty",
                    fillcolor="rgba(230, 159, 0, 0.30)", name="quantile band (10–90 %)")
    fig.add_scatter(x=w["DATEPRD"], y=w["bhp_pred"], mode="lines", name="reconstructed BHP (gradient boosting)",
                    line=dict(color=style.VRR, width=1.5))
    fig.add_scatter(x=w["DATEPRD"], y=w["bhp_linear"], mode="lines", name="linear regression (cross-check)",
                    line=dict(color=style.WATER, width=1, dash="dot"))
    measured = w[w["valid"]]
    fig.add_scatter(x=measured["DATEPRD"], y=measured[vg.TARGET], mode="markers", name="measured BHP",
                    marker=dict(color=MEASURED_COLOUR, size=3))
    fig.update_layout(xaxis_title="Date", yaxis_title="Downhole pressure (bar)")
    st.plotly_chart(dark(fig, 480), width="stretch")
    st.caption("Red shading: days where the water cut, the wellhead pressure or the liquid rate is outside the range "
               "this well showed on its valid days (or the well never had a gauge): the reconstruction is an "
               "extrapolation there.")
    w_missing = w[~w["valid"]]
    out_share = float(w_missing["out_of_range"].mean())
    gap = float((w_missing["bhp_pred"] - w_missing["bhp_linear"]).abs().mean())
    text_r = f"{len(w_missing):,} days of {well} are reconstructed. "
    junction = vg.junction_check(rec, well)
    if junction:
        jump = junction["reconstructed"] - junction["measured"]
        text_r += (f"At the gauge failure ({junction['last_valid']:%d %b %Y}), the last 30 measured days average "
                   f"{junction['measured']:.0f} bar and the first 30 reconstructed days {junction['reconstructed']:.0f} "
                   f"bar, a step of {jump:+.0f} bar"
                   + (", so the reconstruction continues the measurements plausibly. " if abs(jump) <= err80 else
                      ", larger than the typical error: the start of the reconstruction is doubtful. "))
    else:
        text_r += "This well never had a valid gauge day: the model has never seen it, everything is extrapolation. "
    if well == "F-5":
        text_r += "F-5 is an unseen category for the model, which therefore treats it like an average producer. "
    text_r += (f"{out_share:.0%} of these days are outside the well's training range"
               + (f" (mostly water cut: it reached {w_missing['water_cut'].max():.0%} against a maximum of "
                  f"{w.loc[w['valid'], 'water_cut'].max():.0%} while the gauge worked). "
                  if w["valid"].any() else ". ")
               + f"Gradient boosting and linear regression differ by {gap:.0f} bar on average over these days. ")
    text_r += ("Where they disagree and the days are shaded, the reconstructed pressure should be read as an order "
               "of magnitude, not as a measurement." if out_share > 0.5 or gap > err80 else
               "The two models agree within the typical error, which supports the reconstruction.")
    what(text_r)

    st.markdown("### General conclusion")
    pw = vg.scores(result, "well")["MAE (bar)"].unstack()
    winners = pw.idxmin(axis=1)
    gb_wells = list(winners[winners == "gb"].index)
    linear_wells = list(winners[winners == "linear"].index)
    f12_out = float(rec[(rec["well"] == "F-12") & ~rec["valid"]]["out_of_range"].mean())
    st.markdown(
        f"**What failed, and why.** Forecasting the WOR months ahead did not give a reliable model: at best a WOR "
        f"within a factor of {10 ** WOR_BEST_ML:.1f}, and the injection made it worse. The future WOR depends on "
        "unobserved reservoir physics, there were only about 120 monthly samples, and the injection acted as a "
        "proxy for time.\n\n"
        f"**What works, and why.** Estimating today's downhole pressure from today's surface data does: on simulated "
        f"gauge failures, gradient boosting errs by {gain['mae_ml']:.1f} bar on average, {gain['pct']:.0f} % less "
        f"than {name(gain['best_base']).lower()} ({gain['mae_base']:.1f} bar). The relation is physical and "
        f"same-day, and thousands of daily samples are available. But it is the best method on only "
        f"{len(gb_wells)} of {len(pw)} wells ({', '.join(gb_wells) or 'none'}); the linear regression wins on "
        f"{', '.join(linear_wells) or 'none'}. A virtual gauge must therefore be validated, and its model chosen, "
        "well by well.\n\n"
        f"**Limits.** One field, five wells with a gauge, and no reservoir pressure in the file. {f12_out:.0%} of "
        f"F-12's reconstructed days lie outside its training range, where trees cannot extrapolate. The quantile "
        f"band covered only {coverage:.0%} of the test days, so the uncertainty is better read from the empirical "
        f"± {err80:.0f} bar.\n\n"
        "**Next steps.** Use the reconstructed BHP to follow F-12's drawdown and productivity index after 2010; add "
        "physics-informed features (hydrostatic head computed from water cut and well depth, friction from the "
        "rate) so that the model extrapolates better at high water cut; test the approach on other open fields.")

# ==========================================
# PAGE 7: VOLVE 3D FIELD  (code in Claude_code_ESMIA/Volve_3D/volve3d_views.py)
# ==========================================
elif page == PAGE_3D:
    st.sidebar.markdown("---")
    volve3d_views.render_html_view(st.sidebar)
