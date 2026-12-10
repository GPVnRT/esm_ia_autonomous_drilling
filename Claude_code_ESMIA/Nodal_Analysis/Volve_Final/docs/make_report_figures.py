"""Figures of the report (docs/figures/*.png), drawn from the latest results/<date>_<hash>/ folder.

    python docs/make_report_figures.py

French labels (the report is in French). Light theme for print. Colours: v4 blue, v1 orange, validation aqua
(the three first slots of a colour-blind-safe categorical palette); measured data near-black; reservoir level
violet with a dashed line; flags red with their own marker and label.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "figures"
RES = max([d for d in (ROOT / "results").glob("*_*") if (d / "meta.json").exists()],
          key=lambda d: (d / "meta.json").stat().st_mtime)
T = "AVG_DOWNHOLE_PRESSURE"
V4, V1, VAL, LEVEL, MEAS, FLAG, GREY = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#191919", "#ec4647", "#9c9c9c"
SHUT = "#e5e7eb"
W = 6.3          # inches: text width of an A4 page with 2.5 cm margins

plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9, "legend.fontsize": 8,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#e5e5e5", "grid.linewidth": 0.6, "axes.edgecolor": "#666666",
                     "axes.axisbelow": True, "savefig.dpi": 200, "savefig.bbox": "tight", "lines.linewidth": 1.6})


def read(name, index_col=None, dates=()):
    return pd.read_csv(RES / name, index_col=index_col, parse_dates=list(dates))


META = json.loads((RES / "meta.json").read_text(encoding="utf-8"))
SHUTINS = read("shutins.csv", dates=("start", "end"))


def shade_shutins(ax, well, start, end, label=True):
    sh = SHUTINS[(SHUTINS["well"] == well) & (SHUTINS["end"] >= start) & (SHUTINS["start"] <= end)]
    for i, (_, r) in enumerate(sh.iterrows()):
        ax.axvspan(r["start"], r["end"] + pd.Timedelta(days=1), color=SHUT, lw=0, zorder=0,
                   label="fermeture (0 h)" if (i == 0 and label) else None)


def date_axis(ax, fmt="%Y", months=None):
    if months:
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=months))
    ax.xaxis.set_major_formatter(mdates.DateFormatter(fmt))


def daily(frame):
    out = frame.set_index("DATEPRD").sort_index()
    out = out[~out.index.duplicated()]
    return out.reindex(pd.date_range(out.index.min(), out.index.max(), freq="D")).rename_axis("DATEPRD").reset_index()


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name)
    plt.close(fig)


def fig_gauge():
    av = read("gauge_availability.csv", dates=("DATEPRD",))
    wells = sorted(av["well"].unique(), reverse=True)
    fig, ax = plt.subplots(figsize=(W, 2.4))
    for i, w in enumerate(wells):
        g = av[av["well"] == w]
        ax.scatter(g.loc[g["valid"], "DATEPRD"], np.full(g["valid"].sum(), i), marker="|", s=40, color=V4, lw=0.6,
                   label="lecture valide" if i == 0 else None)
        ax.scatter(g.loc[~g["valid"], "DATEPRD"], np.full((~g["valid"]).sum(), i), marker="|", s=40, color=FLAG,
                   lw=0.6, label="pas de lecture valide" if i == 0 else None)
    ax.set_yticks(range(len(wells)), wells)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Date (jours de pleine production)")
    ax.legend(loc="upper left", bbox_to_anchor=(0, 1.18), ncol=2, frameon=False)
    date_axis(ax)
    save(fig, "f01_disponibilite_jauge.png")


def fig_hourly_zero():
    h = np.arange(0, 72)
    p = 250 + 0.15 * np.sin(h / 5)
    raw = p.copy()
    raw[30:34] = 0.0                                        # 4 hours of zeros on day 2
    daily_true = p.reshape(3, 24).mean(axis=1)
    daily_raw = raw.reshape(3, 24).mean(axis=1)
    fig, ax = plt.subplots(figsize=(W, 2.4))
    ax.plot(h, raw, color=GREY, lw=1, label="lecture horaire de la jauge (4 h à 0 le jour 2)")
    for d in range(3):
        ax.hlines(daily_raw[d], d * 24, d * 24 + 24, color=FLAG if d == 1 else MEAS, lw=2.4,
                  label="moyenne journalière du fichier" if d == 0 else None)
    ax.annotate(f"jour 2 : {daily_raw[1]:.0f} bar au lieu de {daily_true[1]:.0f}\n(chute = 4/24 × 250 ≈ 42 bar)",
                xy=(36, daily_raw[1]), xytext=(44, 120), arrowprops=dict(arrowstyle="->", color=MEAS), fontsize=8)
    ax.set_ylim(-10, 290)
    ax.set_xlabel("Heures (illustration, valeurs simulées)")
    ax.set_ylabel("Pression (bar)")
    ax.legend(loc="center left", bbox_to_anchor=(0.0, 0.42), frameon=False, fontsize=7.5)
    save(fig, "f03_chute_isolee_principe.png")


def fig_flags():
    life = read("life.csv", dates=("DATEPRD",))
    lw = life[(life["well"] == "F-14") & life[T].notna()]
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.6), gridspec_kw={"width_ratios": [2, 1]})
    for ax, (a, b) in zip(axes, [(lw["DATEPRD"].min(), lw["DATEPRD"].max()),
                                 (pd.Timestamp("2014-05-15"), pd.Timestamp("2014-09-30"))]):
        z = lw[lw["DATEPRD"].between(a, b)]
        ok = z[z["full_ok"]]
        ax.scatter(ok["DATEPRD"], ok[T], s=2, color=MEAS, label="mesure conservée")
        for col, mk, colour, lab in [("is_isolated_drop", "x", FLAG, "chute isolée"),
                                     ("is_hampel", "D", LEVEL, "pic (Hampel)"),
                                     ("is_frozen", "s", V1, "jauge gelée")]:
            hit = z[z[col].fillna(False).astype(bool)]
            if len(hit):
                ax.scatter(hit["DATEPRD"], hit[T], s=18, marker=mk, color=colour, label=lab, lw=1)
        ax.set_ylabel("BHP (bar)")
    date_axis(axes[0])
    date_axis(axes[1], "%m/%y", months=1)
    axes[1].set_title("zoom mai–sept. 2014", fontsize=8)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center", bbox_to_anchor=(0.5, 0.0), frameon=False, ncol=4)
    save(fig, "f02_flags_F14.png")


def fig_superposition():
    t = np.arange(0, 130, 0.1)
    fig, ax = plt.subplots(figsize=(W, 2.6))
    ax.axvspan(100, 130, color=SHUT, lw=0, label="fermeture")
    for tau, colour in [(0.05, V1), (0.5, V4), (2.0, VAL), (10.0, GREY)]:
        dp = np.log1p(t / tau) - np.where(t > 100, np.log1p(np.clip(t - 100, 0, None) / tau), 0.0)
        ax.plot(t, 300 - 12 * dp, color=colour, label=f"τ = {tau:g} j")
    ax.set_xlabel("Jours (débit constant puis fermeture au jour 100 ; illustration)")
    ax.set_ylabel("BHP illustrative (bar)")
    ax.legend(frameon=False, ncol=5, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    save(fig, "f04_superposition_tau.png")


def box(ax, x, y, w, h, txt, colour, fc="white", size=8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.03", fc=fc, ec=colour, lw=1.4))
    ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=size, wrap=True)


def arrow(ax, a, b, colour="#666666"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=10, color=colour, lw=1))


def fig_architecture():
    fig, ax = plt.subplots(figsize=(W, 3.3))
    ax.set_xlim(0, 10.4)
    ax.set_ylim(0, 5.4)
    ax.axis("off")
    box(ax, 0.05, 3.9, 2.4, 1.2, "Fermetures longues\n(points de pression),\nproduction cumulée,\nvoidage du champ", GREY, size=7.5)
    box(ax, 0.05, 2.1, 2.4, 1.2, "Débits horaires\n(jours partiels\ndécoupés)", GREY, size=7.5)
    box(ax, 0.05, 0.3, 2.4, 1.2, "WHP, water cut, GOR,\nduse, horloge\nde fermeture", GREY, size=7.5)
    box(ax, 2.95, 3.9, 3.35, 1.2, "A – niveau réservoir\nP_res = p0 + a·cum + b·V (V = voidage)\nRidge vers la pente du champ", LEVEL, size=7)
    box(ax, 2.95, 2.1, 3.35, 1.2, "B – drawdown\nm·Σ Δq·ln(1 + Δt/τ) + c·q\n+ splines (WHP, wc, GOR)", V4, size=7)
    box(ax, 2.95, 0.3, 3.35, 1.2, "C – résidu\ngradient boosting régularisé\n(monotone en WHP)", VAL, size=7)
    box(ax, 6.9, 2.1, 1.5, 1.2, "BHP =\nA − B + C", MEAS, fc="#f5f5f5", size=9)
    box(ax, 8.9, 3.7, 1.45, 1.2, "Ancrage :\n14 derniers\njours valides", V1, size=7)
    box(ax, 8.9, 0.5, 1.45, 1.2, "Bande 10–90 %\n(horizon ×\ntype de jour)", V1, size=7)
    for y in (4.5, 2.7, 0.9):
        arrow(ax, (2.45, y), (2.95, y))
    arrow(ax, (6.3, 4.3), (6.9, 3.1))
    arrow(ax, (6.3, 2.7), (6.9, 2.7))
    arrow(ax, (6.3, 1.1), (6.9, 2.3))
    arrow(ax, (8.4, 2.9), (8.9, 4.0))
    arrow(ax, (8.4, 2.5), (8.9, 1.4))
    ax.add_patch(FancyArrowPatch((4.2, 3.3), (4.2, 3.9), arrowstyle="<|-|>", mutation_scale=9, color=LEVEL, lw=1))
    ax.text(4.35, 3.6, "correction des points (itération A ↔ B)", fontsize=6.5, color=LEVEL, va="center")
    save(fig, "f05_architecture_v4.png")

def fig_level():
    life = read("life.csv", dates=("DATEPRD",))
    pts = read("shutin_points_used.csv", dates=("point date",))
    fig, axes = plt.subplots(2, 1, figsize=(W, 4.6), sharex=False)
    for ax, w in zip(axes, ["F-1 C", "F-14"]):
        lw = daily(life[life["well"] == w])
        ok = lw["full_ok"].fillna(False).astype(bool)
        ax.scatter(lw.loc[ok, "DATEPRD"], lw.loc[ok, T], s=1.5, color=MEAS, label="BHP mesurée")
        ax.plot(lw["DATEPRD"], lw["p_res"], color=LEVEL, ls="--", label="niveau réservoir P_res (A)")
        p = pts[pts["well"] == w]
        ax.scatter(p["point date"], p["p_res"], marker="D", s=26, color=LEVEL, label="points de fermeture (corrigés)")
        ax.scatter(p["point date"], p["p last day"], marker="D", s=20, facecolor="white", edgecolor=LEVEL,
                   label="dernier jour de fermeture (brut)")
        ax.axvline(pd.Timestamp(META["boundary"][w]), color=FLAG, ls=":", lw=1.2, label="panne simulée (70 %)")
        ax.set_title(w, loc="left")
        ax.set_ylabel("Pression (bar)")
        date_axis(ax, "%m/%Y", months=6) if w == "F-1 C" else date_axis(ax)
    axes[0].legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.05))
    fig.tight_layout()
    save(fig, "f06_niveau_reservoir.png")


def fig_folds():
    fig, ax = plt.subplots(figsize=(W, 1.9))
    for i, f in enumerate([0.4, 0.5, 0.6]):
        y = 2 - i
        ax.barh(y, f * 70, color=V1, height=0.6, label="entraînement" if i == 0 else None)
        ax.barh(y, 70 - f * 70, left=f * 70, color=VAL, height=0.6,
                label="panne simulée : prédit et noté" if i == 0 else None)
        ax.barh(y, 30, left=70, color="#d4d4d4", height=0.6, label="test (jamais utilisé pour choisir)" if i == 0 else None)
    ax.set_yticks([2, 1, 0], ["pli 40 %", "pli 50 %", "pli 60 %"])
    ax.set_xlabel("Part des jours de jauge de chaque puits (ordre chronologique, %)")
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    save(fig, "f08_plis_validation.png")


def fig_ablation():
    ab = read("ablation.csv", index_col=0)["MAE clean production days"]
    labels = ["A seul\n(niveau)", "A + B\n(τ = 0,5 j)", "A + B\n(τ choisi)", "+ ancrage", "+ résidu GB\n(v4)"]
    fig, ax = plt.subplots(figsize=(W, 2.6))
    bars = ax.bar(labels, ab.values, color=[LEVEL, V4, V4, V1, VAL], width=0.6)
    for b, v in zip(bars, ab.values):
        ax.text(b.get_x() + b.get_width() / 2, v + 1, f"{v:.1f}", ha="center", fontsize=8)
    ax.set_ylabel("MAE (bar)")
    ax.grid(axis="x", visible=False)
    save(fig, "f07_ablation.png")


def fig_overfitting():
    ov = read("overfitting.csv", index_col=0)
    cols = [("v1 in-sample (train)", "v1 entraînement", "#fbc4a6"), ("v1 test", "v1 test", V1),
            ("v4 in-sample (train)", "v4 entraînement", "#a9cbf2"),
            ("v4 simulated failures (validation)", "v4 pannes simulées", VAL), ("v4 test", "v4 test", V4)]
    x = np.arange(len(ov))
    wd = 0.16
    fig, ax = plt.subplots(figsize=(W, 2.9))
    for i, (c, lab, colour) in enumerate(cols):
        ax.bar(x + (i - 2) * wd, ov[c], width=wd * 0.9, color=colour, label=lab)
    ax.set_xticks(x, ov.index.str.replace("all wells", "tous les puits"))
    ax.set_ylabel("MAE, jours de production (bar)")
    ax.grid(axis="x", visible=False)
    ax.legend(frameon=False, ncol=5, loc="lower center", bbox_to_anchor=(0.5, 1.0), fontsize=7)
    save(fig, "f09_surapprentissage.png")


def fig_history():
    h = read("history.csv", index_col=0)["MAE (bar)"]
    names = {"Training mean": "moyenne", "Last value held": "dernière\nvaleur", "Linear trend": "tendance",
             "v1 GB": "v1", "v2 GB + anchor": "v2", "v3 Splines + Ridge": "v3", "Final (median of 3)": "Final\n(médiane)",
             "v4 (final)": "v4\n(finale)"}
    colours = [GREY] * 3 + [V1, "#d4d4d4", "#d4d4d4", "#d4d4d4", V4]
    fig, ax = plt.subplots(figsize=(W, 2.7))
    bars = ax.bar([names[i] for i in h.index], h.values, color=colours, width=0.62)
    for b, v in zip(bars, h.values):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.3, f"{v:.1f}", ha="center", fontsize=8)
    ax.set_ylabel("MAE test 70/30, jours propres (bar)")
    ax.grid(axis="x", visible=False)
    save(fig, "f10_historique_versions.png")


def fig_test_series():
    ts = read("test_series.csv", dates=("DATEPRD",))
    fig, axes = plt.subplots(2, 1, figsize=(W, 5.0))
    for ax, w in zip(axes, ["F-1 C", "F-14"]):
        tw = ts[ts["well"] == w]
        d = daily(tw)
        shade_shutins(ax, w, tw["DATEPRD"].min(), tw["DATEPRD"].max(), label=ax is axes[0])
        ax.fill_between(d["DATEPRD"], d["band_low"], d["band_high"], color=V4, alpha=0.15, lw=0, label="bande v4 10–90 %")
        ok = tw[tw["score_ok"]]
        ax.scatter(ok["DATEPRD"], ok[T], s=2, color=MEAS, label="BHP mesurée", zorder=3)
        ax.scatter(d["DATEPRD"], d["pred_gb"], s=2, color=V1, label="v1 (jours pleins seulement)", zorder=2)
        ax.plot(d["DATEPRD"], d["pred_v4"], color=V4, lw=1.3, label="v4", zorder=4)
        ax.set_title(w, loc="left")
        ax.set_ylabel("BHP (bar)")
        date_axis(ax, "%m/%Y", months=2 if w == "F-1 C" else 4)
    axes[0].legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.05), markerscale=3)
    fig.tight_layout()
    save(fig, "f11_series_test.png")


def fig_zoom():
    ts = read("test_series.csv", dates=("DATEPRD",))
    f1 = ts[ts["well"] == "F-1 C"].sort_values("DATEPRD")
    rs = f1.loc[f1["is_restart"], "DATEPRD"].tolist()
    rs = [d for i, d in enumerate(rs) if i == 0 or (d - rs[i - 1]).days > 20][:2]
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.7), sharey=True)
    for ax, day in zip(axes, rs):
        z = daily(f1[(f1["DATEPRD"] >= day - pd.Timedelta(days=25)) & (f1["DATEPRD"] <= day + pd.Timedelta(days=15))])
        shade_shutins(ax, "F-1 C", z["DATEPRD"].min(), z["DATEPRD"].max(), label=ax is axes[0])
        ax.plot(z["DATEPRD"], z[T], marker="o", ms=2.5, color=MEAS, lw=0.8, label="mesure")
        ax.scatter(z["DATEPRD"], z["pred_gb"], s=10, color=V1, label="v1", zorder=3)
        ax.plot(z["DATEPRD"], z["pred_v4"], color=V4, lw=2, label="v4")
        ax.set_title(f"reprise du {day:%d/%m/%Y}", fontsize=8.5)
        ax.xaxis.set_major_locator(mdates.DayLocator(interval=10))
        date_axis(ax, "%d/%m")
    axes[0].set_ylabel("BHP (bar)")
    axes[0].legend(frameon=False, ncol=4, loc="lower center", bbox_to_anchor=(1.0, 1.08))
    save(fig, "f12_zoom_F1C.png")


def fig_per_well():
    pw = read("metrics_per_well.csv").pivot(index="well", columns="method", values="MAE (bar)")
    x = np.arange(len(pw))
    fig, ax = plt.subplots(figsize=(W, 2.6))
    for i, (m, lab, colour) in enumerate([("Last value held", "dernière valeur", GREY), ("v1", "v1", V1), ("v4", "v4", V4)]):
        bars = ax.bar(x + (i - 1) * 0.26, pw[m], width=0.24, color=colour, label=lab)
        if m != "Last value held":
            for b, v in zip(bars, pw[m]):
                ax.text(b.get_x() + b.get_width() / 2, v + 0.5, f"{v:.0f}", ha="center", fontsize=7)
    ax.set_xticks(x, pw.index)
    ax.set_ylabel("MAE, jours propres (bar)")
    ax.grid(axis="x", visible=False)
    ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.02))
    save(fig, "f13_mae_par_puits.png")


def fig_horizon_robustness():
    hz = read("error_by_horizon.csv", index_col=0)
    rob = read("robustness.csv", index_col=0)
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.6))
    for m, colour in [("v1", V1), ("v4", V4)]:
        axes[0].plot(range(len(hz)), hz[m], marker="o", ms=4, color=colour, label=m)
    axes[0].set_xticks(range(len(hz)), [i.replace(" d", " j") for i in hz.index], fontsize=7)
    axes[0].set_xlabel("Jours depuis la panne")
    axes[0].set_ylabel("MAE (bar)")
    axes[0].set_title("Erreur selon l'horizon (70/30)", fontsize=9)
    axes[0].legend(frameon=False)
    splits = [c for c in rob.columns if "/" in c]
    x = np.arange(len(splits))
    for i, (m, lab, colour) in enumerate([("Last value held", "dernière valeur", GREY), ("v1", "v1", V1), ("v4", "v4", V4)]):
        axes[1].bar(x + (i - 1) * 0.26, rob.loc[m, splits], width=0.24, color=colour, label=lab)
    axes[1].set_xticks(x, splits)
    axes[1].set_title("Robustesse : 3 découpages", fontsize=9)
    axes[1].grid(axis="x", visible=False)
    axes[1].legend(frameon=False, fontsize=7)
    fig.tight_layout()
    save(fig, "f14_horizon_robustesse.png")


def fig_reconstruction():
    rc = read("reconstruction.csv", dates=("DATEPRD",))
    life = read("life.csv", dates=("DATEPRD",))
    fig, axes = plt.subplots(2, 1, figsize=(W, 4.6))
    for ax, w in zip(axes, ["F-12", "F-5"]):
        d = daily(rc[rc["well"] == w])
        ax.fill_between(d["DATEPRD"], d["band_low"], d["band_high"], color=LEVEL, alpha=0.15, lw=0, label="bande 10–90 %")
        if w == "F-12":
            m = life[(life["well"] == w) & life["full_ok"]]
            ax.scatter(m["DATEPRD"], m[T], s=1.5, color=MEAS, label="BHP mesurée (avant la panne)")
        ax.plot(d["DATEPRD"], d["pred"], color=LEVEL, lw=1.2, label="reconstruction v4")
        ax.plot(d["DATEPRD"], d["p_res"], color=GREY, ls="--", lw=1, label="niveau réservoir")
        ax.set_title(f"{w} – {'mode panne (ancré)' if w == 'F-12' else 'jamais équipé (niveau du champ)'}", loc="left")
        ax.set_ylabel("BHP (bar)")
        date_axis(ax) if w == "F-12" else date_axis(ax, "%m/%Y", months=2)
        ax.legend(frameon=False, ncol=4, fontsize=7, loc="lower left")
    fig.tight_layout()
    save(fig, "f15_reconstruction.png")


if __name__ == "__main__":
    for f in [fig_gauge, fig_flags, fig_hourly_zero, fig_superposition, fig_architecture, fig_level, fig_ablation,
              fig_folds, fig_overfitting, fig_history, fig_test_series, fig_zoom, fig_per_well, fig_horizon_robustness,
              fig_reconstruction]:
        f()
    print(f"figures written to {OUT} from {RES.name}")
