"""Volve virtual downhole gauge – final model v4 (ESM 2026, IFP School).

BHP(t) = P_res,well(t) - dP_flow(t) + residual(t)

Modules
- config       parameters (config_v4.json), configuration hash, results folder
- data         daily calendar, hourly rate events, chronological split
- quality      quality flags (frozen gauge, unphysical value, isolated drop, Hampel spike)
- reservoir    step A: shut-in reservoir points and level model
- flow         step B: superposition kernel with wellbore-storage time tau
- model        v4 model (A + B + residual GB), anchor, uncertainty band
- validate     simulated gauge failures and the selection rule (reward + parsimony)
- metrics      metrics shared by every method
- pipeline     one split end to end, reconstruction, leave-one-well-out, leakage check
- v1_baseline  the first virtual gauge (gradient boosting on full producing days), kept as the baseline
- report       full run: comparison, robustness, overfitting check, files for the app
Only pandas, numpy, scikit-learn and plotly are used.
"""
