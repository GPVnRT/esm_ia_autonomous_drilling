# Data that would make the 3D field model more exact

The model ([volve_field_3d.html](volve_field_3d.html), built by [build_field_model.py](build_field_model.py)) already uses everything we have locally. What is still approximate, and what would fix it:

| Model part now | Status | What would make it exact |
|---|---|---|
| Well paths | Real, rebuilt from the real-time logs (TVD within ~10 m). Top-hole sections of F-5, F-15, F-15S, F-9 A have no data: vertical + straight guess (red in "Trajectory data source") | Definitive deviation surveys |
| Wellhead position | Approximate: placed at the 15/9-19 SR symbol on the Statoil map | Sodir coordinates |
| RKB (rig floor) | Assumed 55 m above sea level | Sodir "Kelly bushing elevation" |
| Top Heimdal | Digitised from the 1993 Statoil map (±20–30 m). Matches our GR picks within 1–9 m | Real horizon export |
| Top chalk, Top Hugin | Modelled: Top Heimdal + thickness interpolated between our 4 well picks | Real horizons + official well tops |
| Faults | None | Fault export |

Put the files you find in `database_drilling/volve_geology/`: raw data, git-ignored, kept as downloaded.

## 1. Sodir FactPages (public, no account): best value for the effort
`factpages.sodir.no` → Wellbore → Development → search `15/9-F-14` (and `F-5`, `F-15`, `F-15 S`, `F-7`, `F-9`, `F-9 A`).
The pages are built with JavaScript, so open them in a browser; I can't fetch them automatically. Copy, for each wellbore:
- **NS UTM [m], EW UTM [m], UTM zone, datum**: replaces the approximate wellhead
- **Kelly bushing elevation [m], water depth [m]**: replaces RKB 55 m / water 80 m
- **Lithostratigraphy table** (unit, top depth MD): official tops to check our GR picks (Heimdal, Shetland, Draupne, Hugin…)

A copy-paste into a text file or a screenshot is enough. NPD IDs we already know: F-14 = 5351, F-5 = 5769, F-15 D = 7289, F-12 = 5599, F-11 = 7078, F-4 = 5693, F-1 C = 7405.

## 2. Equinor Volve Data Village (free registration, licence to accept)
"Volve data sharing" on equinor.com → Azure blob storage. Download folder by folder; folder names below are approximate:

| What | Where | Size |
|---|---|---|
| Horizons: Top Hugin, Top Shetland, Top Heimdal… (IRAP ASCII, ZMAP+, CPS-3 or XYZ) | `Geophysical_Interpretations/` → surfaces / horizons | MB |
| Faults (sticks, polygons or surfaces) | same folder → faults | MB |
| Well picks / tops for all wells | `Geophysical_Interpretations/` or `Well_logs/` | KB |
| Definitive deviation surveys (EDM.XML) | `Well_technical_data/` | 100s MB |
| Eclipse model: `*.EGRID`, `*.INIT` (+ `*.UNRST`) | `Reservoir_Model/` | 100s MB – few GB |

**Don't download** the seismic cubes: tens of GB, and the horizons/faults above are their interpreted result.

## What changes when the data arrives
- Sodir coordinates + KB: two constants at the top of `build_field_model.py` (`WELLHEAD`, `KB`).
- Official tops: replace the `PICKS` table; surfaces re-tie automatically.
- Horizons/faults: read with `xtgeo` (dev env), replace the modelled surfaces, add fault planes.
- Surveys: `build_trajectories.py` reads them instead of the real-time logs; the red "reconstructed" sections disappear.
- Eclipse grid: reservoir cells in 3D (porosity, pressure, saturation over time), also useful for the nodal analysis.
