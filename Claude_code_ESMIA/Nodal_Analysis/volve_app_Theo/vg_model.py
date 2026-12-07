"""Data preparation and models for the virtual downhole gauge (pages 3-6 of app_virtual_gauge.py).

The question: can the downhole pressure (BHP) of a Volve producer be estimated, day by day,
from surface measurements only? Physically, BHP = WHP + hydrostatic head of the fluid column
(set by water cut and GOR) + friction (set by the rate), so the same-day relation is strong and
there are thousands of daily samples to learn it from.

Everything here is cached: the workbook is read once (st.cache_data) and each model is trained
once (st.cache_resource). The Streamlit page file only handles layout and text.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------
DATA_FILE = Path(__file__).parent / "oilwell_production_data.xlsx"
SHEET = "Daily Production Data"
RANDOM_STATE = 42

MIN_HOURS = 23            # full producing days only
MIN_VALID_BHP = 50.0      # bar; zeros and near-zeros are a dead or missing gauge
TRAIN_SHARE = 0.70        # per well: first 70 % of valid days = train, last 30 % = test
LAST_VALUE_DAYS = 30      # "last value held" baseline: mean of the last 30 training days
TREND_DAYS = 180          # "linear trend" baseline: fitted on the last 180 training days
QUANTILES = (0.1, 0.9)    # uncertainty band of the reconstruction

TARGET = "AVG_DOWNHOLE_PRESSURE"
NUMERIC_FEATURES = [
    "AVG_WHP_P", "AVG_WHT_P", "AVG_CHOKE_SIZE_P", "DP_CHOKE_SIZE",
    "BORE_OIL_VOL", "BORE_WAT_VOL", "BORE_GAS_VOL", "liquid", "water_cut", "GOR",
]
FEATURES = NUMERIC_FEATURES + ["well"]
# Never used as features: both come from the downhole gauge itself, so they leak the target
# (AVG_DP_TUBING = BHP - WHP) and they disappear exactly when the gauge fails.
LEAKY_COLUMNS = ["AVG_DP_TUBING", "AVG_DOWNHOLE_TEMPERATURE"]
# Features checked against the training range of each well before trusting a reconstruction
RANGE_CHECK = ["water_cut", "AVG_WHP_P", "liquid"]

NUMERIC_COLUMNS = [
    "ON_STREAM_HRS", "AVG_DOWNHOLE_PRESSURE", "AVG_DOWNHOLE_TEMPERATURE", "AVG_DP_TUBING",
    "AVG_ANNULUS_PRESS", "AVG_CHOKE_SIZE_P", "AVG_WHP_P", "AVG_WHT_P", "DP_CHOKE_SIZE",
    "BORE_OIL_VOL", "BORE_GAS_VOL", "BORE_WAT_VOL", "BORE_WI_VOL",
]

METHODS = {
    "mean": "Training mean per well",
    "last": "Last value held (30-day mean)",
    "trend": "Linear trend (last 180 days)",
    "linear": "Linear regression",
    "gb": "Gradient boosting",
}
BASELINES = ["mean", "last", "trend"]
ML_METHODS = ["linear", "gb"]

# Fixed a priori, never tuned on the test set
GB_PARAMS = dict(
    max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=20,
    l2_regularization=1.0, early_stopping=False, categorical_features="from_dtype",
    random_state=RANDOM_STATE,
)


# ---------------------------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------------------------
@st.cache_data(show_spinner="Reading the production workbook…")
def load_daily(path: Path = DATA_FILE) -> pd.DataFrame:
    """Read the daily sheet. Numeric columns are coerced: a corrupted cell (e.g. a BORE_WI_VOL
    value like '1300.07+U2:X135' in some copies of the file) becomes NaN instead of turning the
    whole column into text."""
    df = pd.read_excel(path, sheet_name=SHEET, engine="openpyxl")
    for column in NUMERIC_COLUMNS:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df["DATEPRD"] = pd.to_datetime(df["DATEPRD"])
    df["well"] = df["NPD_WELL_BORE_NAME"].astype(str).str.replace("15/9-", "", regex=False).str.strip()
    for column in ["FLOW_KIND", "WELL_TYPE"]:
        df[column] = df[column].astype(str).str.strip()
    return df


@st.cache_data(show_spinner=False)
def production_days() -> pd.DataFrame:
    """Full producing days of the oil producers, with derived features.

    valid = the downhole gauge gave a usable reading that day (BHP > 50 bar)."""
    raw = load_daily()
    keep = ((raw["FLOW_KIND"] == "production") & (raw["WELL_TYPE"] == "OP")
            & (raw["ON_STREAM_HRS"] >= MIN_HOURS) & (raw["BORE_OIL_VOL"] > 0))
    df = raw.loc[keep].copy()
    df.loc[df[TARGET] <= MIN_VALID_BHP, TARGET] = np.nan
    df["liquid"] = df["BORE_OIL_VOL"] + df["BORE_WAT_VOL"]
    df["water_cut"] = (df["BORE_WAT_VOL"] / df["liquid"]).clip(0, 1)
    df["GOR"] = df["BORE_GAS_VOL"] / df["BORE_OIL_VOL"]
    df["valid"] = df[TARGET].notna()
    return df.sort_values(["well", "DATEPRD"]).reset_index(drop=True)


def wells() -> list[str]:
    """All oil producers, used as the fixed list of categories of the 'well' feature."""
    return sorted(production_days()["well"].unique())


def gauge_summary() -> pd.DataFrame:
    """Per well: producing days, days with a valid gauge reading, first and last valid day."""
    df = production_days()
    valid = df[df["valid"]]
    summary = df.groupby("well").agg(producing_days=("DATEPRD", "size"),
                                     first_day=("DATEPRD", "min"), last_day=("DATEPRD", "max"))
    summary["valid_days"] = valid.groupby("well").size().reindex(summary.index).fillna(0).astype(int)
    summary["first_valid"] = valid.groupby("well")["DATEPRD"].min()
    summary["last_valid"] = valid.groupby("well")["DATEPRD"].max()
    summary["missing_days"] = summary["producing_days"] - summary["valid_days"]
    return summary


def bhp_at_similar_whp(df: pd.DataFrame, half_width: float = 5.0) -> dict | None:
    """Median BHP of low (< 20 %) and high (> 70 %) water-cut days that share a similar WHP
    (median WHP of valid days ± half_width bar). None if either group has fewer than 20 days."""
    valid = df[df["valid"] & df["AVG_WHP_P"].notna()]
    centre = float(valid["AVG_WHP_P"].median())
    band = valid[valid["AVG_WHP_P"].between(centre - half_width, centre + half_width)]
    low, high = band[band["water_cut"] < 0.2], band[band["water_cut"] > 0.7]
    if len(low) < 20 or len(high) < 20:
        return None
    return {"whp_low": centre - half_width, "whp_high": centre + half_width,
            "bhp_low_wc": float(low[TARGET].median()), "bhp_high_wc": float(high[TARGET].median()),
            "n_low": len(low), "n_high": len(high)}


# ---------------------------------------------------------------------------------------------
# Train / test split simulating a gauge failure
# ---------------------------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def split_valid_days() -> tuple[pd.DataFrame, pd.DataFrame]:
    """For each well, its valid days in date order: the first 70 % train, the last 30 % test.
    This is what a gauge failure looks like: everything before is known, nothing after."""
    valid = production_days()[lambda d: d["valid"]].copy()
    rank = valid.groupby("well").cumcount()
    size = valid.groupby("well")["DATEPRD"].transform("size")
    is_train = rank < np.round(TRAIN_SHARE * size)
    return valid[is_train].reset_index(drop=True), valid[~is_train].reset_index(drop=True)


def feature_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Surface features only, with 'well' as a categorical column (same categories everywhere)."""
    X = df[NUMERIC_FEATURES].copy()
    X["well"] = pd.Categorical(df["well"], categories=wells())
    return X


# ---------------------------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------------------------
def make_gb(quantile: float | None = None) -> HistGradientBoostingRegressor:
    """Gradient boosting; 'well' handled natively as a categorical feature.
    With quantile, it predicts that quantile of BHP instead of its mean."""
    if quantile is None:
        return HistGradientBoostingRegressor(**GB_PARAMS)
    return HistGradientBoostingRegressor(loss="quantile", quantile=quantile, **GB_PARAMS)


def make_linear() -> Pipeline:
    """Linear regression on the same features: median imputation, scaling, one-hot well."""
    numeric = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    prep = ColumnTransformer([("num", numeric, NUMERIC_FEATURES),
                              ("well", OneHotEncoder(handle_unknown="ignore"), ["well"])])
    return Pipeline([("prep", prep), ("model", LinearRegression())])


@st.cache_resource(show_spinner="Training the benchmark models…")
def fit_benchmark_models() -> dict:
    """Models trained on the training part only: linear, gradient boosting and its 10/90 quantiles."""
    train, _ = split_valid_days()
    X, y = feature_matrix(train), train[TARGET]
    models = {"linear": make_linear().fit(X, y), "gb": make_gb().fit(X, y)}
    for q in QUANTILES:
        models[f"q{q}"] = make_gb(q).fit(X, y)
    return models


def _baseline_predictions(train: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
    """The three engineer's baselines, computed per well from its training days only."""
    out = pd.DataFrame(index=test.index, columns=BASELINES, dtype=float)
    for well, tr in train.groupby("well"):
        rows = test.index[test["well"] == well]
        out.loc[rows, "mean"] = tr[TARGET].mean()
        out.loc[rows, "last"] = tr[TARGET].tail(LAST_VALUE_DAYS).mean()
        recent = tr.tail(TREND_DAYS)
        t0 = recent["DATEPRD"].min()
        slope, intercept = np.polyfit((recent["DATEPRD"] - t0).dt.days, recent[TARGET], 1)
        out.loc[rows, "trend"] = intercept + slope * (test.loc[rows, "DATEPRD"] - t0).dt.days
    return out


@st.cache_data(show_spinner="Scoring the five methods…")
def benchmark() -> pd.DataFrame:
    """Test days with the prediction of every method (columns 'pred_<method>') and the 10-90 band."""
    train, test = split_valid_days()
    models = fit_benchmark_models()
    X = feature_matrix(test)
    result = test.copy()
    baselines = _baseline_predictions(train, test)
    for method in BASELINES:
        result[f"pred_{method}"] = baselines[method]
    for method in ML_METHODS:
        result[f"pred_{method}"] = models[method].predict(X)
    result["q_low"] = models[f"q{QUANTILES[0]}"].predict(X)
    result["q_high"] = models[f"q{QUANTILES[1]}"].predict(X)
    return result


def scores(result: pd.DataFrame, group: str | None = None) -> pd.DataFrame:
    """MAE (bar) and R² of every method, overall (group=None) or per value of 'group'."""
    def one(frame: pd.DataFrame) -> pd.DataFrame:
        return pd.DataFrame({
            "MAE (bar)": {m: mean_absolute_error(frame[TARGET], frame[f"pred_{m}"]) for m in METHODS},
            "R²": {m: r2_score(frame[TARGET], frame[f"pred_{m}"]) for m in METHODS},
        })
    if group is None:
        return one(result)
    return pd.concat({g: one(frame) for g, frame in result.groupby(group)}, names=[group, "method"])


def improvement(overall: pd.DataFrame) -> dict:
    """Best ML method against best baseline, by MAE."""
    mae = overall["MAE (bar)"]
    best_ml, best_base = mae[ML_METHODS].idxmin(), mae[BASELINES].idxmin()
    return {"best_ml": best_ml, "best_base": best_base, "mae_ml": float(mae[best_ml]),
            "mae_base": float(mae[best_base]), "pct": float(100 * (1 - mae[best_ml] / mae[best_base]))}


def band_coverage(result: pd.DataFrame) -> float:
    """Share of test days whose measured BHP falls inside the 10-90 % quantile band (ideal: 0.8)."""
    inside = (result[TARGET] >= result["q_low"]) & (result[TARGET] <= result["q_high"])
    return float(inside.mean())


def error_quantile(result: pd.DataFrame, level: float = 0.8) -> float:
    """Absolute test error of the gradient boosting not exceeded on `level` of test days (bar).
    Used as an empirical band: prediction ± this value covered `level` of the simulated failures."""
    return float(np.quantile(np.abs(result["pred_gb"] - result[TARGET]), level))


@st.cache_data(show_spinner="Computing permutation importance…")
def permutation_importances(n_repeats: int = 10) -> pd.Series:
    """Increase of the test MAE (bar) when one feature is shuffled, for the gradient boosting."""
    _, test = split_valid_days()
    result = permutation_importance(fit_benchmark_models()["gb"], feature_matrix(test), test[TARGET],
                                    scoring="neg_mean_absolute_error", n_repeats=n_repeats,
                                    random_state=RANDOM_STATE)
    return pd.Series(result.importances_mean, index=FEATURES).sort_values()


# ---------------------------------------------------------------------------------------------
# Reconstruction of missing pressures
# ---------------------------------------------------------------------------------------------
@st.cache_resource(show_spinner="Training the final models on all valid days…")
def fit_full_models() -> dict:
    """Gradient boosting (mean and 10/90 quantiles) trained on ALL valid days, plus the linear
    regression as a cross-check (it extrapolated better than the trees on F-12 in the benchmark)."""
    valid = production_days()[lambda d: d["valid"]]
    X, y = feature_matrix(valid), valid[TARGET]
    models = {"gb": make_gb().fit(X, y), "linear": make_linear().fit(X, y)}
    for q in QUANTILES:
        models[f"q{q}"] = make_gb(q).fit(X, y)
    return models


@st.cache_data(show_spinner="Reconstructing the missing pressures…")
def reconstruct() -> pd.DataFrame:
    """Every producing day with the reconstructed BHP, its 10-90 band and an extrapolation flag.

    A day is flagged 'out of range' when one of RANGE_CHECK falls outside what that well showed
    on its valid days, or when the well never had a valid gauge day (F-5): there the model
    extrapolates and the reconstruction is much less trustworthy."""
    df = production_days().copy()
    models = fit_full_models()
    X = feature_matrix(df)
    df["bhp_pred"] = models["gb"].predict(X)
    df["bhp_linear"] = models["linear"].predict(X)
    low, high = models[f"q{QUANTILES[0]}"].predict(X), models[f"q{QUANTILES[1]}"].predict(X)
    # Separately trained quantile models can cross: keep low <= prediction <= high
    df["bhp_low"] = np.minimum(low, df["bhp_pred"])
    df["bhp_high"] = np.maximum(high, df["bhp_pred"])

    valid = df[df["valid"]]
    ranges = valid.groupby("well")[RANGE_CHECK].agg(["min", "max"])
    reasons = pd.Series("", index=df.index)
    for feature in RANGE_CHECK:
        lo = df["well"].map(ranges[(feature, "min")])
        hi = df["well"].map(ranges[(feature, "max")])
        outside = (df[feature] < lo) | (df[feature] > hi)
        reasons[outside] += feature + " "
    never_seen = ~df["well"].isin(ranges.index)
    reasons[never_seen] = "well never had a valid gauge day"
    df["out_of_range"] = reasons.str.len() > 0
    df["range_reason"] = reasons.str.strip()
    return df


def junction_check(rec: pd.DataFrame, well: str, days: int = 30) -> dict | None:
    """Continuity check at a gauge failure: mean measured BHP over the last `days` valid days
    against mean reconstructed BHP over the first `days` missing days that follow."""
    w = rec[rec["well"] == well]
    if not w["valid"].any() or w["valid"].all():
        return None
    last_valid = w.loc[w["valid"], "DATEPRD"].max()
    after = w[(~w["valid"]) & (w["DATEPRD"] > last_valid)]
    if after.empty:
        return None
    return {"last_valid": last_valid,
            "measured": float(w.loc[w["valid"], TARGET].tail(days).mean()),
            "reconstructed": float(after["bhp_pred"].head(days).mean())}


def flag_runs(dates: pd.Series, flags: pd.Series, max_gap_days: int = 7) -> list[tuple]:
    """Merge flagged days into (start, end) periods; gaps up to max_gap_days are bridged,
    so the chart shades a few readable bands instead of hundreds of single days."""
    runs = []
    for day in dates[flags.to_numpy()].sort_values():
        if runs and (day - runs[-1][1]).days <= max_gap_days:
            runs[-1][1] = day
        else:
            runs.append([day, day])
    return [(start, end) for start, end in runs]
