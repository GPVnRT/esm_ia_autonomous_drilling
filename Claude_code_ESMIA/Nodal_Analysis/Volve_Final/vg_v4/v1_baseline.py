"""v1 – the first virtual gauge, kept as the baseline of the final app and report.

Gradient boosting on same-day surface measurements of FULL producing days only (>= 23 h on stream),
'well' as a categorical feature, plus two quantile models (10 % and 90 %) for the band, and the three
engineer's baselines (training mean, last value held, linear trend). Same code and settings as the
original v1 (vg_model.benchmark), without Streamlit: the predictions are identical.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from .data import TARGET

NUMERIC_FEATURES = ["AVG_WHP_P", "AVG_WHT_P", "AVG_CHOKE_SIZE_P", "DP_CHOKE_SIZE", "BORE_OIL_VOL", "BORE_WAT_VOL",
                    "BORE_GAS_VOL", "liquid", "water_cut", "GOR"]
QUANTILES = (0.1, 0.9)
LAST_VALUE_DAYS = 30
TREND_DAYS = 180
# fixed a priori in v1, never tuned (see the overfitting section of the report)
GB_PARAMS = dict(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=20, l2_regularization=1.0,
                 early_stopping=False, categorical_features="from_dtype", random_state=42)
COLUMNS = ["pred_gb", "q_low", "q_high", "pred_mean", "pred_last", "pred_trend"]


def production_days(raw: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    keep = ((raw["FLOW_KIND"] == "production") & (raw["WELL_TYPE"] == "OP")
            & (raw["ON_STREAM_HRS"] >= cfg["data"]["full_day_hours"]) & (raw["BORE_OIL_VOL"] > 0))
    df = raw.loc[keep].copy()
    df.loc[df[TARGET] <= cfg["data"]["min_valid_bhp"], TARGET] = np.nan
    df["liquid"] = df["BORE_OIL_VOL"] + df["BORE_WAT_VOL"]
    df["water_cut"] = (df["BORE_WAT_VOL"] / df["liquid"]).clip(0, 1)
    df["GOR"] = df["BORE_GAS_VOL"] / df["BORE_OIL_VOL"]
    df["valid"] = df[TARGET].notna()
    return df.sort_values(["well", "DATEPRD"]).reset_index(drop=True)


def split(days: pd.DataFrame, share: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per well, valid days in date order: the first `share` train, the rest test (a gauge failure)."""
    valid = days[days["valid"]].copy()
    rank = valid.groupby("well").cumcount()
    size = valid.groupby("well")["DATEPRD"].transform("size")
    is_train = rank < np.round(share * size)
    return valid[is_train].reset_index(drop=True), valid[~is_train].reset_index(drop=True)


def features(df: pd.DataFrame, wells: list[str]) -> pd.DataFrame:
    X = df[NUMERIC_FEATURES].copy()
    X["well"] = pd.Categorical(df["well"], categories=wells)
    return X


def make_gb(quantile: float | None = None) -> HistGradientBoostingRegressor:
    if quantile is None:
        return HistGradientBoostingRegressor(**GB_PARAMS)
    return HistGradientBoostingRegressor(loss="quantile", quantile=quantile, **GB_PARAMS)


def baselines(train: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=test.index, columns=["pred_mean", "pred_last", "pred_trend"], dtype=float)
    for well, tr in train.groupby("well"):
        rows = test.index[test["well"] == well]
        out.loc[rows, "pred_mean"] = tr[TARGET].mean()
        out.loc[rows, "pred_last"] = tr[TARGET].tail(LAST_VALUE_DAYS).mean()
        recent = tr.tail(TREND_DAYS)
        t0 = recent["DATEPRD"].min()
        slope, intercept = np.polyfit((recent["DATEPRD"] - t0).dt.days, recent[TARGET], 1)
        out.loc[rows, "pred_trend"] = intercept + slope * (test.loc[rows, "DATEPRD"] - t0).dt.days
    return out


def v1_predictions(raw: pd.DataFrame, cfg: dict, share: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Test rows (well, DATEPRD) with v1 GB, its 10-90 % band and the three baselines; plus the
    in-sample (training) predictions, for the overfitting check."""
    days = production_days(raw, cfg)
    wells = sorted(days["well"].unique())
    train, test = split(days, share)
    X, y = features(train, wells), train[TARGET]
    gb = make_gb().fit(X, y)
    Xt = features(test, wells)
    out = test[["well", "DATEPRD", TARGET]].copy()
    out["pred_gb"] = gb.predict(Xt)
    out["q_low"] = make_gb(QUANTILES[0]).fit(X, y).predict(Xt)
    out["q_high"] = make_gb(QUANTILES[1]).fit(X, y).predict(Xt)
    out = pd.concat([out, baselines(train, test)], axis=1)
    ins = train[["well", "DATEPRD", TARGET]].assign(pred_gb=gb.predict(X))
    return out, ins
