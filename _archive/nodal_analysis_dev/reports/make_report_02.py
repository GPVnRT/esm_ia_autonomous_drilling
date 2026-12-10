"""Turn the executed notebook 02 into one self-contained HTML page: every plot + key tables, with short captions.

Run from Claude_code_ESMIA/Nodal_Analysis (after running the notebook):
    .venv/bin/python reports/make_report_02.py
Output: reports/02_clean_dataset_and_correlations.html
"""

import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
NB = HERE.parent / "02_clean_dataset_and_correlations.ipynb"
OUT = HERE / "02_clean_dataset_and_correlations.html"

# (section, [(code-cell marker, title, what it shows, takeaway, outputs to keep: "img", "html" or both)])
SECTIONS = [
    ("1 · Cleaning: which BHP readings can we trust?", [
        ('report = pd.read_csv(DATA / "cleaning_report_by_well.csv"', "Cleaning report per well",
         "Number of producer-days in each status. <b>ok</b> = usable as a BHP target.",
         "5,261 clean days. Theo's filter keeps 96 days we reject.", ["html"]),
        ("ORDER = [", "Status of each producer-day",
         "Left: count per status. Right: when each status happens over time.",
         "F-12's gauge failed in Oct 2010 (red): 1,705 producing days without BHP, the gap a virtual gauge must fill.", ["img"]),
        ('diff = prod[prod["theo_target_ok"]', "What Theo's filter wrongly keeps",
         "Grey = all readings, green = clean targets, crosses = days Theo keeps but we reject.",
         "The orange crosses (gauge partial outage) are fake drops of up to 150 bar: wrong 'truth' for the model.", ["img"]),
    ]),
    ("2 · The data over time", [
        ("fig, axs = plt.subplots(5, 1, figsize=(14, 15)", "Five producers, full producing days",
         "BHP (circles = shut-in reservoir pressure), WHP, BHP − WHP, liquid rate, water cut.",
         "As water cut rises, BHP − WHP rises: a heavier column in the tubing.", ["img"]),
        ('cols = {"dhp": "BHP (bar)"', "Distributions per well",
         "Histograms of the main variables on clean days.",
         "Each well lives in its own range: the 'well' identity matters a lot to a model.", ["img"]),
    ]),
    ("3 · Correlations", [
        ('FEATS = ["dhp"', "Correlation matrices (all wells pooled)",
         "Pearson (linear) and Spearman (rank). Red = positive, blue = negative.",
         "Oil rate and gas rate correlate at 1.00: gas is allocated from oil, not measured.", ["img"]),
        ('targets = {"dhp": "BHP"', "Correlation with BHP and with BHP − WHP, per well",
         "Spearman correlation of each feature, inside each well.",
         "BHP − WHP (the tubing / VLP part) is driven by water cut: 0.66–0.98 in every well.", ["img"]),
        ("# Ranking: strongest monotonic links", "Ranking of features",
         "Median correlation with BHP inside the wells, and pooled.",
         "Best single predictor: the Norne VLP feature (0.79), then water cut (0.54). WHP alone is weak (0.20).", ["html"]),
    ]),
    ("4 · Physics check — VLP: BHP = WHP + hydrostatic head + friction", [
        ("fig, axs = plt.subplots(1, 5, figsize=(19, 4), sharey=True)\nfor ax, w in zip(axs, PRODUCERS):\n    d = model[model[\"well\"] == w]\n    sc = ax.scatter(d[\"whp\"]",
         "BHP against WHP", "Colour = water cut.",
         "For the same WHP, more water gives a higher BHP.", ["img"]),
        ("lo_slope = ", "BHP − WHP against water cut",
         "Black line = fit; blue band = what ρ·g·h predicts for Volve depths and fluids (40–100 bar).",
         "Every well's slope (51–84 bar) falls in the physics band: the data obey the VLP physics.", ["img", "html"]),
        ("    sc = ax.scatter(d[\"liquid_rate\"], d[\"dp_tubing_calc\"]", "BHP − WHP against rate (friction)",
         "Colour = water cut.", "Rate matters less than water cut at Volve's rates.", ["img"]),
        ("share = model.groupby", "GOR: measured or allocated?",
         "Left: daily GOR (black = months where one field-wide GOR was booked). Right: GOR's link with BHP − WHP in each regime.",
         "GOR is often booked, not measured: treat it with care (blanking it helps the model).", ["img"]),
    ]),
    ("5 · The IPR side — reservoir pressure and productivity", [
        ("fig, axs = plt.subplots(1, 2, figsize=(16, 4.5))", "Reservoir pressure and productivity index",
         "Left: shut-in pressure (≈ reservoir pressure) vs cumulative voidage. Right: PI = rate / (Pr − BHP).",
         "Injection kept the reservoir pressure up (≈ 290–305 bar from 2010).", ["img"]),
        ("    sc = ax.scatter(d[\"liquid_rate\"], d[\"dhp\"], c=d[\"date\"].dt.year", "IPR view: BHP against rate",
         "Colour = year; grey band = range of reservoir pressure.",
         "Each year gives a different IPR as reservoir pressure, water cut and PI change.", ["img"]),
    ]),
    ("6 · Water injection → water production", [
        ('f = fd.set_index("date")', "Injection, production and water cut over time",
         "Top: injection per injector vs liquid produced. Bottom: field water cut and voidage replacement ratio (VRR).",
         "Injection replaced what was produced (VRR around 1 or above) while water cut climbed to 80 %.", ["img"]),
        ('m = f[["wi_total", "oil", "water"]]', "Does injection drive the water-oil ratio?",
         "Left: correlation of monthly injection with WOR at lags 0–24 months. Right: WOR vs cumulative injection.",
         "Monthly injection barely explains WOR; cumulative injection does (steady rise): use cumulative volumes.", ["img"]),
    ]),
    ("7 · Does the cleaning help? (Theo's model settings)", [
        ("GB_PARAMS = dict(", "Benchmark on the same clean test days",
         "A = Theo's filter · B = clean targets · C = + new features · D = + GOR blanked · E = + Norne VLP feature.",
         "MAE 9.87 → 7.91 bar (−20 %), R² 0.66 → 0.73. Small gaps (< 0.5 bar) are within noise.", ["html"]),
        ("LOWO_FEATS = ", "Leave-one-well-out: a well never seen",
         "Train on 4 wells, test on the 5th.",
         "Fails for every variant (R² < 0 on average): 5 wells are not enough to transfer to a new well without gauge depth and tubing data.", ["html"]),
    ]),
    ("8 · New external data", [
        ('sm = pd.read_csv(DATA / "sodir_volve_field_production_monthly.csv")', "Sodir vs the workbook",
         "Official monthly Volve production (dashed) against the daily workbook summed by month.",
         "They match (oil 10.04 vs 10.17 million Sm³): the workbook can be trusted.", ["img"]),
        ('traj = pd.read_csv(DATA / "volve_trajectories_md_tvd.csv")', "Well trajectories",
         "Measured depth → true vertical depth from the drilling logs; gold band = Hugin reservoir.",
         "Deviated wells: TVD, not MD, sets the hydrostatic head.", ["img"]),
        ('vfp = pd.read_csv(DATA / "norne_vfp_producers_long.csv")', "Norne VLP curves (real Prosper model)",
         "BHP vs rate for a Norne well, changing wellhead pressure, water cut and GOR one at a time.",
         "Textbook VLP shapes: higher THP and more water → higher BHP.", ["img"]),
        ("# Can a VLP learnt on Norne", "Norne VLP vs measured Volve BHP",
         "x = BHP from Norne's curves for Volve's daily conditions, y = measured BHP; dotted line = equality.",
         "Strong correlation (r ≈ 0.85 on 4 wells) with an offset of 25–66 bar (Volve is deeper): good as a feature, not as a prediction.", ["img", "html"]),
        ('pl = w3[w3["event_folder"] == "5_productivity_loss"]', "3W: productivity-loss events (Petrobras real well)",
         "Downhole (blue) and subsea tree (orange) pressure; yellow = transient, red = productivity loss.",
         "A second test case for 'BHP from the top', with events labelled second by second.", ["img"]),
        ("fig, axs = plt.subplots(1, 2, figsize=(15, 4.5))\nfor w, g in w3.groupby", "3W: downhole vs tree pressure by well",
         "Each colour = one well (1-minute data).",
         "Each well has its own relation: same lesson as Volve, the well identity matters.", ["img"]),
    ]),
]

CSS = """
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f6f7f9;color:#1d2330}
header{background:#14365d;color:#fff;padding:28px 40px}
header h1{margin:0 0 6px;font-size:26px} header p{margin:0;opacity:.85}
main{max-width:1250px;margin:0 auto;padding:20px 32px 60px}
h2{margin:40px 0 12px;font-size:21px;color:#14365d;border-bottom:2px solid #14365d;padding-bottom:4px}
.card{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.08);padding:18px 22px;margin:16px 0}
.card h3{margin:0 0 6px;font-size:17px}
.what{margin:0 0 4px;color:#555;font-size:14px}
.take{margin:0 0 12px;font-size:14px;background:#eaf3ea;border-left:4px solid #2e7d32;padding:6px 10px}
.card img{max-width:100%;height:auto;display:block;margin:8px auto}
table.dataframe{border-collapse:collapse;font-size:12px;margin:8px 0;overflow-x:auto;display:block}
table.dataframe th,table.dataframe td{border:1px solid #ddd;padding:3px 7px;text-align:right}
table.dataframe thead th{background:#eef1f5}
.key{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin:18px 0}
.key div{background:#fff;border-radius:10px;padding:14px;box-shadow:0 1px 4px rgba(0,0,0,.08)}
.key b{display:block;font-size:22px;color:#14365d}
footer{font-size:12px;color:#666;max-width:1250px;margin:0 auto;padding:0 32px 30px}
"""

KEY = [
    ("5,261", "clean BHP days to train on (5 producers)"),
    ("−20 %", "model error with clean data + new features (9.87 → 7.91 bar)"),
    ("51–84 bar", "BHP − WHP rise per unit water cut: matches physics"),
    ("r ≈ 0.85", "Norne VLP curves vs measured Volve BHP"),
]


def outputs(cell, kinds):
    parts = []
    for o in cell.get("outputs", []):
        data = o.get("data", {})
        if "img" in kinds and "image/png" in data:
            parts.append(f'<img src="data:image/png;base64,{data["image/png"].strip()}" alt="">')
        elif "html" in kinds and "text/html" in data:
            parts.append("".join(data["text/html"]))
    return "\n".join(parts)


def main():
    cells = [c for c in json.load(open(NB))["cells"] if c["cell_type"] == "code"]
    body = []
    for section, items in SECTIONS:
        body.append(f"<h2>{html.escape(section)}</h2>")
        for marker, title, what, take, kinds in items:
            match = [c for c in cells if marker in "".join(c["source"])]
            if len(match) != 1:
                raise SystemExit(f"{len(match)} notebook cells match {marker[:60]!r} (need exactly 1)")
            body.append(f'<div class="card"><h3>{html.escape(title)}</h3><p class="what">{what}</p>'
                        f'<p class="take"><b>Takeaway:</b> {take}</p>{outputs(match[0], kinds)}</div>')
    key = "".join(f"<div><b>{v}</b>{html.escape(t)}</div>" for v, t in KEY)
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Volve BHP — cleaned data, correlations and plots</title><style>{CSS}</style></head><body>
<header><h1>Volve downhole pressure (BHP): cleaned data, correlations, physics</h1>
<p>Visual summary of notebook 02 · Can we predict bottom-hole pressure from what is measured at the top?</p></header>
<main><div class="key">{key}</div>{''.join(body)}</main>
<footer>Data: Volve (Equinor Open Data Licence — Equinor ASA and the Volve licence partners) · Sodir FactPages (NLOD 2.0) ·
Norne benchmark (ODbL, Statoil/NTNU) · Petrobras 3W (CC BY 4.0) · Day/gauge classes: ser-arthur/volve-field-data-analysis (Apache 2.0).
Generated by reports/make_report_02.py from 02_clean_dataset_and_correlations.ipynb.</footer></body></html>"""
    OUT.write_text(page, encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
