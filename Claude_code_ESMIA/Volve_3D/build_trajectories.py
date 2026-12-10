"""Build 3D well trajectories for the Volve wells from the real-time depth logs (Tunkiel dataset).

Inputs : database_drilling/Volve_realtime_depth_Tunkiel/*.csv  (raw, read only)
Output : database_drilling/processed/volve_trajectories.csv
         one row every 10 m MD: well, MD, TVD, N, E (m, relative to the wellhead), INC, AZI, SOURCE

The real-time logs carry noisy, patchy MWD inclination/azimuth and a recorded TVD.
Per 10 m bin:
  - inclination = derived from the slope of the recorded rig TVD (cos(inc) = dTVD/dMD) where it
    exists (it comes from the definitive surveys, so it is cleaner than the real-time MWD); elsewhere
    the median MWD (or gyro/CRS) inclination; remaining gaps are interpolated.
  - azimuth     = circular mean of MWD azimuth; gaps interpolated (unwrapped angles).
  - above the first measurement (logs that start deep, e.g. F-5 at 2825 m MD): vertical down to a
    kick-off point, then a straight tangent at the first measured inclination, sized so that the
    TVD matches the first recorded TVD. Flagged SOURCE = 'reconstructed'.
Then the minimum curvature method gives N, E, TVD.

Run from Claude_code_ESMIA:  .venv/bin/python Volve_3D/build_trajectories.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / 'database_drilling' / 'Volve_realtime_depth_Tunkiel'
OUT = ROOT / 'database_drilling' / 'processed' / 'volve_trajectories.csv'
STEP = 10.0  # m MD

FILES = {
    'F-5': 'Norway-StatoilHydro-15_9-F-5 depth.csv',
    'F-7': 'Norway-Statoil-15_9-F-7 depth.csv',
    'F-9': 'Norway-StatoilHydro-15_9-F-9 depth.csv',
    'F-9 A': 'Norway-NA-15_9-F-9 A depth.csv',
    'F-14': 'Norway-StatoilHydro-15_9-F-14 depth.csv',
    'F-15': 'Norway-StatoilHydro-15_9-F-15 depth.csv',
    'F-15S': 'Norway-StatoilHydro-15_9-F-15S depth.csv',
}
MD_COL, TVD_COL = 'Measured Depth m', 'Hole Depth (TVD) m'
INC_COLS = ['MWD Continuous Inclination dega', 'Gyro Continuous Inclination dega',
            'CRS Continuous Inclination dega']
AZI_COLS = ['MWD Continuous Azimuth dega', 'CRS Continuous Azimuth dega']


def first_available(df, cols):
    """Row-wise first non-null value among the columns that exist."""
    cols = [c for c in cols if c in df.columns]
    return df[cols].bfill(axis=1).iloc[:, 0] if cols else pd.Series(np.nan, index=df.index)


def circ_mean(a):
    a = np.radians(a.dropna())
    return np.nan if a.empty else np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) % 360


def min_curvature(md, inc, azi):
    i, a = np.radians(inc), np.radians(azi)
    dmd = np.diff(md)
    cos_dl = (np.cos(i[1:] - i[:-1]) - np.sin(i[:-1]) * np.sin(i[1:]) * (1 - np.cos(a[1:] - a[:-1])))
    dl = np.arccos(np.clip(cos_dl, -1, 1))
    rf = np.where(dl > 1e-9, 2 / np.where(dl > 1e-9, dl, 1) * np.tan(dl / 2), 1.0)
    dn = dmd / 2 * (np.sin(i[:-1]) * np.cos(a[:-1]) + np.sin(i[1:]) * np.cos(a[1:])) * rf
    de = dmd / 2 * (np.sin(i[:-1]) * np.sin(a[:-1]) + np.sin(i[1:]) * np.sin(a[1:])) * rf
    dv = dmd / 2 * (np.cos(i[:-1]) + np.cos(i[1:])) * rf
    z = lambda d: np.concatenate([[0.0], np.cumsum(d)])
    return z(dn), z(de), z(dv)


def build_well(well, path):
    raw = pd.read_csv(path, low_memory=False)
    d = pd.DataFrame({'MD': raw[MD_COL], 'TVD_REC': raw.get(TVD_COL),
                      'INC': first_available(raw, INC_COLS), 'AZI': first_available(raw, AZI_COLS)})
    d = d[d['MD'].notna()]
    d.loc[(d['INC'] < 0) | (d['INC'] > 95), 'INC'] = np.nan          # spikes (>95 deg) in raw MWD
    d.loc[(d['AZI'] < 0) | (d['AZI'] > 360), 'AZI'] = np.nan
    d['BIN'] = (d['MD'] / STEP).round() * STEP

    g = d.groupby('BIN').agg(INC=('INC', 'median'), TVD_REC=('TVD_REC', 'median'))
    g['AZI'] = d.groupby('BIN')['AZI'].apply(circ_mean)
    t = pd.DataFrame(index=np.arange(0, g.index.max() + STEP, STEP)).join(g)
    t.index.name = 'MD'
    t['SOURCE'] = np.where(t['INC'].notna(), 'survey', None)
    t.loc[0, ['INC', 'TVD_REC', 'SOURCE']] = [0.0, 0.0, 'wellhead']

    # inclination from the recorded TVD where the MWD has nothing
    tvd = t['TVD_REC'].where(t['TVD_REC'] <= t.index.to_series() + 1)  # TVD can't exceed MD
    tvd_i = tvd.interpolate(limit_area='inside')
    slope = tvd_i.diff().rolling(5, center=True, min_periods=2).mean() / STEP
    inc_tvd = np.degrees(np.arccos(slope.clip(0, 1)))
    use = inc_tvd.notna() & tvd.notna()      # rig TVD (definitive surveys) beats noisy real-time MWD
    t.loc[use, 'INC'] = inc_tvd[use]
    t.loc[use, 'SOURCE'] = 'tvd-derived'

    # top section with no data at all: vertical + tangent matching the first recorded TVD
    # (a few isolated shallow points before a >300 m gap are spurious, e.g. F-15S: dropped)
    known = t.index[t['INC'].notna() & (t.index > 0)]
    gaps = np.flatnonzero(np.diff(known) > 300)
    if len(gaps) and known[gaps[0]] < 300:
        t.loc[STEP:known[gaps[0]], ['INC', 'TVD_REC', 'SOURCE']] = [np.nan, np.nan, None]
        known = known[gaps[0] + 1:]
    md0 = known.min()
    if t.loc[STEP:md0 - STEP, 'SOURCE'].isna().all() and md0 > 200:
        inc0 = t.loc[known[:10], 'INC'].median()
        rec = t['TVD_REC'].dropna()
        rec = rec[rec.index >= md0]
        tvd0 = np.interp(md0, rec.index, rec.values) if len(rec) > 1 else md0
        tvd0 = tvd0 - (rec.index[0] - md0) * np.cos(np.radians(inc0)) if len(rec) and rec.index[0] > md0 else tvd0
        L = (md0 - tvd0) / (1 - np.cos(np.radians(inc0))) if inc0 > 3 else 0.0
        kop = np.clip(md0 - L, 0, md0)
        top = t.index < md0
        t.loc[top, 'INC'] = np.where(t.index[top] < kop, 0.0, inc0)
        t.loc[top, 'SOURCE'] = 'reconstructed'

    t['INC'] = t['INC'].interpolate().ffill().rolling(5, center=True, min_periods=1).median()
    t['SOURCE'] = t['SOURCE'].fillna('interpolated')

    az = t['AZI']
    if az.notna().any():
        un = pd.Series(np.degrees(np.unwrap(np.radians(az.dropna()))), index=az.dropna().index)
        az = un.reindex(t.index).interpolate().bfill().ffill()
        az = az.rolling(5, center=True, min_periods=1).median() % 360
    else:
        az = pd.Series(0.0, index=t.index)
    t['AZI'] = az

    md = t.index.to_numpy(float)
    n, e, v = min_curvature(md, t['INC'].to_numpy(), t['AZI'].to_numpy())
    out = pd.DataFrame({'well': well, 'MD': md, 'TVD': v, 'N': n, 'E': e,
                        'INC': t['INC'].to_numpy(), 'AZI': t['AZI'].to_numpy(),
                        'TVD_REC': t['TVD_REC'].to_numpy(), 'SOURCE': t['SOURCE'].to_numpy()})
    err = (out['TVD'] - out['TVD_REC']).abs()
    print(f'{well:6s} MD 0-{md.max():5.0f} m | TVD {v.max():6.0f} m | '
          f'departure {np.hypot(n, e)[-1]:5.0f} m | |TVD - recorded| median {err.median():5.1f} m, '
          f'max {err.max():5.1f} m | sources {out["SOURCE"].value_counts().to_dict()}')
    return out.drop(columns='TVD_REC')


if __name__ == '__main__':
    traj = pd.concat([build_well(w, RAW / f) for w, f in FILES.items()], ignore_index=True)
    traj.round(2).to_csv(OUT, index=False)
    print(f'-> {OUT.relative_to(ROOT)} ({len(traj)} rows)')
