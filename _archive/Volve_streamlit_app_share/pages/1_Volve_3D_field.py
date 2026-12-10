"""Volve 3D field (Three.js model). Page of app.py.

The view itself lives in Volve_3D/volve3d_views.py (shared with app_virtual_gauge.py, page 7);
the viewer is the standalone Volve_3D/volve_field_3d.html built by Volve_3D/build_field_model.py.
"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'Volve_3D'))
import volve3d_views  # noqa: E402

st.set_page_config(page_title='Volve – 3D field', layout='wide')
volve3d_views.render_html_view()
