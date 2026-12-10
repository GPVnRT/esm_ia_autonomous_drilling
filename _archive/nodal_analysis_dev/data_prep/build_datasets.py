"""Build the cleaned Volve dataset and the external datasets for the BHP / nodal analysis work.

Run from Claude_code_ESMIA/Nodal_Analysis:

    .venv/bin/python data_prep/build_datasets.py

Inputs (raw, never modified)
    reference_repos/volve-field-data-analysis/oilwell_production_data.xlsx   Volve daily production
    database_drilling/external/sodir/                 Sodir FactPages tables (NLOD 2.0)
    database_drilling/external/norne_opm/VFP/         Norne VFP tables (ODbL), from OPM opm-tests
    database_drilling/external/3W_petrobras/          3W dataset, normal-operation subset (CC BY 4.0)
    database_drilling/Volve_realtime_depth_Tunkiel/   Volve drilling logs (MD + TVD)

Outputs: database_drilling/processed/nodal_analysis/ (see README.md written there).

The cleaning reuses the day and gauge classes of ser-arthur's `volve` package (Apache 2.0):
a BHP reading is kept as a training target only if the gauge was "live" that day.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
NODAL = HERE.parent
ROOT = NODAL.parents[1]  # A.ESM_IA
REPO = NODAL / "reference_repos" / "volve-field-data-analysis"
XLSX = REPO / "oilwell_production_data.xlsx"
DB = ROOT / "database_drilling"
EXT = DB / "external"
OUT = DB / "processed" / "nodal_analysis"

if str(REPO) not in sys.path:  # normally already there through the venv's .pth file
    sys.path.insert(0, str(REPO))
from volve import data, field, pressure, states  # noqa: E402

G = 9.80665
# Volve fluid data from the discovery-well DSTs (Sodir, wellbore_dst + wellbore_history, 15/9-19 SR and 15/9-19 A)
OIL_DENSITY_STOCK_TANK = 0.88   # g/cm3, DSTs: 0.870, 0.892, 0.902
GAS_GRAVITY = 0.74              # air = 1, DSTs: 0.730-0.740
DST_GOR = 90.0                  # Sm3/Sm3, DSTs: 72, 90, 98
WATER_DENSITY = 1.025           # g/cm3, North Sea formation / injected sea water (assumption)

# Production-file well name -> Sodir wellbore name. F-11 in the production file is the producing
# sidetrack 15/9-F-11 B (completed 15.06.2013, the only F-11 wellbore with purpose PRODUCTION).
NPD_WELLBORE = {
    "F-1 C": "15/9-F-1 C", "F-11": "15/9-F-11 B", "F-12": "15/9-F-12", "F-14": "15/9-F-14",
    "F-15 D": "15/9-F-15 D", "F-4": "15/9-F-4", "F-5": "15/9-F-5",
}
# Values the operator's own instruments rule out (ser-arthur evidence register, P2-2)
WATER_RULED_OUT = [("F-12", "2008-05-24"), ("F-12", "2008-05-25")]
THEO_MIN_HOURS, THEO_MIN_BHP = 23, 50.0  # the filter used in volve_app_Theo/vg_model.py


def read_sodir(name: str) -> pd.DataFrame:
    return pd.read_csv(EXT / "sodir" / f"{name}.csv", encoding="utf-8-sig", low_memory=False)


# ---------------------------------------------------------------------------------------------
# 1. Volve daily data: classes, cleaning flags, features
# ---------------------------------------------------------------------------------------------
def bhp_status(days: pd.DataFrame) -> pd.Series:
    """Why a well-day's downhole pressure can or cannot be used as a training target ('ok' if it can)."""
    conditions = [
        days["role"] != "producer",
        days["flow"] != "production",
        days["hours_state"] != "full",
        days["gauge"] != "live",
        days["negative_volume"] | days["water_ruled_out"],
        days["dhp"] <= days["whp"],
    ]
    reasons = [
        "not_a_producer_day",
        "not_producing",
        "partial_day",
        "gauge_" + days["gauge"].fillna("no_row").astype(str),
        "volume_flag",
        "bhp_below_whp",
    ]
    out = pd.Series("ok", index=days.index, dtype=object)
    # np.select takes the first true condition, so build it in reverse priority
    for cond, reason in zip(reversed(conditions), reversed(reasons)):
        out = out.where(~cond, reason)
    return out


def build_volve_days() -> tuple[pd.DataFrame, pd.DataFrame]:
    days = states.classify(data.load_daily(XLSX))

    # Known impossible water volumes: blank them, keep a flag
    key = list(zip(days["well"], days["date"].dt.strftime("%Y-%m-%d")))
    days["water_ruled_out"] = pd.Series([k in WATER_RULED_OUT for k in key], index=days.index)
    for col in ["water", "water_rate"]:
        days.loc[days["water_ruled_out"], col] = np.nan
    days["liquid_rate"] = days["oil_rate"] + days["water_rate"]

    # Ratios (from daily volumes)
    liquid = days["oil"] + days["water"]
    days["wct"] = (days["water"] / liquid).where(liquid > 0).clip(0, 1)
    days["gor"] = (days["gas"] / days["oil"]).where(days["oil"] > 0)
    days["wor"] = (days["water"] / days["oil"]).where(days["oil"] > 0)
    days["glr"] = (days["gas"] / liquid).where(liquid > 0)
    days["dp_tubing_calc"] = days["dhp"] - days["whp"]  # = AVG_DP_TUBING when the gauge works

    # Field-wide gas allocation (one GOR booked to every well): GOR says nothing about the well then
    regimes = field.gor_regimes(days)
    common = set()
    for _, r in regimes[regimes["common_ratio"]].iterrows():
        common |= set(pd.period_range(r["start"], r["end"], freq="M"))
    days["gor_common_ratio"] = days["date"].dt.to_period("M").isin(common)

    # Target status, ours and Theo's
    days["bhp_status"] = bhp_status(days)
    days["bhp_target_ok"] = days["bhp_status"].eq("ok")
    days["theo_target_ok"] = (
        days["flow_kind"].eq("production") & days["well_type"].eq("OP") & (days["hours"] >= THEO_MIN_HOURS)
        & (days["oil"] > 0) & (days["dhp"] > THEO_MIN_BHP)
    )

    # Per-well history features
    days = days.sort_values(["well", "date"]).reset_index(drop=True)
    g = days.groupby("well")
    for col in ["oil", "water", "gas"]:
        days[f"cum_{col}"] = g[col].transform(lambda s: s.fillna(0).clip(lower=0).cumsum())
    first_prod = days[days["flow"].eq("production")].groupby("well")["date"].min()
    days["days_on_production"] = (days["date"] - days["well"].map(first_prod)).dt.days
    days.loc[days["days_on_production"] < 0, "days_on_production"] = np.nan

    # Reservoir pressure: last stabilised shut-in reading of the same well, strictly before the day
    readings = pressure.shut_in_readings(days)
    stable = readings[readings["stabilised"]][["well", "date", "dhp"]].rename(
        columns={"dhp": "pr_last_shutin_bar", "date": "pr_date"})
    days = pd.merge_asof(days.sort_values("date"), stable.sort_values("pr_date"), left_on="date",
                         right_on="pr_date", by="well", allow_exact_matches=False, direction="backward")
    days["days_since_pr"] = (days["date"] - days["pr_date"]).dt.days
    days["drawdown_bar"] = days["pr_last_shutin_bar"] - days["dhp"]
    ok_dd = days["bhp_target_ok"] & (days["drawdown_bar"] > 5)
    days["pi_liquid"] = (days["liquid_rate"] / days["drawdown_bar"]).where(ok_dd)  # Sm3/d/bar
    days = days.drop(columns="pr_date").sort_values(["well", "date"]).reset_index(drop=True)
    return days, readings


def build_field_daily(days: pd.DataFrame) -> pd.DataFrame:
    """Field totals per calendar day, water injection per injector, rolling and cumulative features."""
    calendar = pd.date_range(days["date"].min(), days["date"].max(), freq="D")
    prod = days[days["flow"].eq("production")].groupby("date")[["oil", "water", "gas"]].sum()
    inj = days[days["flow"].eq("injection")].pivot_table(index="date", columns="well", values="wi", aggfunc="sum")
    inj.columns = [f"wi_{c}" for c in inj.columns]
    f = pd.DataFrame(index=calendar).join(prod).join(inj).fillna(0.0)
    f.index.name = "date"
    f["wi_total"] = f.filter(like="wi_").sum(axis=1)
    f["liquid"] = f["oil"] + f["water"]
    f["wct"] = (f["water"] / f["liquid"]).where(f["liquid"] > 0)
    f["wor"] = (f["water"] / f["oil"]).where(f["oil"] > 0)
    f["gor"] = (f["gas"] / f["oil"]).where(f["oil"] > 0)
    for w in (30, 90, 180):
        f[f"wi_total_sum_{w}d"] = f["wi_total"].rolling(w, min_periods=1).sum()
        f[f"liquid_sum_{w}d"] = f["liquid"].rolling(w, min_periods=1).sum()
        f[f"vrr_surface_{w}d"] = (f[f"wi_total_sum_{w}d"] / f[f"liquid_sum_{w}d"]).where(f[f"liquid_sum_{w}d"] > 0)
    f["cum_wi"] = f["wi_total"].cumsum()
    f["cum_liquid"] = f["liquid"].cumsum()
    f["cum_oil"] = f["oil"].cumsum()
    f["cum_voidage_surface"] = f["cum_wi"] - f["cum_liquid"]  # surface volumes: Bo not applied
    f["vrr_surface_cum"] = (f["cum_wi"] / f["cum_liquid"]).where(f["cum_liquid"] > 0)
    return f.reset_index()


def add_field_features(days: pd.DataFrame, fd: pd.DataFrame) -> pd.DataFrame:
    cols = ["date"] + [c for c in fd.columns if c.startswith(("wi_", "vrr_", "cum_wi", "cum_voidage"))]
    renamed = fd[cols].rename(columns={c: f"field_{c}" for c in cols if c != "date"})
    return days.merge(renamed, on="date", how="left")


# ---------------------------------------------------------------------------------------------
# 2. Static well data (Sodir + DST fluids + drilling-log trajectories) and physics proxies
# ---------------------------------------------------------------------------------------------
def build_wells_static() -> pd.DataFrame:
    dev = read_sodir("wellbore_development_all")
    keep = {
        "wlbWellboreName": "npd_wellbore", "wlbPurpose": "purpose", "wlbContent": "content",
        "wlbEntryDate": "spud_date", "wlbCompletionDate": "completion_date", "wlbTotalDepth": "td_md_m",
        "wlbFinalVerticalDepth": "td_tvd_m", "wlbKellyBushElevation": "kb_elevation_m",
        "wlbWaterDepth": "water_depth_m", "wlbKickOffPoint": "kick_off_point_m",
        "wlbNsDecDeg": "lat_surface", "wlbEwDecDeg": "lon_surface", "wlbFactPageUrl": "factpage_url",
    }
    s = dev[dev["wlbWellboreName"].isin(NPD_WELLBORE.values())][list(keep)].rename(columns=keep)
    s.insert(0, "well", s["npd_wellbore"].map({v: k for k, v in NPD_WELLBORE.items()}))
    for col in ["spud_date", "completion_date"]:
        s[col] = pd.to_datetime(s[col], format="%d.%m.%Y")
    s["td_tvd_over_md"] = s["td_tvd_m"] / s["td_md_m"]  # 1 = vertical; low = long deviated well
    s["oil_density_st_gcc"] = OIL_DENSITY_STOCK_TANK
    s["gas_gravity"] = GAS_GRAVITY
    s["dst_gor"] = DST_GOR
    return s.sort_values("well").reset_index(drop=True)


def add_static_and_physics(days: pd.DataFrame, wells_static: pd.DataFrame) -> pd.DataFrame:
    days = days.merge(wells_static[["well", "td_md_m", "td_tvd_m", "td_tvd_over_md"]], on="well", how="left")
    # Liquid column density (no gas, stock-tank oil): an upper bound of the flowing mixture density
    rho = days["wct"] * WATER_DENSITY + (1 - days["wct"]) * OIL_DENSITY_STOCK_TANK
    days["rho_liquid_gcc"] = rho
    days["hydro_grad_bar_per_km"] = rho * 1000 * G * 1000 / 1e5
    # Static head over the well's TD TVD: a per-well proxy (the gauge sits above TD, depth unknown)
    days["hydro_proxy_td_bar"] = days["hydro_grad_bar_per_km"] * days["td_tvd_m"] / 1000
    return days


def build_trajectories() -> pd.DataFrame:
    """MD -> TVD (and inclination) from the Volve drilling logs, binned every 10 m MD."""
    files = {
        "F-14": "Norway-StatoilHydro-15_9-F-14 depth.csv",
        "F-5": "Norway-StatoilHydro-15_9-F-5 depth.csv",
        "F-15 (pilot)": "Norway-StatoilHydro-15_9-F-15 depth.csv",
        "F-15 S": "Norway-StatoilHydro-15_9-F-15S depth.csv",
    }
    cols = ("Measured Depth m", "Hole Depth (TVD) m", "MWD Continuous Inclination dega")
    out = []
    for well, name in files.items():
        path = DB / "Volve_realtime_depth_Tunkiel" / name
        if not path.exists():
            continue
        d = pd.read_csv(path, usecols=lambda c: c in cols).dropna(subset=list(cols[:2]))
        d = d[(d[cols[0]] > 0) & (d[cols[1]] > 0)]
        d["md_bin"] = (d[cols[0]] // 10) * 10
        b = d.groupby("md_bin").agg(tvd_m=(cols[1], "median"), inclination_deg=(cols[2], "median")).reset_index()
        b = b[b["tvd_m"] <= b["md_bin"] + 1]  # TVD can't exceed MD
        b.insert(0, "wellbore", well)
        out.append(b.rename(columns={"md_bin": "md_m"}))
    return pd.concat(out, ignore_index=True)


# ---------------------------------------------------------------------------------------------
# 3. Drop-in cleaned workbook for volve_app_Theo (same sheet name and columns)
# ---------------------------------------------------------------------------------------------
def write_theo_dropin(days: pd.DataFrame, path: Path) -> None:
    raw = pd.read_excel(XLSX, sheet_name=data.DAILY_SHEET)
    raw["_date"] = pd.to_datetime(raw["DATEPRD"])
    raw["_well"] = raw["NPD_WELL_BORE_NAME"].map(data.short_name)
    flags = days[days["has_row"]][["date", "well", "gauge", "bhp_status", "gor_common_ratio", "water_ruled_out"]]
    m = raw.merge(flags, left_on=["_date", "_well"], right_on=["date", "well"], how="left")
    bad_bhp = m["gauge"].ne("live")
    for col in ["AVG_DOWNHOLE_PRESSURE", "AVG_DOWNHOLE_TEMPERATURE", "AVG_DP_TUBING"]:
        m[col] = pd.to_numeric(m[col], errors="coerce").where(~bad_bhp)
    m.loc[m["water_ruled_out"].fillna(False).astype(bool), "BORE_WAT_VOL"] = np.nan
    m = m.rename(columns={"gauge": "GAUGE_STATE", "bhp_status": "BHP_STATUS", "gor_common_ratio": "GOR_COMMON_RATIO"})
    m = m.drop(columns=["_date", "_well", "date", "well", "water_ruled_out"])
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        m.to_excel(xl, sheet_name=data.DAILY_SHEET, index=False)


# ---------------------------------------------------------------------------------------------
# 4. External datasets
# ---------------------------------------------------------------------------------------------
def _expand(tokens: list[str]) -> list[float]:
    """Eclipse number list, with repeat counts like 3*100.0."""
    vals: list[float] = []
    for t in tokens:
        if "*" in t:
            n, v = t.split("*")
            vals += [float(v)] * int(n)
        else:
            vals.append(float(t))
    return vals


def parse_vfpprod(text: str) -> list[dict]:
    """Parse every VFPPROD table in an Eclipse include file into long records."""
    text = re.sub(r"--[^\n]*", "", text)
    rows: list[dict] = []
    for block in re.split(r"\bVFPPROD\b", text)[1:]:
        recs = [r.split() for r in block.split("/")]
        head = [t.strip("'") for t in recs[0]]
        table, datum, rate_t, wfr_t, gfr_t = int(head[0]), float(head[1]), head[2], head[3], head[4]
        rates, thps, wfrs, gfrs, alqs = (_expand(r) for r in recs[1:6])
        n = len(thps) * len(wfrs) * len(gfrs) * len(alqs)
        for r in recs[6:6 + n]:
            i, j, k, a = (int(x) for x in r[:4])
            bhps = _expand(r[4:])
            for q, bhp in zip(rates, bhps):
                rows.append({"table": table, "datum_depth_m": datum, "rate_type": rate_t, "wfr_type": wfr_t,
                             "gfr_type": gfr_t, "thp_bar": thps[i - 1], "wfr": wfrs[j - 1], "gfr": gfrs[k - 1],
                             "alq": alqs[a - 1], "rate": q, "bhp_bar": bhp})
    return rows


def build_norne_vfp() -> pd.DataFrame:
    folder = EXT / "norne_opm" / "VFP"
    out = []
    for path in sorted(folder.glob("*.Ecl")):
        if "PIPE" in path.name:
            continue  # flowline tables, not well tubing
        text = path.read_text(errors="ignore")
        if "VFPPROD" not in text:
            continue  # injectors (VFPINJ)
        df = pd.DataFrame(parse_vfpprod(text))
        df.insert(0, "well", path.stem)
        df.insert(1, "source_file", path.name)
        out.append(df)
    vfp = pd.concat(out, ignore_index=True)
    vfp["dp_tubing_bar"] = vfp["bhp_bar"] - vfp["thp_bar"]
    return vfp


PA_TO_BAR = 1e-5
W3_COLS = ["P-PDG", "T-PDG", "P-TPT", "T-TPT", "P-MON-CKP", "T-JUS-CKP", "P-JUS-CKGL", "QGL", "P-ANULAR"]


def build_3w() -> tuple[pd.DataFrame, pd.DataFrame]:
    """3W instances: per-instance quality summary, and 1-minute means of the usable ones.

    Quality rules, learnt from the files themselves:
    - a dead gauge reads 0 or a negative sentinel (-68.9 bar, -999 degC): a pressure is valid only
      between 1 and 1000 bar (WELL-00015's TPT reads 29,000 bar: a unit error);
    - a frozen gauge doesn't move (WELL-00020: one value for 100 % of its PDG readings): PDG standard
      deviation must exceed 0.01 bar;
    - a saturated gauge sits at its ceiling (WELL-00006: pinned at 448.58 bar with drops, 36 degC
      downhole): not usable when over 5 % of its readings equal the instance's maximum. (A "most
      frequent value" rule would wrongly reject very steady wells such as WELL-00003.)
    - an instance is kept when at least half of its seconds have a valid PDG and a valid TPT.
    """
    folders = {"0_normal": EXT / "3W_petrobras" / "class0_normal",
               "5_productivity_loss": EXT / "3W_petrobras" / "class5_productivity_loss"}
    summary, frames = [], []
    for event, folder in folders.items():
        for path in sorted(folder.glob("*.parquet")):
            d = pd.read_parquet(path)
            well = path.name.split("_")[0]
            pdg, tpt = d["P-PDG"] * PA_TO_BAR, d["P-TPT"] * PA_TO_BAR
            both = pdg.between(1, 1000) & tpt.between(1, 1000)
            p = pdg.where(both)
            info = {
                "event_folder": event, "instance": path.stem, "well": well, "start": d.index.min(),
                "end": d.index.max(), "rows_1hz": len(d),
                "pdg_valid_share": float(pdg.between(1, 1000).mean()),
                "tpt_valid_share": float(tpt.between(1, 1000).mean()),
                "both_valid_share": float(both.mean()),
                "pdg_std_bar": float(p.std()) if p.notna().any() else np.nan,
                "pdg_at_max_share": float((p == p.max()).sum() / max(p.notna().sum(), 1)),
            }
            info["usable_for_bhp"] = bool(info["both_valid_share"] >= 0.5 and info["pdg_std_bar"] > 0.01
                                          and info["pdg_at_max_share"] <= 0.05)
            summary.append(info)
            if not info["usable_for_bhp"]:
                continue
            d = d[both].copy()
            for c in ("T-PDG", "T-TPT"):
                d.loc[d[c] < -50, c] = np.nan  # -999 sentinel
            cols = [c for c in W3_COLS if c in d.columns]
            m = d[cols].resample("1min").mean()
            m["event_class"] = d["class"].resample("1min").max()  # 0 normal, 105 transient, 5 event
            m = m.dropna(subset=["P-PDG"])
            for c in cols:
                if c.startswith("P-"):
                    m[c] = m[c] * PA_TO_BAR
            m = m.rename(columns=lambda c: c.replace("-", "_").lower() + ("_bar" if c.startswith("P-") else ""))
            m.insert(0, "instance", path.stem)
            m.insert(0, "well", well)
            m.insert(0, "event_folder", event)
            frames.append(m.reset_index())
    return pd.DataFrame(summary), (pd.concat(frames, ignore_index=True) if frames else pd.DataFrame())


def build_sodir_volve() -> dict[str, pd.DataFrame]:
    out = {}
    fp = read_sodir("field_production_monthly")
    out["sodir_volve_field_production_monthly"] = fp[fp["prfInformationCarrier"].str.upper().eq("VOLVE")]
    dst = read_sodir("wellbore_dst")
    out["sodir_volve_discovery_dst"] = dst[dst["wlbName"].str.startswith("15/9-19")]
    ft = read_sodir("wellbore_formation_top")
    out["sodir_volve_discovery_formation_tops"] = ft[ft["wlbName"].str.startswith("15/9-19")]
    mud = read_sodir("wellbore_mud")
    out["sodir_volve_discovery_mud"] = mud[mud["wlbName"].str.startswith("15/9-19")]
    return out


# ---------------------------------------------------------------------------------------------
def add_norne_vlp_feature(days: pd.DataFrame, vfp: pd.DataFrame) -> pd.DataFrame:
    """What a standard, physics-based VLP would say: BHP at Norne's datum depth for this day's WHP,
    liquid rate, water cut and GOR. Learnt once on all Norne producer tables (gradient boosting as a
    smooth multi-dimensional interpolator). Not Volve's own tubing or depth: expect a per-well bias,
    use it as a feature, not as a prediction."""
    from sklearn.ensemble import HistGradientBoostingRegressor

    cols = ["thp_bar", "rate", "wfr", "gfr", "datum_depth_m"]
    v = vfp[vfp["rate_type"].eq("LIQ") & vfp["wfr_type"].eq("WCT") & vfp["gfr_type"].eq("GOR")].dropna(subset=cols)
    vlp = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.1, random_state=0).fit(v[cols], v["bhp_bar"])
    ok = days[["whp", "liquid_rate", "wct", "gor"]].notna().all(axis=1) & (days["liquid_rate"] > 0)
    x = pd.DataFrame({"thp_bar": days.loc[ok, "whp"], "rate": days.loc[ok, "liquid_rate"], "wfr": days.loc[ok, "wct"],
                      "gfr": days.loc[ok, "gor"], "datum_depth_m": float(v["datum_depth_m"].median())})
    days["norne_vlp_bhp"] = np.nan
    days.loc[ok, "norne_vlp_bhp"] = vlp.predict(x)
    return days


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    print("Volve daily data…")
    days, readings = build_volve_days()
    fd = build_field_daily(days)
    wells_static = build_wells_static()
    days = add_field_features(days, fd)
    days = add_static_and_physics(days, wells_static)
    vfp = build_norne_vfp()
    days = add_norne_vlp_feature(days, vfp)

    days.to_csv(OUT / "volve_daily_all_flagged.csv", index=False)
    model_cols = [
        "date", "well", "dhp", "dht", "whp", "wht", "choke", "dp_choke", "annulus", "hours",
        "oil_rate", "water_rate", "gas_rate", "liquid_rate", "wct", "gor", "wor", "glr", "gor_common_ratio",
        "cum_oil", "cum_water", "cum_gas", "days_on_production",
        "pr_last_shutin_bar", "days_since_pr", "drawdown_bar", "pi_liquid",
        "field_wi_total", "field_wi_total_sum_30d", "field_wi_total_sum_90d", "field_wi_total_sum_180d",
        "field_cum_wi", "field_cum_voidage_surface", "field_vrr_surface_90d",
        "td_md_m", "td_tvd_m", "td_tvd_over_md", "rho_liquid_gcc", "hydro_grad_bar_per_km", "hydro_proxy_td_bar",
        "norne_vlp_bhp", "dp_tubing_calc",
    ]
    model_ready = days[days["bhp_target_ok"]][model_cols]
    model_ready.to_csv(OUT / "volve_bhp_model_ready.csv", index=False)
    fd.to_csv(OUT / "volve_field_daily.csv", index=False)
    readings.to_csv(OUT / "volve_shut_in_pressure.csv", index=False)
    wells_static.to_csv(OUT / "volve_wells_static.csv", index=False)
    build_trajectories().to_csv(OUT / "volve_trajectories_md_tvd.csv", index=False)

    # Cleaning report: what each filter keeps, per well
    prod = days[days["role"].eq("producer") & days["has_row"]]
    report = prod.groupby(["well", "bhp_status"]).size().unstack(fill_value=0)
    report["theo_kept"] = prod.groupby("well")["theo_target_ok"].sum()
    report["clean_kept"] = prod.groupby("well")["bhp_target_ok"].sum()
    report["theo_kept_but_not_clean"] = prod[prod["theo_target_ok"] & ~prod["bhp_target_ok"]].groupby("well").size()
    report = report.fillna(0).astype(int)
    report.to_csv(OUT / "cleaning_report_by_well.csv")
    print(report.T.to_string())

    print("Drop-in workbook for volve_app_Theo…")
    write_theo_dropin(days, OUT / "oilwell_production_data_clean.xlsx")

    print("Sodir, Norne VFP, 3W…")
    for name, df in build_sodir_volve().items():
        df.to_csv(OUT / f"{name}.csv", index=False)
    vfp.to_csv(OUT / "norne_vfp_producers_long.csv", index=False)
    print(f"Norne VFP: {len(vfp):,} rows, wells {sorted(vfp['well'].unique())}")
    w3_summary, w3 = build_3w()
    w3_summary.to_csv(OUT / "3w_instances_summary.csv", index=False)
    w3.to_csv(OUT / "3w_pdg_tpt_1min.csv", index=False)
    print(f"3W: {int(w3_summary['usable_for_bhp'].sum())}/{len(w3_summary)} usable instances, {len(w3):,} 1-min rows")
    print("Done ->", OUT)


if __name__ == "__main__":
    main()
