"""Page 12 – Volve field in 3D (Three.js model, Volve_3D/volve_field_3d.html).

The view itself lives in Volve_3D/volve3d_views.py; the viewer also opens on its own in a browser.
"""

import streamlit as st

import common  # noqa: F401  (puts Volve_3D/ on sys.path)
import volve3d_views

volve3d_views.render_html_view()
st.caption("The 3D engine (three.js) is loaded from the internet: this page needs a connection. Rotate with the left "
           "mouse button, pan with the right one, zoom with the wheel.")
