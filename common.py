"""Shared paths, loaders and helpers of every page of app.py.

- Pages 1-2 (original dashboard by ser-arthur): load_field, load_wells, well_series, well_stops, in_window, ...
  and sidebar_filters (date range + resolution, shown on pages 1-2 only).
- Pages 3-11 (virtual downhole gauge): RESULTS, read_result, read_meta, why, what, dark, add_shutins, ...
  They only READ the latest results/<date>_<hash>/ folder written by run_v4.py.
- Pages 12-13 (3D field, safe drilling): paths of Volve_3D/ and data/drilling/.
"""

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# --- Paths (relative to this file) ---
APP_DIR = Path(__file__).resolve().parent
ORIGINAL_DIR = APP_DIR / "original_dashboard"
DATA_FILE = APP_DIR / "data" / "oilwell_production_data.xlsx"
DRILLING_CSV = APP_DIR / "data" / "drilling" / "volve_geomechanics_1m.csv"
VOLVE_3D_DIR = APP_DIR / "Volve_3D"
HISTORY_DIR = APP_DIR / "history"
FULL_SERIES_HTML = APP_DIR / "figures" / "full_series_v4.html"

for p in (ORIGINAL_DIR, VOLVE_3D_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
from dashboard import style, text  # noqa: E402
from volve import data, field, pressure, states, wells  # noqa: E402


def latest_results() -> Path | None:
    """Newest results/<date>_<hash>/ folder that contains a meta.json."""
    root = APP_DIR / "results"
    found = [d for d in root.glob("*_*") if (d / "meta.json").exists()] if root.exists() else []
    return max(found, key=lambda d: (d / "meta.json").stat().st_mtime) if found else None


RESULTS = latest_results()

# ---------------------------------------------------------------------------------------------
# Constants of the virtual-gauge pages
# ---------------------------------------------------------------------------------------------
# Results of our first attempt (6-month WOR forecast). Hard-coded on purpose: recalled, not recomputed.
WOR_RECAP = pd.DataFrame({
    "Method": ["Last value held", "12-month trend", "Gradient boosting without injection",
               "Gradient boosting with injection"],
    "Error on log10(WOR), 2014–2016 test months": [0.405, 0.361, 0.302, 0.341],
})
WOR_BEST_ML, WOR_BEST_BASELINE = 0.302, 0.361

TARGET = "AVG_DOWNHOLE_PRESSURE"
V1_COLOUR, V4_COLOUR, LEVEL_COLOUR, BASE_COLOUR = style.VRR, "#22D3EE", "#FACC15", "#9CA3AF"
COLOURS = {"v1": V1_COLOUR, "v4": V4_COLOUR, "Last value held": BASE_COLOUR}
SHUTIN_FILL = "rgba(148, 163, 184, 0.16)"
MEASURED_COLOUR = "#FFFFFF"
FLAG_COLOUR = "#F87171"
OOR_COLOUR = "#FB923C"


# ==========================================
# Pages 1-2: loaders and helpers of the original app (unchanged)
# ==========================================
@st.cache_data
def load_field():
    # Only change from the original: the workbook path (DATA_FILE, in data/)
    days = states.classify(data.load_daily(DATA_FILE))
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


def sidebar_filters():
    """Date range + resolution of the original app (sidebar), shown on pages 1-2 only.

    The chosen values are kept in session_state so they survive a visit to another page.
    Returns (start_date, end_date, is_monthly).
    """
    on_stream = load_field()["days"]
    on_stream = on_stream[on_stream["hours"] > 0]["date"]
    min_date = on_stream.min().date()
    max_date = on_stream.max().date()
    kept_range = st.session_state.get("flt_range", (min_date, max_date))
    kept_res = st.session_state.get("flt_resolution", text.MONTHLY)

    st.sidebar.markdown("---")
    start_date, end_date = st.sidebar.slider(
        text.RANGE_LABEL, value=kept_range, min_value=min_date, max_value=max_date, format="YYYY-MM-DD",
        key="w_range",
    )
    resolution = st.sidebar.radio(text.RESOLUTION_LABEL, [text.MONTHLY, text.DAILY],
                                  index=[text.MONTHLY, text.DAILY].index(kept_res), key="w_resolution")
    st.session_state["flt_range"] = (start_date, end_date)
    st.session_state["flt_resolution"] = resolution
    st.sidebar.markdown("---")
    st.sidebar.caption(text.CREDIT)
    return start_date, end_date, resolution == text.MONTHLY


# ==========================================
# Pages 3-11: helpers of the virtual-gauge pages (they read results/, written by run_v4.py)
# ==========================================
def why(paragraph: str) -> None:
    """'Why this chart' paragraph, placed before every new chart."""
    st.markdown(f"**Why this chart.** {paragraph}")


def what(paragraph: str) -> None:
    """'What we see' paragraph, placed after every new chart (numbers read from results/, never typed)."""
    st.markdown(f"**What we see.** {paragraph}")


def dark(fig: go.Figure, height: int = 420) -> go.Figure:
    """Same dark look as the original dashboard's charts."""
    fig.update_layout(template="plotly_dark", paper_bgcolor=style.BACKGROUND, plot_bgcolor=style.BACKGROUND,
                      height=height, margin=dict(l=70, r=30, t=40, b=60), legend=dict(orientation="h", y=-0.22))
    return fig


def require_results() -> None:
    if RESULTS is None:
        st.error("No results yet. Run `python run_v4.py` once (about 3 minutes), then reload this page.")
        st.stop()


@st.cache_data
def read_result(name: str, index_col=None, dates: tuple = ()) -> pd.DataFrame:
    """One precomputed table of the latest results folder (CSV)."""
    return pd.read_csv(RESULTS / name, index_col=index_col, parse_dates=list(dates))


@st.cache_data
def read_meta() -> dict:
    return json.loads((RESULTS / "meta.json").read_text(encoding="utf-8"))


def daily(frame: pd.DataFrame) -> pd.DataFrame:
    """Re-index one well's rows on every calendar day so that plot lines break on missing days."""
    out = frame.set_index("DATEPRD").sort_index()
    out = out[~out.index.duplicated()]
    out = out.reindex(pd.date_range(out.index.min(), out.index.max(), freq="D"))
    out.index.name = "DATEPRD"
    return out.reset_index()


def add_shutins(fig: go.Figure, well: str, start, end) -> None:
    """Grey bands on the TRUE shut-ins of a well (no hour on stream; data gaps and partial days excluded)."""
    sh = read_result("shutins.csv", dates=("start", "end"))
    for _, r in sh[(sh["well"] == well) & (sh["end"] >= start) & (sh["start"] <= end)].iterrows():
        fig.add_vrect(x0=r["start"], x1=r["end"] + pd.Timedelta(days=1), fillcolor=SHUTIN_FILL, line_width=0,
                      layer="below")


def add_band(fig: go.Figure, frame: pd.DataFrame, lo: str, hi: str, colour: str, name: str) -> None:
    fig.add_scatter(x=frame["DATEPRD"], y=frame[hi], mode="lines", line=dict(width=0), showlegend=False,
                    connectgaps=False, hoverinfo="skip")
    fig.add_scatter(x=frame["DATEPRD"], y=frame[lo], mode="lines", line=dict(width=0), fill="tonexty",
                    fillcolor=colour, name=name, connectgaps=False)


def percent_columns(frame: pd.DataFrame) -> dict:
    return {c: st.column_config.NumberColumn(format="percent") for c in frame.columns if "coverage" in c.lower()}


def gauge_note() -> None:
    """Sidebar note of the virtual-gauge pages."""
    st.sidebar.markdown("---")
    st.sidebar.caption("Pages 3–11: ESM 2026 group (IFP School). They read the precomputed results of run_v4.py "
                       "and use the full history of every well.")
