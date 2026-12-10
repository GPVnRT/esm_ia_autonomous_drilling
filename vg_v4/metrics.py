"""Metrics shared by all methods (v1, v2, v3, final, v4) so that the comparison is computed the same way."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import TARGET


def tv_ratio(frame: pd.DataFrame, col: str) -> float:
    """Total variation of the prediction / of the measurement, over consecutive days of the same cycle."""
    f = frame.dropna(subset=[col, TARGET]).sort_values(["well", "DATEPRD"])
    same = ((f["well"] == f["well"].shift()) & (f["cycle_id"] == f["cycle_id"].shift())
            & ((f["DATEPRD"] - f["DATEPRD"].shift()).dt.days == 1))
    dp = f[col].diff().abs()[same].sum()
    dm = f[TARGET].diff().abs()[same].sum()
    return float(dp / dm) if dm > 0 else np.nan


def amplitude_ratio(frame: pd.DataFrame, col: str, min_days: int = 5) -> float:
    """Median over cycles (>= min_days rows) of (max - min) predicted / (max - min) measured."""
    f = frame.dropna(subset=[col, TARGET])
    out = []
    for _, g in f.groupby(["well", "cycle_id"]):
        if len(g) >= min_days:
            meas = g[TARGET].max() - g[TARGET].min()
            if meas > 1:
                out.append((g[col].max() - g[col].min()) / meas)
    return float(np.median(out)) if out else np.nan


def basic(frame: pd.DataFrame, col: str) -> dict:
    e = (frame[col] - frame[TARGET]).dropna()
    return {"days": len(e), "MAE (bar)": float(e.abs().mean()), "RMSE (bar)": float(np.sqrt((e ** 2).mean())),
            "bias (bar)": float(e.mean())}


def coverage(frame: pd.DataFrame, lo: str, hi: str) -> float:
    f = frame.dropna(subset=[lo, hi])
    return float(((f[TARGET] >= f[lo]) & (f[TARGET] <= f[hi])).mean()) if len(f) else np.nan


def type_mae(frame: pd.DataFrame, col: str) -> dict:
    """MAE per day type over all scored test days: production, partial (not restart), restart, shut-in."""
    groups = {"production": frame["day_type"].eq("production") & ~frame["is_restart"],
              "partial": frame["day_type"].eq("partial") & ~frame["is_restart"],
              "restart": frame["is_restart"].astype(bool),
              "shut-in": frame["day_type"].eq("shut-in")}
    out = {}
    for name, m in groups.items():
        e = (frame.loc[m, col] - frame.loc[m, TARGET]).dropna()
        out[f"MAE {name} days"] = float(e.abs().mean()) if len(e) else np.nan
    return out


def comparison_table(main: pd.DataFrame, all_days: pd.DataFrame, methods: dict, bands: dict) -> pd.DataFrame:
    """main: production test rows (the 1,606 or the clean 1,603); all_days: every scored test day."""
    rows = {}
    for name, col in methods.items():
        if col not in main.columns:
            continue
        r = basic(main, col)
        r["Total-variation ratio"] = tv_ratio(main, col)
        r["Drawdown amplitude ratio"] = amplitude_ratio(main, col)
        r.update(type_mae(all_days, col))
        lo_hi = bands.get(name)
        r["Band coverage (target 80 %)"] = coverage(main, *lo_hi) if lo_hi else np.nan
        rows[name] = r
    return pd.DataFrame(rows).T
