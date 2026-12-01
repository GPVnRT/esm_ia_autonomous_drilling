# ESM_IA — Geomechanics from real-time drilling data

IFP School ESM_IA project (team: Gautier, Sidaty, Vincent, Oscar), based on Prof. E. Verkinderen's course idea.

**Goal:** from real-time drilling data, estimate geomechanical parameters at each depth (UCS, mud weight window: pore pressure / collapse / fracture, and whether drilling is safe and efficient right now), with the aim of feeding autonomous rigs.

## Folder map
| Folder | Role | Rules |
|---|---|---|
| `E_Verkinderen_Course/` | Course reference (git-ignored): slides PDF, brief images (`SLIDE_important_ones/`), course notebooks, `ESM_Norway_preselected_datasets.xlsx` | **Reference only. Never edit.** |
| `database_drilling/` | Data: Volve field (Equinor), real-time depth logs (`Volve_realtime_depth_Tunkiel/`), `USROP_clean/`, `Realtime_Drilling_F_15.csv`, `Description.csv`. Derived output in `processed/volve_geomechanics_1m.csv`. Databricks access also available. | Don't modify raw files; write derived data to `processed/`. Git-ignored, except `processed/volve_geomechanics_1m.csv` (committed so the deployed app has its data). |
| `Claude_code_ESMIA/` | Our code | Work here. |
| `IMAGE_Protagonists/` | Team photos | Ignore. |
| `notes/` | Symlink to Obsidian notes (`ESM_IA_E.Verkinderen`) | Read for context; WSL-only link. |

## Code (`Claude_code_ESMIA/`)
- `01_Volve_safe_drilling_geomechanics.ipynb` — main pipeline: load/clean → UCS, MSE, efficiency, mud weight window → status (Safe/Caution/Unsafe). Section 8 writes `processed/volve_geomechanics_1m.csv`.
- `02_Volve_UCS_while_drilling_ESM-style.ipynb` — UCS-while-drilling ML, in the style of the course notebooks.
- `app.py` — Streamlit app reading the processed CSV (pick well + bit depth → status card + well plot).

## Environment
- WSL Ubuntu, Python 3.12, venv at `Claude_code_ESMIA/.venv`.
- `requirements-dev.txt`: full pinned environment for the notebooks (pandas, numpy, scikit-learn, tensorflow/keras, matplotlib, seaborn, jupyter, streamlit).
- `requirements.txt`: app-only deps (streamlit, pandas, numpy, matplotlib). Streamlit Community Cloud installs this one: keep it small.
- Deployment: Streamlit Community Cloud, main file `Claude_code_ESMIA/app.py`, Python 3.12. After re-running notebook 01, commit the updated processed CSV so the online app gets it.
- Run from `Claude_code_ESMIA/`:
  - Notebooks: `.venv/bin/jupyter lab`
  - App: `.venv/bin/streamlit run app.py` (run notebook 01 first to produce the CSV)
- Units: depth in m (MD/TVD), UCS/MSE in MPa, mud weight in g/cm³.
