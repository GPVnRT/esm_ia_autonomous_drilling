"""First cell of every page notebook:  from _setup import *

Puts the app folder (Volve_Final/) on the path and re-uses the app's own code (common.py, the original
dashboard's packages, the precomputed results/ folder), so a notebook shows exactly what its page shows.
The Streamlit display helpers of common.py (why, what, shows, ...) are replaced by notebook versions.
"""

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent          # Volve_Final/
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import streamlit.logger  # noqa: E402

streamlit.logger.set_log_level("error")                   # silence "no runtime" warnings (bare mode)

import numpy as np  # noqa: E402,F401
import plotly.io as pio  # noqa: E402
from IPython.display import HTML, IFrame, Markdown, display  # noqa: E402,F401

# JupyterLab and VS Code draw the figure from its JSON; plotly.js itself is loaded from the CDN
pio.renderers.default = "plotly_mimetype+notebook_connected"

from common import *  # noqa: E402,F401,F403  (paths, loaders, constants, dark, daily, add_shutins, add_band, ...)
from dashboard import figures, well_figures  # noqa: E402,F401
from volve import events  # noqa: E402,F401


def md(paragraph: str) -> None:
    display(Markdown(paragraph))


def caption(paragraph: str) -> None:
    md(f"*{paragraph}*")


def why(paragraph: str) -> None:
    md(f"**Why this chart.** {paragraph}")


def what(paragraph: str) -> None:
    md(f"**What we see.** {paragraph}")


def shows(*paragraphs) -> None:
    paragraphs = [p for p in paragraphs if p]
    if paragraphs:
        md(f"{text.SHOWS} {paragraphs[0]}")
        for paragraph in paragraphs[1:]:
            md(paragraph)
