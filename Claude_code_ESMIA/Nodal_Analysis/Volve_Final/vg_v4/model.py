"""v4 model:  BHP(t) = P_res,well(t) - dP_flow(t) + residual(t)

A  P_res,well(t) = p0_w + a_w cum_well(t) + b net_voidage(t)          (reservoir.fit_level, shut-in points)
B  dP_flow(t)    = m_w S_w(t; tau_w, t_pss) + c_w q(t) + h . density(t) (fit_flow, linear at fixed tau)
   variants chosen on the simulated failures: rate term liquid or oil + water (c_o q_o + c_w q_w), and an
   optional flowing-wellhead-pressure term (the wellbore side of the same BHP)
C  residual      = small monotone HistGB on the A + B residual (kept only if the simulated failures say so)

Shut-in points (A) in three modes, chosen on the simulated failures:
- "last day": BHP of the last measured shut-in day;
- "Horner":  Horner extrapolation when the shut-in is long enough (stage-A rules);
- "model":   model-consistent correction p_last + dP_flow(t_last) computed with the fitted B (the build-up
             still missing at the end of the shut-in according to the model itself), A <-> B iterated.
Failure mode: p0_w is re-anchored on the median residual of the last `anchor_days` valid days before the
failure (every day type, or production days only: chosen on the simulated failures). Never-equipped mode: no anchor, p0 = mean of the other wells, field
slopes, field tau.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.preprocessing import SplineTransformer

from .data import TARGET
from .flow import RATE_SCALE
from .reservoir import LevelModel, fit_level

RESID_FEATURES = ["whp_flow", "AVG_WHT_P", "AVG_CHOKE_SIZE_P", "water_cut", "lgor", "q_eff_k", "shut_frac",
                  "days_since_restart", "shutin_elapsed", "S"]


@dataclass
class Settings:
    point_mode: str = "model"
    t_pss: float = 0.0
    tau: dict = field(default_factory=dict)
    tau_default: float = 0.5
    alpha_A: float = 0.1
    alpha_B: float = 0.1
    rate_term: str = "liquid"
    wellhead: bool = False
    flow_form: str = "linear"
    residual: bool = False
    gb: dict = field(default_factory=dict)     # residual-GB hyperparameters overriding the config defaults
    anchor_days: int = 14
    anchor_on: str = "all"                     # "all" valid days or "production" days only

    def tau_of(self, well: str) -> float:
        return float(self.tau.get(well, self.tau_default))

    def copy(self, **changes) -> "Settings":
        d = asdict(self)
        d["tau"] = dict(d["tau"])
        d["gb"] = dict(d["gb"])
        d.update(changes)
        return Settings(**d)


@dataclass
class Context:
    cal: pd.DataFrame
    S: dict
    cfg: dict
    wells: list


def field_tau(taus, grid) -> float:
    """Tau of a never-equipped well: the grid value closest to the median tau of the equipped wells."""
    med = float(np.median(list(taus)))
    return float(min(grid, key=lambda g: (abs(np.log(g) - np.log(med)), g)))


def add_model_columns(cal: pd.DataFrame) -> pd.DataFrame:
    cal = cal.copy()
    cal["lgor"] = np.log1p(cal["GOR"].clip(lower=0))
    cal["whp_flow"] = cal["AVG_WHP_P"].fillna(0) * (1 - cal["shut_frac"])
    cal["q_eff_k"] = cal["q_eff_liq"].fillna(0) / RATE_SCALE
    return cal


def s_vector(ctx: Context, idx: np.ndarray, settings: Settings) -> np.ndarray:
    idx = np.asarray(idx, int)
    wells = ctx.cal["well"].to_numpy()[idx]
    out = np.empty(len(idx))
    for w in np.unique(wells):
        m = wells == w
        out[m] = ctx.S[(settings.tau_of(w), float(settings.t_pss))][idx[m]]
    return out


def _density(frame: pd.DataFrame, means: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    D = frame[["water_cut", "lgor"]].to_numpy(float)
    if means is None:
        means = np.nanmean(D, axis=0)
    D = np.where(np.isnan(D), means, D)
    return D - means, means


# physical signs of the coefficients in dP_flow (BHP = P_res - dP_flow): more superposition or more rate =
# more drawdown; a higher flowing wellhead pressure = a higher BHP, i.e. a non-positive coefficient
SIGNS = {"S": "positive", "q_liq": "non-negative", "q_oil": "non-negative", "q_wat": "non-negative",
         "whp": "non-positive"}


def _violates(sign: str, v: float) -> bool:
    return ((sign == "positive" and v <= 0) or (sign == "non-negative" and v < 0)
            or (sign == "non-positive" and v > 0))


def flow_columns(frame: pd.DataFrame, S: np.ndarray, settings: "Settings") -> dict:
    """Columns of the flow term: S (superposition), the rate term (liquid, or oil + water separately: water is
    more mobile than oil, so the liquid productivity rises with the water cut), and optionally the flowing
    wellhead pressure (the wellbore side of the same BHP; 0 on shut-in days)."""
    q = frame["q_liq"].to_numpy(float) / RATE_SCALE
    cols = {"S": S}
    if settings.rate_term == "oil + water":
        wc = frame["water_cut"].fillna(0).to_numpy(float)
        cols["q_oil"], cols["q_wat"] = q * (1 - wc), q * wc
    else:
        cols["q_liq"] = q
    if settings.wellhead:
        cols["whp"] = frame["whp_flow"].to_numpy(float) / 100.0
    return cols


SPLINE_INPUTS = ["whp_flow", "water_cut", "lgor"]


def _spline_inputs(frame: pd.DataFrame, means: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    Z = frame[SPLINE_INPUTS].to_numpy(float) / np.array([100.0, 1.0, 1.0])
    if means is None:
        means = np.nanmean(Z, axis=0)
    return np.where(np.isnan(Z), means, Z), means


@dataclass
class FlowModel:
    coef: dict          # feature -> {well: value}
    field: dict         # feature -> field value
    h: np.ndarray       # density coefficients (linear form) or spline coefficients (splines form)
    means: np.ndarray
    corrections: list
    settings: "Settings"
    spline: object = None

    @property
    def m(self) -> dict:
        return self.coef["S"]

    def _smooth(self, frame: pd.DataFrame) -> np.ndarray:
        if self.spline is not None:
            Z, _ = _spline_inputs(frame, self.means)
            return self.spline.transform(Z) @ self.h
        D, _ = _density(frame, self.means)
        return D @ self.h

    def dp(self, frame: pd.DataFrame, S: np.ndarray) -> np.ndarray:
        out = self._smooth(frame)
        for name, x in flow_columns(frame, S, self.settings).items():
            k = frame["well"].map(self.coef[name]).fillna(self.field[name]).to_numpy(float)
            out = out + k * x
        return out


def fit_flow(frame: pd.DataFrame, S: np.ndarray, z: np.ndarray, settings: "Settings", cfg: dict) -> FlowModel:
    """Generalised Ridge on z = P_res - BHP (the drawdown): for every flow column a field coefficient and
    per-well deviations penalised by alpha_B x the energy of that well's own column (the same relative
    shrinkage for every well: a low-rate, low-productivity well such as F-15 D keeps its own coefficient),
    plus the density terms. Sign constraints checked after the fit (m > 0, rate coefficients >= 0); a
    violating well coefficient is replaced by the field value."""
    af = cfg["flow"]["alpha_field"]
    wells = sorted(frame["well"].unique())
    cols = flow_columns(frame, S, settings)
    spline = None
    if settings.flow_form == "splines":
        Z, means = _spline_inputs(frame)
        spline = SplineTransformer(n_knots=5, degree=3, extrapolation="linear").fit(Z)
        D = spline.transform(Z)
        d_pen = list(cfg["flow"]["spline_alpha"] * np.maximum((D ** 2).sum(axis=0), 1e-9))
    else:
        D, means = _density(frame)
        d_pen = [af, af]
    oh = np.column_stack([(frame["well"] == w).to_numpy(float) for w in wells])
    nw = len(wells)
    blocks, pen = [], []
    for x in cols.values():
        dev = oh * x[:, None]
        e = np.maximum((dev ** 2).sum(axis=0), 1e-9)       # own energy of each well's column
        blocks += [x[:, None], dev]
        pen += [af] + list(settings.alpha_B * e)
    X = np.column_stack(blocks + [D])
    pen = np.asarray(pen + d_pen)
    beta = np.linalg.solve(X.T @ X + np.diag(pen), X.T @ z)
    coef, field_, corrections = {}, {}, []
    pos = 0
    for name in cols:
        fval = float(beta[pos])
        sign = SIGNS[name]
        if _violates(sign, fval):
            corrections.append(f"field {name} {fval:.3f} -> 0")
            fval = 0.0
        field_[name] = fval
        coef[name] = {}
        for k, w in enumerate(wells):
            v = float(beta[pos]) + float(beta[pos + 1 + k])
            if _violates(sign, v):
                corrections.append(f"{name} {w} {v:.3f} -> field {fval:.3f}")
                v = fval
            coef[name][w] = v
        pos += 1 + nw
    return FlowModel(coef=coef, field=field_, h=beta[pos:], means=means, corrections=corrections, settings=settings,
                     spline=spline)


def points_for_mode(points_raw: pd.DataFrame, mode: str) -> pd.DataFrame:
    p = points_raw[points_raw["method"] != "rejected"].copy()
    if mode == "Horner":
        p["p_res"] = np.where(p["method"] == "Horner", p["p Horner"], p["p last day"])
    else:
        p["p_res"] = p["p last day"]
    return p


def _resid_X(frame: pd.DataFrame, S: np.ndarray) -> pd.DataFrame:
    X = frame[RESID_FEATURES[:-1]].copy()
    X["days_since_restart"] = X["days_since_restart"].fillna(-1)
    X["shutin_elapsed"] = X["shutin_elapsed"].fillna(0)
    X["S"] = S
    return X


GB_KEYS = ["max_depth", "min_samples_leaf", "learning_rate", "max_iter", "l2_regularization"]


def gb_params(cfg: dict, overrides: dict | None = None) -> dict:
    r = cfg["residual"]
    p = {k: r[k] for k in GB_KEYS if k in r}
    p.update(overrides or {})
    return p


def make_residual_gb(cfg: dict, overrides: dict | None = None) -> HistGradientBoostingRegressor:
    mono = [1 if c == "whp_flow" else 0 for c in RESID_FEATURES]
    return HistGradientBoostingRegressor(**gb_params(cfg, overrides), monotonic_cst=mono, early_stopping=False,
                                         random_state=cfg["seed"])


@dataclass
class Fitted:
    level: LevelModel
    flow: FlowModel
    gb: object
    settings: Settings
    points: pd.DataFrame


def fit_v4(ctx: Context, train_idx: np.ndarray, points_raw: pd.DataFrame, settings: Settings) -> Fitted:
    cfg, cal = ctx.cfg, ctx.cal
    train_idx = np.asarray(train_idx, int)
    tr = cal.loc[train_idx]
    S_tr = s_vector(ctx, train_idx, settings)
    y = tr[TARGET].to_numpy(float)
    pts = points_for_mode(points_raw, settings.point_mode)
    n_iter = 1 + (cfg["reservoir"]["model_iterations"] if settings.point_mode == "model" else 0)
    for it in range(n_iter):
        level = fit_level(pts, ctx.wells, cfg, settings.alpha_A)
        flow = fit_flow(tr, S_tr, level.predict(tr) - y, settings, cfg)
        if it < n_iter - 1:
            # model-consistent correction = build-up still missing at the end of the shut-in according to
            # the fitted B, clipped to [0, max_horner_correction] like Horner (no runaway A <-> B loop)
            pidx = pts["cal_index"].to_numpy(int)
            corr = flow.dp(cal.loc[pidx], s_vector(ctx, pidx, settings))
            corr = np.clip(corr, 0.0, cfg["reservoir"]["max_horner_correction_bar"])
            pts = pts.assign(p_res=pts["p last day"].to_numpy(float) + corr)
    gb = None
    if settings.residual:
        base = level.predict(tr) - flow.dp(tr, S_tr)
        gb = make_residual_gb(cfg, settings.gb).fit(_resid_X(tr, S_tr), y - base)
    return Fitted(level=level, flow=flow, gb=gb, settings=settings, points=pts)


def predict(ctx: Context, fitted: Fitted, idx: np.ndarray, offsets: dict | None = None) -> pd.DataFrame:
    idx = np.asarray(idx, int)
    rows = ctx.cal.loc[idx]
    S = s_vector(ctx, idx, fitted.settings)
    off = rows["well"].map(offsets or {}).fillna(0.0).to_numpy(float)
    p_res = fitted.level.predict(rows) + off
    dp = fitted.flow.dp(rows, S)
    resid = fitted.gb.predict(_resid_X(rows, S)) if fitted.gb is not None else np.zeros(len(idx))
    return pd.DataFrame({"p_res": p_res, "dp_flow": dp, "resid": resid, "pred": p_res - dp + resid, "S": S},
                        index=idx)


def anchor_offsets(ctx: Context, fitted: Fitted, train_idx: np.ndarray, n_days: int | None = None,
                   on: str | None = None) -> dict:
    """Median residual of the last n_days valid training days of each well: every day type ("all") or
    production days only. Defaults: the fitted settings (anchor_days, anchor_on)."""
    n_days = fitted.settings.anchor_days if n_days is None else n_days
    on = fitted.settings.anchor_on if on is None else on
    rows = ctx.cal.loc[np.asarray(train_idx, int)].sort_values("DATEPRD")
    if on == "production":
        rows = rows[rows["day_type"] == "production"]
    last = rows.groupby("well").tail(n_days)
    pr = predict(ctx, fitted, last.index.to_numpy())
    res = last[TARGET] - pr["pred"]
    return res.groupby(last["well"]).median().to_dict()


# ---------------------------------------------------------------------------------------------
# Uncertainty band (horizon x day type, from the simulated-failure residuals) and range flags
# ---------------------------------------------------------------------------------------------
def day_group(frame: pd.DataFrame) -> np.ndarray:
    return np.select([frame["is_restart"].to_numpy(bool), frame["day_type"].eq("production").to_numpy(),
                      frame["day_type"].eq("shut-in").to_numpy()], ["partial / restart", "production", "shut-in"],
                     "partial / restart")


def horizon_bin(horizon: np.ndarray, edges: list) -> np.ndarray:
    labels = [f"{a}-{b} d" for a, b in zip(edges[:-1], edges[1:])] + [f"> {edges[-1]} d"]
    return np.asarray(labels, dtype=object)[np.clip(np.digitize(horizon, edges[1:]), 0, len(labels) - 1)]


def fit_band(resid: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """resid: columns residual (BHP - pred), horizon (days since the failure), group. Returns per (bin, group)
    the 10 % and 90 % residual quantiles; a cell with too few residuals uses its horizon bin, then all."""
    b = cfg["band"]
    lo_q, hi_q = b["quantiles"]
    r = resid.assign(bin=horizon_bin(resid["horizon"].to_numpy(), b["horizon_edges_days"]))
    rows = []
    for hb in horizon_bin(np.array(b["horizon_edges_days"]) + 1, b["horizon_edges_days"]):
        for g in ["production", "shut-in", "partial / restart"]:
            cell = r[(r["bin"] == hb) & (r["group"] == g)]
            source = "cell"
            if len(cell) < b["min_residuals_per_cell"]:
                cell, source = r[r["bin"] == hb], "horizon bin"
            if len(cell) < b["min_residuals_per_cell"]:
                cell, source = r, "all"
            rows.append({"bin": hb, "group": g, "n": len(cell), "source": source,
                         "q_low": float(cell["residual"].quantile(lo_q)), "q_high": float(cell["residual"].quantile(hi_q))})
    return pd.DataFrame(rows)


def apply_band(frame: pd.DataFrame, pred: np.ndarray, horizon: np.ndarray, band: pd.DataFrame,
               cfg: dict) -> tuple[np.ndarray, np.ndarray]:
    key = pd.DataFrame({"bin": horizon_bin(horizon, cfg["band"]["horizon_edges_days"]), "group": day_group(frame)})
    q = key.merge(band, on=["bin", "group"], how="left")
    return pred + q["q_low"].to_numpy(float), pred + q["q_high"].to_numpy(float)


def range_reference(cal: pd.DataFrame, train_idx: np.ndarray, residual: bool) -> pd.DataFrame:
    cols = ["water_cut", "q_eff_liq"] + (["AVG_WHP_P"] if residual else [])
    tr = cal.loc[np.asarray(train_idx, int)]
    tr = tr[tr["shut_frac"] < 1]
    return tr.groupby("well")[cols].agg(["min", "max"])


def out_of_range(rows: pd.DataFrame, ref: pd.DataFrame) -> np.ndarray:
    flag = np.zeros(len(rows), bool)
    flowing = (rows["shut_frac"] < 1).to_numpy()
    for col in ref.columns.get_level_values(0).unique():
        lo = rows["well"].map(ref[(col, "min")]).to_numpy(float)
        hi = rows["well"].map(ref[(col, "max")]).to_numpy(float)
        v = rows[col].to_numpy(float)
        flag |= flowing & ((v < lo) | (v > hi))
    return flag
