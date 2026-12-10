"""Volve 3D field view, as a function any Streamlit app can call.

    render_html_view()  Three.js field model: the standalone volve_field_3d.html (built by
                        build_field_model.py) embedded in an iframe, with a download button.

Used by
    Claude_code_ESMIA/pages/1_Volve_3D_field.py  (page of app.py)
    Claude_code_ESMIA/Nodal_Analysis/volve_app_Theo/app_virtual_gauge.py  (page 7)

Each caller does its own st.set_page_config. Widgets go in `controls` (the sidebar by default) and
carry a "v3d_" key so they never clash with the host app's widgets.
"""
from pathlib import Path

import streamlit as st

HTML = Path(__file__).resolve().parent / 'volve_field_3d.html'


def render_html_view(controls=None):
    """Three.js field model embedded in an iframe. `controls`: container for the widgets."""
    controls = controls if controls is not None else st.sidebar
    st.title('Volve field – 3D model')
    if not HTML.exists():
        st.error('`Volve_3D/volve_field_3d.html` not found: run `Volve_3D/build_field_model.py`.')
        return
    html = HTML.read_text(encoding='utf-8')
    with controls:
        st.header('3D field model')
        height = st.slider('Viewer height (px)', 600, 1400, 880, step=20, key='v3d_html_height')
        st.download_button('Download the standalone HTML', html, file_name='volve_field_3d.html',
                           mime='text/html', key='v3d_html_download',
                           help='Opens in any browser (needs internet for the 3D engine).')
        st.caption('Real: well paths, logs, geomechanics, production. Digitised: Top Heimdal (Statoil map). '
                   'Interpreted: formation tops from GR. Modelled: Top chalk, Top Hugin. '
                   'Approximate: wellhead position, RKB. Details in the viewer ("About this model").')
    st.iframe(HTML, height=height)   # our own generated file (trusted)
