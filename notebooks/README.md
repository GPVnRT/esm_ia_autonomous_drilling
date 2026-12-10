# Notebooks – one per page of the app

Each notebook reproduces one page of `app.py` with the app's own code (`common.py`, `original_dashboard/`,
the latest `results/` folder). Nothing is trained: the virtual-gauge pages read the results of `run_v4.py`.
The app's widgets (well, date range, bit depth, ...) become a **Parameters** cell at the top of each notebook.

| notebook | page |
|---|---|
| `p01_field_overview.ipynb` | 1. Field Overview (original dashboard) |
| `p02_well_diagnostics.ipynb` | 2. Well Diagnostics (original dashboard) |
| `p03_question.ipynb` | 3. Question and approach |
| `p04_data_quality.ipynb` | 4. Data and signal quality |
| `p05_model.ipynb` | 5. The model (v4) |
| `p06_model_choice.ipynb` | 6. How the model is chosen |
| `p07_results.ipynb` | 7. Results: v1 against v4 |
| `p08_robustness.ipynb` | 8. Robustness and ablation |
| `p09_reconstruction.ipynb` | 9. Reconstruction F-12 and F-5 |
| `p10_history.ipynb` | 10. From v1 to v4 |
| `p11_conclusion.ipynb` | 11. Conclusion |
| `p12_field_3d.ipynb` | 12. Volve field in 3D (opens `Volve_3D/volve_field_3d.html`) |
| `p13_safe_drilling.ipynb` | 13. Safe drilling (geomechanics) |

Run them from this folder (`jupyter lab` here, or open them in VS Code): the first cell, `from _setup import *`,
finds the app folder by itself. Same environment as the app, plus `jupyterlab` (or `ipykernel` for VS Code).
Plotly charts are interactive in JupyterLab and VS Code; GitHub's notebook preview does not draw them.

If you change a page, change its notebook too: they share the data and helpers, not the page code.
