"""Volve Field Analytics + virtual downhole gauge + 3D field + safe drilling – final app (ESM 2026, IFP School).

Run:  python -m streamlit run app.py
(once beforehand, or after any change of the model or of config_v4.json:  python run_v4.py)

Pages (files in app_pages/):
  Field dashboard        1-2   original dashboard by ser-arthur (github.com/ser-arthur/volve-field-data-analysis,
                               Apache 2.0), content unchanged; its packages volve/ and dashboard/ are in original_dashboard/.
  Virtual downhole gauge 3-11  our machine-learning model: the final model (v4) against the first one (v1).
                               They only READ the latest results/<date>_<hash>/ folder written by run_v4.py:
                               nothing is trained when the app starts.
  Field in 3D & drilling 12-13 Three.js 3D model of the field (Volve_3D/) and the safe-drilling geomechanics
                               page (data/drilling/volve_geomechanics_1m.csv).

Data: Volve production and drilling data, Equinor and the Volve licence partners, Equinor Open Data Licence.
"""

import streamlit as st

from common import text

st.set_page_config(layout="wide", page_title=text.APP_TITLE, page_icon=text.PAGE_ICON)

# ==========================================
# CONFIGURATION & STYLING  (original app)
# ==========================================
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

# ==========================================
# NAVIGATION
# ==========================================
P = "app_pages/"
pages = {
    "Field dashboard": [
        st.Page(P + "p01_field_overview.py", title=text.FIELD_PAGE, icon=":material/dashboard:", default=True),
        st.Page(P + "p02_well_diagnostics.py", title=text.WELL_PAGE, icon=":material/oil_barrel:"),
    ],
    "Virtual downhole gauge (ML)": [
        st.Page(P + "p03_question.py", title="3. Question and approach", icon=":material/help:"),
        st.Page(P + "p04_data_quality.py", title="4. Data and signal quality", icon=":material/filter_alt:"),
        st.Page(P + "p05_model.py", title="5. The model (v4)", icon=":material/functions:"),
        st.Page(P + "p06_model_choice.py", title="6. How the model is chosen", icon=":material/tune:"),
        st.Page(P + "p07_results.py", title="7. Results: v1 against v4", icon=":material/leaderboard:"),
        st.Page(P + "p08_robustness.py", title="8. Robustness and ablation", icon=":material/shield:"),
        st.Page(P + "p09_reconstruction.py", title="9. Reconstruction F-12 and F-5", icon=":material/build:"),
        st.Page(P + "p10_history.py", title="10. From v1 to v4", icon=":material/history:"),
        st.Page(P + "p11_conclusion.py", title="11. Conclusion", icon=":material/flag:"),
    ],
    "Field in 3D and drilling": [
        st.Page(P + "p12_field_3d.py", title="12. Volve field in 3D", icon=":material/view_in_ar:"),
        st.Page(P + "p13_safe_drilling.py", title="13. Safe drilling (geomechanics)", icon=":material/construction:"),
    ],
}

st.sidebar.title(text.APP_TITLE)
st.navigation(pages).run()
