# ESM_IA — Volve: virtual downhole gauge + safe drilling

IFP School ESM_IA project (team: Gautier, Sidaty, Vincent, Oscar), based on Prof. E. Verkinderen's course idea.

**Final deliverable:** the Streamlit app `Claude_code_ESMIA/Nodal_Analysis/Volve_Final/` (13 pages): Volve field dashboard, a **virtual downhole gauge** (downhole pressure estimated from surface data, model v4 against v1), the field in 3D, and **safe drilling** (UCS, mud weight window: pore pressure / collapse / fracture, drilling status per metre). Final presentation: `Claude_code_ESMIA/Nodal_Analysis/Presentation/ESM_Volve_Virtual_Gauge_v4_15min.pptx`.

## Folder map
| Folder | Role | Rules |
|---|---|---|
| `Claude_code_ESMIA/` | Our code | Work here. |
| `E_Verkinderen_Course/` | Course reference (git-ignored): slides PDF, brief images (`SLIDE_important_ones/`), course notebooks, `ESM_Norway_preselected_datasets.xlsx` | **Reference only. Never edit, except `ESM_live_stream/`** (live coding work). |
| `database_drilling/` | Raw data of the first (drilling) part: Volve real-time depth logs (`Volve_realtime_depth_Tunkiel/`), `USROP_clean/`, `Realtime_Drilling_F_15.csv`, `Description.csv`; third-party downloads in `external/` (each with `SOURCE.txt`); derived files in `processed/` (`volve_geomechanics_1m.csv`, `volve_trajectories.csv`, `volve_field_model.json`, `nodal_analysis/`). | Don't modify raw files; write derived data to `processed/`. Git-ignored except the two committed CSVs of `processed/`. Notebooks 01/02 and `Volve_3D/` build scripts read it: keep the path. |
| `main_illustration/` | Images: `team_photos/` (git-ignored), `presentation_images/` (`Image_3Dvolve/` incl. `volve_map.png` used by `Volve_3D/build_field_model.py`, `Image_Streamlit/` app screenshots), `report_figures/` (base images of the data reports). | — |
| `_archive/` | Earlier versions, kept for reference: `nodal_analysis_dev/` (`data_prep/`, `reports/`, `volve_app_Theo/` = teammate's earlier app, exploration notebooks 01/02, placeholder app), `presentations/` (earlier decks), `Volve_streamlit_app_share/` (+ zip, now merged into Volve_Final pages 12–13). | Read-only. Paths inside are not maintained (venvs inside are broken by the move). |
| `notes/` | Symlink to Obsidian notes (`ESM_IA_E.Verkinderen`) | Read for context; WSL-only link. |
| `Certificat_scolarité/` | Personal | Ignore (git-ignored). |

## Code (`Claude_code_ESMIA/`)
### Final app: `Nodal_Analysis/Volve_Final/` (self-contained: every path is relative to this folder)
- `app.py` (style + `st.navigation`) → `app_pages/p01…p13`; shared paths/loaders/helpers in `common.py`. See its `README.md` (French) for the full tree and commands.
- Pages 1–2: original dashboard by ser-arthur (Apache 2.0) in `original_dashboard/`. Pages 3–11: read the latest `results/<date>_<hash>/` written by `run_v4.py` (model code in `vg_v4/`, settings in `config_v4.json`): nothing is trained at app start. Page 12: `Volve_3D/` (copy of the 3D view + HTML). Page 13: `data/drilling/volve_geomechanics_1m.csv` (copy of `database_drilling/processed/`).
- `notebooks/p01…p13_*.ipynb`: one notebook per page, same data and helpers (`notebooks/_setup.py` imports `common.py`); widgets become a "Parameters" cell. If a page changes, update its notebook.
- After changing the model: `python run_v4.py` (≈ 3 min), `python tests/test_v4.py`.
- After re-running notebook 01 or rebuilding the 3D model, copy the new `volve_geomechanics_1m.csv` to `Volve_Final/data/drilling/` and `volve_field_3d.html` to `Volve_Final/Volve_3D/`.
- `.streamlit/config.toml` (dark theme, fonts served from `static/`) only applies when the app folder is the repo root on Streamlit Community Cloud (see Deployment).

### Other folders of `Nodal_Analysis/`
- `.venv/`: venv usable for Volve_Final (streamlit, plotly, openpyxl, scikit-learn, jupyterlab). Don't move it (venvs break when moved).
- `Presentation/`: final deck only. `personnal_note_project/`: personal notes (keep).
- `reference_ser-arthur_volve-field-data-analysis/`: clone of the original dashboard repo (has its own `.git`, git-ignored). Reference only.

### First part: drilling geomechanics (root of `Claude_code_ESMIA/`)
- `01_Volve_safe_drilling_geomechanics.ipynb` — main pipeline: load/clean → UCS, MSE, efficiency, mud weight window → status (Safe/Caution/Unsafe). Section 8 writes `processed/volve_geomechanics_1m.csv`.
- `02_Volve_UCS_while_drilling_ESM-style.ipynb` — UCS-while-drilling ML, in the style of the course notebooks.
- `app.py` + `pages/1_Volve_3D_field.py` — first Streamlit app (well + bit depth → status card + well plot; 3D page).
- `Volve_3D/volve3d_views.py` — the 3D field view as a function (`render_html_view`), used by `pages/1_Volve_3D_field.py`; Volve_Final has its own copy in `Volve_Final/Volve_3D/`.
  - The view embeds `Volve_3D/volve_field_3d.html` (standalone in a browser; three.js from CDN, data inline). Built by `Volve_3D/build_field_model.py` from `Volve_3D/viewer_template.html`: real well paths + logs + geomechanics, Top Heimdal digitised from `main_illustration/presentation_images/Image_3Dvolve/volve_map.png`, GR formation picks (`PICKS` table), Top chalk / Top Hugin modelled from them, production (`Volve_Final/data/oilwell_production_data.xlsx`). Assumptions (wellhead UTM, RKB 55 m, water depth 80 m) at the top of the script. Rebuild after notebook 01: `.venv/bin/python Volve_3D/build_trajectories.py && .venv/bin/python Volve_3D/build_field_model.py`. Real-geology data wish list: `Volve_3D/DATA_NEEDED.md`.

## Environment
- Course work (`E_Verkinderen_Course/`, incl. `ESM_live_stream/`): WSL, Miniforge, conda env `ESM_env` (defined in `E_Verkinderen_Course/python_V2/input_3_environment/environment.yml`).
- `Claude_code_ESMIA/`: WSL Ubuntu, Python 3.12, venv at `Claude_code_ESMIA/.venv` (full: notebooks + both apps). `requirements-dev.txt` = full pinned environment; `requirements.txt` = first app only.
- Volve_Final: `Volve_Final/requirements.txt` (app only, used by Streamlit Cloud: keep it small). Run from `Claude_code_ESMIA/Nodal_Analysis/Volve_Final/`: `python -m streamlit run app.py` with `Claude_code_ESMIA/.venv` or `Nodal_Analysis/.venv` active.
- Units: depth in m (MD/TVD), UCS/MSE in MPa, mud weight in g/cm³, pressure in bar.

## Git and deployment
- Repo `GPVnRT/esm_ia_autonomous_drilling` (this folder). `.gitignore` excludes data (`*.csv`) except the CSVs of `Volve_Final/` and the two committed `database_drilling/processed/` files.
- First app: Streamlit Community Cloud, main file `Claude_code_ESMIA/app.py`, Python 3.12.
- Final app: deploy `Claude_code_ESMIA/Nodal_Analysis/Volve_Final/app.py` (Python 3.12). Community Cloud reads `.streamlit/config.toml` only at the repo root, so the theme needs either a dedicated repo for Volve_Final (pushed with `git subtree push --prefix=Claude_code_ESMIA/Nodal_Analysis/Volve_Final <remote> main`) or the config copied to the repo root.
