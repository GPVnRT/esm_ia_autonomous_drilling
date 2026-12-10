"""v4 data: raw sheet, complete daily calendar per producer with hourly rates, rate-change events, true
shut-in clock, field net voidage, measured BHP (target only) and the per-well chronological split.

Inputs are read from INPUT_COLUMNS only: never the downhole pressure, its temperature or AVG_DP_TUBING.
Every quantity of day J uses data up to day J only (causal), except the target itself.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .config import ROOT

TARGET = "AVG_DOWNHOLE_PRESSURE"
FORBIDDEN = [TARGET, "AVG_DP_TUBING", "AVG_DOWNHOLE_TEMPERATURE"]
NUMERIC_COLUMNS = ["ON_STREAM_HRS", "AVG_DOWNHOLE_PRESSURE", "AVG_DOWNHOLE_TEMPERATURE", "AVG_DP_TUBING",
                   "AVG_ANNULUS_PRESS", "AVG_CHOKE_SIZE_P", "AVG_WHP_P", "AVG_WHT_P", "DP_CHOKE_SIZE",
                   "BORE_OIL_VOL", "BORE_GAS_VOL", "BORE_WAT_VOL", "BORE_WI_VOL"]
INPUT_COLUMNS = ["DATEPRD", "well", "FLOW_KIND", "WELL_TYPE", "ON_STREAM_HRS", "BORE_OIL_VOL", "BORE_WAT_VOL",
                 "BORE_GAS_VOL", "AVG_CHOKE_SIZE_P", "AVG_WHP_P", "AVG_WHT_P", "DP_CHOKE_SIZE"]


def load_raw(cfg: dict) -> pd.DataFrame:
    """Daily sheet; numeric columns coerced (a corrupted cell becomes NaN), short well names."""
    d = cfg["data"]
    df = pd.read_excel(ROOT / d["file"], sheet_name=d["sheet"], engine="openpyxl")
    for column in NUMERIC_COLUMNS:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df["DATEPRD"] = pd.to_datetime(df["DATEPRD"])
    df["well"] = df["NPD_WELL_BORE_NAME"].astype(str).str.replace("15/9-", "", regex=False).str.strip()
    for column in ["FLOW_KIND", "WELL_TYPE"]:
        df[column] = df[column].astype(str).str.strip()
    return df


def producers(raw: pd.DataFrame, cfg: dict) -> list[str]:
    """Oil producers with at least one full producing day (same list as v1-v3)."""
    return sorted(raw.loc[_production_mask(raw, cfg), "well"].unique())


def _production_mask(raw: pd.DataFrame, cfg: dict) -> pd.Series:
    return ((raw["FLOW_KIND"] == "production") & (raw["WELL_TYPE"] == "OP")
            & (raw["ON_STREAM_HRS"] >= cfg["data"]["full_day_hours"]) & (raw["BORE_OIL_VOL"] > 0))


# ---------------------------------------------------------------------------------------------
# Hourly rate history and rate-change events
# ---------------------------------------------------------------------------------------------
def rate_events(hours: np.ndarray, q_eff: np.ndarray, gap: np.ndarray, cfg: dict) -> dict:
    """Piecewise-constant hourly rate of one well, as rate-change events (time in days, step in Sm3/d).

    Day i covers [i, i + 1). A full day (>= full_day_hours) flows all day at q_eff. A partial day flows
    hours / 24 of the day at q_eff = volume / (hours / 24): shut first then producing if the well was shut
    the evening before (restart day), producing then shut otherwise. A data gap keeps the previous state.
    The flowing rate only changes when it moves by more than max(rel_step x rate, abs_step); shut-ins and
    restarts always count. Returns times, steps, shut_frac (off fraction of each day), q_mean (daily volume)."""
    d = cfg["data"]
    rel, abs_step, full = d["rate_rel_step"], d["rate_abs_step"], d["full_day_hours"] / 24
    n = len(hours)
    times, steps = [], []
    level = 0.0
    shut_frac, q_mean = np.zeros(n), np.zeros(n)
    end_on = False

    def set_level(t, new):
        nonlocal level
        if new != level:
            times.append(t)
            steps.append(new - level)
            level = new

    def flowing_level(q):
        if level <= 0 or abs(q - level) > max(rel * level, abs_step):
            return q
        return level

    for i in range(n):
        if gap[i]:
            shut_frac[i] = 0.0 if level > 0 else 1.0
            q_mean[i] = level
            end_on = level > 0
            continue
        f = min(max(hours[i] / 24, 0.0), 1.0)
        q = q_eff[i]
        if f <= 0 or q <= 0:
            set_level(i, 0.0)
            shut_frac[i], end_on = 1.0, False
        elif f >= full:
            set_level(i, flowing_level(q))
            end_on = True
        elif not end_on:                       # restart day: shut, then producing
            set_level(i, 0.0)
            set_level(i + 1 - f, flowing_level(q))
            shut_frac[i], end_on = 1 - f, True
        else:                                  # producing, then shut
            set_level(i, flowing_level(q))
            set_level(i + f, 0.0)
            shut_frac[i], end_on = 1 - f, False
        q_mean[i] = q * f
    return {"times": np.asarray(times, float), "steps": np.asarray(steps, float),
            "shut_frac": shut_frac, "q_mean": q_mean}


def shutin_clock(off: np.ndarray) -> dict:
    """Clock of the TRUE shut-ins (whole day off; data gaps keep the previous state).
    days_since_restart, shutin_elapsed (days, during a shut-in), shutin_duration_before, tp (length of the
    production run before the shut-in), cycle_id. Causal: day J only uses days <= J."""
    n = len(off)
    out = {k: np.full(n, np.nan) for k in
           ["days_since_restart", "shutin_elapsed", "shutin_duration_before", "tp", "cycle_id"]}
    cycle, on_len, off_len = 0, 0, 0
    last_on_len = last_off_len = tp_cycle = np.nan
    prev = None
    for i, is_off in enumerate(off):
        is_off = bool(is_off)
        if is_off:
            if prev is not True:
                last_on_len = on_len if prev is False else np.nan
                off_len = 0
            off_len += 1
            out["shutin_elapsed"][i] = off_len
            out["tp"][i] = last_on_len
        else:
            if prev is not False:
                cycle += 1
                last_off_len = off_len if prev is True else np.nan
                tp_cycle = last_on_len if prev is True else np.nan
                on_len = 0
            out["days_since_restart"][i] = on_len
            on_len += 1
            out["shutin_duration_before"][i] = last_off_len
            out["tp"][i] = tp_cycle
        out["cycle_id"][i] = cycle
        prev = is_off
    return out


def field_voidage(raw: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Field net voidage (10^6 Sm3), causal: cum water injected by the injectors up to t - lag minus cum
    oil + water produced by all producers up to t."""
    d = cfg["data"]
    dates = pd.date_range(raw["DATEPRD"].min(), raw["DATEPRD"].max(), freq="D")
    inj = (raw[raw["well"].isin(d["injectors"])].groupby("DATEPRD")["BORE_WI_VOL"].sum(min_count=1)
           .reindex(dates).fillna(0.0))
    rows = raw[(raw["WELL_TYPE"] == "OP") & (raw["FLOW_KIND"] == "production")]
    prod = ((rows["BORE_OIL_VOL"].fillna(0) + rows["BORE_WAT_VOL"].fillna(0))
            .groupby(rows["DATEPRD"]).sum().reindex(dates).fillna(0.0))
    lag = d["voidage_lag_days"]
    cum_inj = inj.cumsum().shift(lag).fillna(0.0) if lag else inj.cumsum()
    out = pd.DataFrame({"DATEPRD": dates, "net_voidage": ((cum_inj - prod.cumsum()) / 1e6).to_numpy()})
    return out


# ---------------------------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------------------------
def build_calendar(raw: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, dict]:
    """One row per calendar day and producer (shut-ins included) + the rate-change events of each well.
    Reads INPUT_COLUMNS only. The measured BHP is NOT added here (see add_target)."""
    d = cfg["data"]
    wells = producers(raw, cfg)
    src = raw.loc[raw["well"].isin(wells) & (raw["WELL_TYPE"] == "OP"), INPUT_COLUMNS]
    src = src.drop_duplicates(["well", "DATEPRD"])
    frames, events = [], {}
    for well, g in src.groupby("well"):
        g = g.set_index("DATEPRD").sort_index()
        cal = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="D"))
        cal.index.name = "DATEPRD"
        absent = cal["well"].isna()
        hrs = cal["ON_STREAM_HRS"]
        liquid = cal["BORE_OIL_VOL"] + cal["BORE_WAT_VOL"]
        hrs_zero = ~absent & (hrs == 0)
        partial = ~absent & (hrs > 0) & (hrs < d["full_day_hours"])
        production = (~absent & (hrs >= d["full_day_hours"]) & (cal["BORE_OIL_VOL"] > 0)
                      & (cal["FLOW_KIND"] == "production"))
        gap = absent | hrs.isna() | (~hrs_zero & liquid.isna())
        frac = (hrs / 24).clip(0, 1)
        q_eff = (liquid / frac.where(frac > 0)).where(frac > 0, 0.0)
        ev = rate_events(hrs.fillna(0).to_numpy(), q_eff.fillna(0).to_numpy(), gap.to_numpy(), cfg)
        events[well] = {"times": ev["times"], "steps": ev["steps"]}
        off = ev["shut_frac"] >= 1
        out = pd.DataFrame({"well": well, "day_index": np.arange(len(cal)), "is_gap": gap.to_numpy(),
                            "ON_STREAM_HRS": hrs.to_numpy(), "shut_frac": ev["shut_frac"],
                            "q_liq": ev["q_mean"], "q_eff_liq": q_eff.to_numpy()}, index=cal.index)
        out["day_type"] = np.select([gap, production, hrs_zero, partial],
                                    ["gap", "production", "shut-in", "partial"], "other")
        for key, values in shutin_clock(off).items():
            out[key] = values
        out["is_restart"] = (~off) & (out["days_since_restart"] == 0) & out["shutin_duration_before"].notna()
        for column in ["AVG_WHP_P", "AVG_WHT_P", "AVG_CHOKE_SIZE_P", "DP_CHOKE_SIZE"]:
            out[column] = cal[column]
        out["water_cut"] = (cal["BORE_WAT_VOL"] / liquid.where(liquid > 0)).clip(0, 1).ffill()
        out["GOR"] = (cal["BORE_GAS_VOL"] / cal["BORE_OIL_VOL"].where(cal["BORE_OIL_VOL"] > 0)).ffill()
        out["cum_well"] = out["q_liq"].cumsum() / 1e6
        frames.append(out.reset_index())
    cal = pd.concat(frames, ignore_index=True).merge(field_voidage(raw, cfg), on="DATEPRD", how="left")
    return cal.sort_values(["well", "DATEPRD"]).reset_index(drop=True), events


def add_target(cal: pd.DataFrame, raw: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Measured BHP: TARGET = valid reading (> min_valid_bhp) on a non-gap day; dead_gauge otherwise."""
    cal = cal.copy()
    t = raw.drop_duplicates(["well", "DATEPRD"])[["well", "DATEPRD", TARGET]].rename(columns={TARGET: "bhp_raw"})
    cal = cal.merge(t, on=["well", "DATEPRD"], how="left")
    usable = ~cal["is_gap"]
    cal[TARGET] = cal["bhp_raw"].where(usable & (cal["bhp_raw"] > cfg["data"]["min_valid_bhp"]))
    cal["dead_gauge"] = usable & cal["bhp_raw"].notna() & (cal["bhp_raw"] <= cfg["data"]["min_valid_bhp"])
    return cal


def split_boundaries(raw: pd.DataFrame, cfg: dict, share: float) -> pd.Series:
    """Per well, first TEST date of the chronological split: the first `share` of its valid full producing
    days (BHP > min_valid_bhp, date order) are train. share = 0.70 gives exactly the v1-v3 split."""
    valid = raw.loc[_production_mask(raw, cfg)]
    valid = valid[valid[TARGET] > cfg["data"]["min_valid_bhp"]].sort_values(["well", "DATEPRD"])
    rank = valid.groupby("well").cumcount()
    size = valid.groupby("well")["DATEPRD"].transform("size")
    test = valid[~(rank < np.round(share * size))]
    return test.groupby("well")["DATEPRD"].min()


def main_test_rows(raw: pd.DataFrame, cfg: dict, share: float) -> pd.DataFrame:
    """The v1-style test rows (well, DATEPRD): valid full producing days after the boundary."""
    valid = raw.loc[_production_mask(raw, cfg)]
    valid = valid[valid[TARGET] > cfg["data"]["min_valid_bhp"]].sort_values(["well", "DATEPRD"])
    rank = valid.groupby("well").cumcount()
    size = valid.groupby("well")["DATEPRD"].transform("size")
    return valid.loc[~(rank < np.round(share * size)), ["well", "DATEPRD"]].reset_index(drop=True)
