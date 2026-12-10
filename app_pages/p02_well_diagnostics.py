"""Page 2 – original dashboard by ser-arthur (github.com/ser-arthur/volve-field-data-analysis, Apache 2.0).

Code copied unchanged from the original app; only the sidebar filters moved to common.sidebar_filters()."""

import numpy as np  # noqa: F401
import plotly.graph_objects as go  # noqa: F401

from common import *  # noqa: F401,F403  (paths, loaders, helpers and constants shared by all pages)
from dashboard import figures, well_figures  # noqa: F401
from volve import events  # noqa: F401

start_date, end_date, is_monthly = sidebar_filters()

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
