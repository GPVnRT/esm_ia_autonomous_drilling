# Volve – safe and efficient drilling (Streamlit app)

A small web app built during the IFP School ESM_IA project. It uses real drilling data from the
**Volve field** (Equinor open data, North Sea) to estimate, at each depth of a well:

- **UCS** (rock strength, MPa) and **MSE** / drilling efficiency
- the **mud weight window** (pore pressure, collapse, fracture gradient, g/cm³)
- a drilling **status**: Safe / Caution / Unsafe

It has two pages:

1. **Main page** – pick a well and a bit depth → status card + composite well plot of the last metres drilled.
2. **Volve 3D field** – interactive 3D model of the field (well paths, logs, geomechanics, formation tops, production).

## Folder contents

```
Volve_streamlit_app_share/
├── app.py                         main page (run this file)
├── pages/
│   └── 1_Volve_3D_field.py        second page, picked up automatically by Streamlit
├── Volve_3D/
│   ├── volve3d_views.py           code of the 3D page
│   └── volve_field_3d.html        the 3D viewer (also opens on its own in a browser)
├── database_drilling/processed/
│   └── volve_geomechanics_1m.csv  the data: 7 wells, one row per metre
├── requirements.txt               Python packages to install
└── README.md
```

Keep this structure as it is: the app finds the CSV and the 3D file through these relative paths.

## How to run it

You need **Python 3.11 or newer** (3.12 recommended). Open a terminal in this folder, then:

**Windows (PowerShell)**
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

**macOS / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens in your browser at http://localhost:8501. Stop it with `Ctrl+C` in the terminal.

## Notes

- The 3D viewer loads its 3D engine (three.js) from the internet, so that page needs a connection.
  You can also just double-click `Volve_3D/volve_field_3d.html` to open the 3D model without Streamlit.
- The geomechanical model is a teaching model: values are indicative, not for operational decisions.
- MSE uses surface torque, so it is overestimated in the deviated wells; the efficiency is the more useful indicator there.
- Data: Equinor Volve open dataset (real-time depth logs). The CSV was produced by our processing notebook
  (cleaning, UCS, MSE, mud weight window, status), which is not included here.
