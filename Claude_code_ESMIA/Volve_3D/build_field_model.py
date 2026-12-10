"""Build the Volve 3D field model (data + standalone HTML viewer).

Everything is computed from data we have locally:
  REAL         well trajectories (build_trajectories.py, from the Tunkiel real-time logs), logs along
               the wells (GR, resistivity, density, drilling parameters), geomechanics of notebook 01,
               production volumes (Nodal_Analysis/volve_app_Theo/oilwell_production_data.xlsx)
  DIGITISED    Top Heimdal Fm depth map (Statoil 1993, Sleipner Øst area, main_illustration/presentation_images/Image_3Dvolve/volve_map.png):
               colour -> depth with the map's own colour bar, georeferenced with its UTM ticks
  INTERPRETED  formation tops picked on GR / resistivity in the 4 deep wells (table PICKS below)
  MODELLED     Top chalk and Top Hugin = Top Heimdal (tied to the wells) + isochores interpolated
               between the well picks
  APPROXIMATE  wellhead position (Volve discovery well 15/9-19 SR on the map), RKB 55 m, water 80 m

Outputs
  Claude_code_ESMIA/Volve_3D/volve_field_3d.html    standalone viewer (Three.js from CDN, data inline)
  database_drilling/processed/volve_field_model.json the same data, for reuse

Run from Claude_code_ESMIA (after build_trajectories.py and notebook 01):
    .venv/bin/python Volve_3D/build_field_model.py
"""
import base64
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.colors import rgb_to_hsv
from PIL import Image
from scipy import ndimage as ndi
from scipy.interpolate import RBFInterpolator

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
ROOT = CODE.parent
PROC = ROOT / 'database_drilling' / 'processed'
RAW = ROOT / 'database_drilling' / 'Volve_realtime_depth_Tunkiel'
MAP_IMG = ROOT / 'main_illustration' / 'presentation_images' / 'Image_3Dvolve' / 'volve_map.png'
PROD_XLSX = CODE / 'Nodal_Analysis' / 'Volve_Final' / 'data' / 'oilwell_production_data.xlsx'
TEMPLATE = HERE / 'viewer_template.html'
OUT_HTML = HERE / 'volve_field_3d.html'
OUT_JSON = PROC / 'volve_field_model.json'

# ---------------------------------------------------------------- assumptions (replace with Sodir values)
KB = 55.0            # rig floor (RKB) above mean sea level, m  -- assumed
WATER_DEPTH = 80.0   # m -- Volve, approximate
STEP = 5.0           # m MD between samples along the wells

# ---------------------------------------------------------------- map georeference (pixels of volve_map.png)
# x: 432000 E at px 280, 438000 E at px 566 ; y: 6480000 N at px 426, 6468000 N at px 993
SE, SN = 6000 / (566 - 280), 12000 / (993 - 426)
px2E = lambda x: 432000 + (x - 280) * SE
px2N = lambda y: 6480000 - (y - 426) * SN
E2px = lambda e: 280 + (e - 432000) / SE
N2px = lambda n: 426 - (n - 6480000) / SN
MAP_BOX = (238, 252, 789, 1242)             # x0, y0, x1, y1 of the coloured map area
CBAR = dict(x0=812, x1=852, y0=1025, y1=1201, n=31, top=2255.0, step=10.0)  # bin centres 2255..2555

# Wellhead = Volve discovery well 15/9-19 SR symbol on the map (approximate F-template position)
WELLHEAD = (round(px2E(435.5)), round(px2N(500)))

LANDMARKS = [  # symbols read on the map (px), for context
    ('15/9-19 SR (Volve discovery)', 435.5, 500, 'well'),
    ('15/9-17', 588.7, 480, 'well'), ('C template', 542.5, 526, 'facility'),
    ('15/9-11', 443.3, 710, 'well'), ('15/9-D-1 H', 465, 736.7, 'well'),
    ('D template', 501.7, 725, 'facility'), ('15/9-D-3 H', 525, 738.3, 'well'),
    ('15/9-16', 396, 870, 'well'), ('15/9-13', 548.3, 851.7, 'well'),
    ('Sleipner A', 480, 886.7, 'facility'), ('15/9-9', 426.7, 993.3, 'well'),
]

# ---------------------------------------------------------------- formation picks (MD m, RKB)
# Picked on the 10 m median GR / deep resistivity of the real-time logs:
#   Top Heimdal   GR drops from shale (>65 API) to sand (<45 API) around 2450-2500 m TVD
#   Top chalk     GR falls below ~15 API (Shetland Gp chalk)
#   Top Draupne   GR rises above ~90 API ("hot" shale) below the chalk
#   Top Hugin     first sand (GR < 45 API) below the hot shale; resistivity tells oil vs water
PICKS = {
    'F-14':  {'Top Heimdal': 2470, 'Top chalk': 2715, 'Top Draupne': 2975, 'Top Hugin': 3000},
    'F-15':  {'Top Heimdal': 2610, 'Top chalk': 2820, 'Top Draupne': 3775, 'Top Hugin': 3805},
    'F-15S': {'Top Heimdal': 2675, 'Top chalk': 2990, 'Top Draupne': 3825, 'Top Hugin': 3940},
    'F-5':   {'Top chalk': 2900, 'Top Draupne': 3300, 'Top Hugin': 3425},
}
PICK_NOTES = {('F-14', 'Top chalk'): 'log gap above: top between 2560 and 2715 m MD',
              ('F-5', 'Top chalk'): 'logs start at 2850 m MD: uncertain'}
HUGIN_FLUID = {'F-14': 'oil (deep resistivity 50-1000 ohm.m)', 'F-5': 'oil (50-110 ohm.m)',
               'F-15': 'water (< 1 ohm.m)', 'F-15S': 'water (< 1 ohm.m)'}
UNITS = ['Overburden (Nordland-Hordaland-Rogaland shales)', 'Heimdal / Lista (Rogaland Gp)',
         'Shetland chalk / Cromer Knoll', 'Viking Gp shales (Draupne, Heather)', 'Hugin Fm reservoir']

RES_COLS = ['ARC Phase Shift Resistivity 40 inch at 2 MHz ohm.m',
            'IMP/ARC Phase-Shift Resistivity 40-in. at 2 MHz ohm.m',
            'ARC Attenuation Resistivity 40 inch at 2 MHz ohm.m',
            'IMP/ARC Attenuation Resistivity 40-in. at 2 MHz ohm.m',
            'IMP/ARC Phase-Shift Resistivity 28-in. at 2 MHz ohm.m']
RAW_FILES = {
    'F-5': 'Norway-StatoilHydro-15_9-F-5 depth.csv', 'F-7': 'Norway-Statoil-15_9-F-7 depth.csv',
    'F-9': 'Norway-StatoilHydro-15_9-F-9 depth.csv', 'F-9 A': 'Norway-NA-15_9-F-9 A depth.csv',
    'F-14': 'Norway-StatoilHydro-15_9-F-14 depth.csv', 'F-15': 'Norway-StatoilHydro-15_9-F-15 depth.csv',
    'F-15S': 'Norway-StatoilHydro-15_9-F-15S depth.csv'}
PROPS = ['GR', 'RES', 'RHOB', 'DTC', 'ROP', 'WOB', 'RPM', 'TORQUE', 'ECD', 'MUD_USED', 'MW_LOW',
         'MW_HIGH', 'PP_SG', 'FG_SG', 'UCS', 'MSE', 'EFFICIENCY', 'INC']
STATUS_CODES = {'No data': 0, 'Safe': 1, 'Caution': 2, 'Unsafe': 3}
SOURCE_CODES = {'wellhead': 0, 'tvd-derived': 0, 'survey': 1, 'interpolated': 2, 'reconstructed': 3}


# ================================================================ 1. digitise Top Heimdal
def _hue(rgb):
    h = rgb_to_hsv(rgb)[..., 0] * 360
    return np.where(h > 290, h - 360, h)          # magenta wraps to negative: hue grows with depth


def digitise_heimdal():
    a = np.asarray(Image.open(MAP_IMG).convert('RGB')).astype(float) / 255
    c = CBAR
    h = (c['y1'] - c['y0']) / c['n']
    ref = np.array([np.median(a[int(c['y0'] + (k + .5) * h - 1):int(c['y0'] + (k + .5) * h + 2),
                              c['x0']:c['x1']].reshape(-1, 3), 0) for k in range(c['n'])])
    depth = c['top'] + c['step'] * np.arange(c['n'])
    keep = depth <= 2505                           # hue is monotonic down to the navy bins
    ref_h = np.maximum.accumulate(_hue(ref)[keep])
    x0, y0, x1, y1 = MAP_BOX
    m = a[y0:y1, x0:x1]
    hsv = rgb_to_hsv(m)
    H, S, V = _hue(m), hsv[..., 1], hsv[..., 2]
    lines = ndi.binary_dilation((S < 0.22) | (V < 0.28), iterations=1)   # contours, text, symbols
    d = np.interp(H, ref_h, depth[keep])
    navy = H > 236
    d[navy] = np.interp(V[navy], [0.28, 0.36, 0.42], [2525, 2510, 2495])  # darker navy = deeper
    idx = ndi.distance_transform_edt(lines, return_distances=False, return_indices=True)
    d = d[idx[0], idx[1]]
    d = ndi.gaussian_filter(ndi.median_filter(d, 11), 2.5)
    return d, (x0, y0)


def sample_px(arr, origin, E, N):
    """Bilinear sample of a pixel grid at UTM coordinates."""
    x0, y0 = origin
    return ndi.map_coordinates(arr, [N2px(N) - y0, E2px(E) - x0], order=1, mode='nearest')


# ================================================================ 2. wells
def load_wells():
    traj = pd.read_csv(PROC / 'volve_trajectories.csv')
    geo = pd.read_csv(PROC / 'volve_geomechanics_1m.csv')
    wells = {}
    for w, t in traj.groupby('well', sort=False):
        md = np.arange(0, t['MD'].max() + 0.1, STEP)
        s = pd.DataFrame({'MD': md})
        for c in ['N', 'E', 'TVD', 'INC']:
            s[c] = np.interp(md, t['MD'], t[c])
        src = t.set_index('MD')['SOURCE'].reindex(md, method='nearest')
        s['SOURCE'] = src.map(SOURCE_CODES).fillna(2).astype(int).to_numpy()
        g = geo[geo['well'] == w].copy()
        g['B'] = (g['MD'] / STEP).round() * STEP
        num = g.groupby('B')[[p for p in PROPS if p in g.columns and p != 'INC']].median()
        stat = g.groupby('B')['STATUS'].agg(lambda x: x.map(STATUS_CODES).max())
        risk = g.groupby('B')['RISK'].agg(lambda x: x.dropna().iloc[0] if x.notna().any() else '')
        s = s.join(num, on='MD').join(stat.rename('STATUS'), on='MD').join(risk.rename('RISK'), on='MD')
        raw = pd.read_csv(RAW / RAW_FILES[w], low_memory=False)
        rc = [c for c in RES_COLS if c in raw.columns]
        if rc:
            r = pd.DataFrame({'MD': raw['Measured Depth m'], 'RES': raw[rc].bfill(axis=1).iloc[:, 0]})
            r = r[(r['RES'] > 0.05) & (r['RES'] < 2000)]
            r['B'] = (r['MD'] / STEP).round() * STEP
            s = s.join(r.groupby('B')['RES'].median(), on='MD')
        else:
            s['RES'] = np.nan
        s['STATUS'] = s['STATUS'].fillna(0).astype(int)
        s['RISK'] = s['RISK'].fillna('')
        s['E_UTM'] = WELLHEAD[0] + s['E']
        s['N_UTM'] = WELLHEAD[1] + s['N']
        s['TVDSS'] = s['TVD'] - KB
        # interpreted unit along the well (from the picks)
        unit = np.zeros(len(s), int)
        p = PICKS.get(w, {})
        for k, top in enumerate(['Top Heimdal', 'Top chalk', 'Top Draupne', 'Top Hugin'], start=1):
            if top in p:
                unit[s['MD'] >= p[top]] = k
            elif k == 1 and 'Top chalk' in p:      # F-5: Heimdal not logged
                pass
        s['UNIT'] = unit
        wells[w] = s
    return wells


def pick_table(wells):
    rows = []
    for w, p in PICKS.items():
        s = wells[w]
        for top, md in p.items():
            rows.append({'well': w, 'top': top, 'MD': md,
                         'TVD': float(np.interp(md, s['MD'], s['TVD'])),
                         'E': float(np.interp(md, s['MD'], s['E_UTM'])),
                         'N': float(np.interp(md, s['MD'], s['N_UTM'])),
                         'note': PICK_NOTES.get((w, top), '')})
    df = pd.DataFrame(rows)
    df['TVDSS'] = df['TVD'] - KB
    return df


# ================================================================ 3. surfaces
def kernel_interp(xy_data, values, X, Y, length, prior):
    """Exact Gaussian-RBF interpolation of (values - prior): honours every data point and relaxes to
    `prior` at a few `length` away from the wells (no wild extrapolation)."""
    xy = np.asarray(xy_data, float)
    v = np.asarray(values, float) - prior
    rbf = RBFInterpolator(xy, v, kernel='gaussian', epsilon=1 / length, smoothing=1e-6)
    return prior + rbf(np.c_[X.ravel(), Y.ravel()]).reshape(X.shape)


def build_surfaces(picks):
    dpx, origin = digitise_heimdal()
    # regional grid (whole map) and Volve grid (around the wells)
    reg_E = np.arange(431300, 442600, 150.0)
    reg_N = np.arange(6463200, 6483600, 150.0)
    loc_E = np.arange(WELLHEAD[0] - 3000, WELLHEAD[0] + 3001, 50.0)
    loc_N = np.arange(WELLHEAD[1] - 3000, WELLHEAD[1] + 2501, 50.0)

    hp = picks[picks['top'] == 'Top Heimdal']
    raw_at_picks = sample_px(dpx, origin, hp['E'].to_numpy(), hp['N'].to_numpy())
    resid = hp['TVDSS'].to_numpy() - raw_at_picks
    print('Top Heimdal: well pick - digitised map (m):',
          dict(zip(hp['well'], resid.round(1))), f'mean {resid.mean():+.1f}')

    def heimdal(E, N):
        EE, NN = np.meshgrid(E, N)
        z = sample_px(dpx, origin, EE.ravel(), NN.ravel()).reshape(EE.shape)
        corr = kernel_interp(hp[['E', 'N']].to_numpy(), resid, EE, NN, length=1500, prior=0.0)
        return EE, NN, z + corr

    out = {}
    EE, NN, zr = heimdal(reg_E, reg_N)
    out['heimdal'] = grid_dict(reg_E, reg_N, zr)
    EE, NN, zl = heimdal(loc_E, loc_N)
    check = sample_grid(loc_E, loc_N, zl, hp['E'], hp['N']) - hp['TVDSS'].to_numpy()
    print('  after well tie, surface - pick (m):', dict(zip(hp['well'], np.round(check, 1))))

    for top, key in [('Top chalk', 'chalk'), ('Top Hugin', 'hugin')]:
        tp = picks[picks['top'] == top]
        base = sample_grid(loc_E, loc_N, zl, tp['E'], tp['N'])
        iso = tp['TVDSS'].to_numpy() - base
        z = zl + kernel_interp(tp[['E', 'N']].to_numpy(), iso, EE, NN, length=900, prior=iso.mean())
        chk = sample_grid(loc_E, loc_N, z, tp['E'], tp['N']) - tp['TVDSS'].to_numpy()
        print(f'{top}: isochore from Top Heimdal (m)', dict(zip(tp['well'], iso.round(0))),
              '| surface - pick (m)', dict(zip(tp['well'], np.round(chk, 1))))
        out[key] = grid_dict(loc_E, loc_N, z)
    return out


def sample_grid(E, N, Z, pe, pn):
    return ndi.map_coordinates(Z, [(np.asarray(pn) - N[0]) / (N[1] - N[0]),
                                   (np.asarray(pe) - E[0]) / (E[1] - E[0])], order=1, mode='nearest')


def grid_dict(E, N, Z):
    """Local coordinates (m from the wellhead), row-major from south to north."""
    return {'x0': float(E[0] - WELLHEAD[0]), 'y0': float(N[0] - WELLHEAD[1]),
            'dx': float(E[1] - E[0]), 'dy': float(N[1] - N[0]), 'nx': len(E), 'ny': len(N),
            'z': np.round(Z, 1).ravel().tolist()}


def map_texture():
    """The original map image (map area only), as JPEG, with its local-coordinate footprint."""
    x0, y0, x1, y1 = MAP_BOX
    im = Image.open(MAP_IMG).convert('RGB').crop((x0, y0, x1, y1))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=82)
    return {'jpg': base64.b64encode(buf.getvalue()).decode(),
            'west': px2E(x0) - WELLHEAD[0], 'east': px2E(x1) - WELLHEAD[0],
            'north': px2N(y0) - WELLHEAD[1], 'south': px2N(y1) - WELLHEAD[1]}


# ================================================================ 4. production
def production():
    try:
        d = pd.read_excel(PROD_XLSX, sheet_name='Daily Production Data', engine='openpyxl')
    except Exception as e:  # openpyxl missing or file moved: the viewer still works without it
        print('production skipped:', e)
        return []
    for c in ['BORE_OIL_VOL', 'BORE_GAS_VOL', 'BORE_WAT_VOL', 'BORE_WI_VOL']:
        d[c] = pd.to_numeric(d[c], errors='coerce')
    out = []
    for name, g in d.groupby('NPD_WELL_BORE_NAME'):
        prod = g[g['BORE_OIL_VOL'] > 0]
        out.append({'bore': name, 'well': name.replace('15/9-', '').strip(),
                    'code': g['WELL_BORE_CODE'].iloc[0],
                    'oil_sm3': round(float(g['BORE_OIL_VOL'].sum())),
                    'gas_sm3': round(float(g['BORE_GAS_VOL'].sum())),
                    'water_sm3': round(float(g['BORE_WAT_VOL'].sum())),
                    'wi_sm3': round(float(g['BORE_WI_VOL'].sum())),
                    'start': str(prod['DATEPRD'].min().date()) if len(prod) else '',
                    'end': str(prod['DATEPRD'].max().date()) if len(prod) else ''})
    return out


# ================================================================ 5. assemble
def clean(v, nd=2):
    return [None if (x is None or (isinstance(x, float) and not np.isfinite(x))) else round(float(x), nd)
            for x in v]


def main():
    wells = load_wells()
    picks = pick_table(wells)
    surfaces = build_surfaces(picks)
    prod = production()

    wl = []
    for w, s in wells.items():
        wl.append({'name': w, 'md': clean(s['MD'], 1),
                   'x': clean(s['E'], 1), 'y': clean(s['N'], 1), 'z': clean(s['TVDSS'], 1),
                   'tvd': clean(s['TVD'], 1),
                   'props': {p: clean(s[p], 3 if p in ('RHOB', 'ECD', 'MUD_USED', 'MW_LOW', 'MW_HIGH',
                                                         'PP_SG', 'FG_SG') else 1) for p in PROPS},
                   'status': s['STATUS'].tolist(), 'risk': s['RISK'].tolist(),
                   'source': s['SOURCE'].tolist(), 'unit': s['UNIT'].tolist(),
                   'hugin_fluid': HUGIN_FLUID.get(w, '')})

    model = {
        'meta': {'wellhead_utm': WELLHEAD, 'kb': KB, 'water_depth': WATER_DEPTH, 'step': STEP,
                 'units': UNITS, 'status_codes': STATUS_CODES,
                 'source_names': ['logged TVD / survey', 'MWD survey', 'interpolated',
                                  'reconstructed (no data)']},
        'wells': wl,
        'picks': [{'well': r.well, 'top': r.top, 'md': r.MD, 'tvdss': round(r.TVDSS, 1),
                   'x': round(r.E - WELLHEAD[0], 1), 'y': round(r.N - WELLHEAD[1], 1), 'note': r.note}
                  for r in picks.itertuples()],
        'surfaces': surfaces,
        'texture': map_texture(),
        'landmarks': [{'name': n, 'x': round(px2E(x) - WELLHEAD[0]), 'y': round(px2N(y) - WELLHEAD[1]),
                       'kind': k} for n, x, y, k in LANDMARKS],
        'production': prod,
    }
    OUT_JSON.write_text(json.dumps(model, separators=(',', ':')))
    html = TEMPLATE.read_text(encoding='utf-8').replace('/*__MODEL__*/null', json.dumps(model, separators=(',', ':')))
    OUT_HTML.write_text(html, encoding='utf-8')
    print(f'wellhead (approx.) UTM31 E {WELLHEAD[0]} N {WELLHEAD[1]}')
    print(picks[['well', 'top', 'MD', 'TVD', 'TVDSS']].round(0).to_string(index=False))
    print(f'-> {OUT_HTML.relative_to(ROOT)} ({OUT_HTML.stat().st_size / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
