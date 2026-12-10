"""Volve virtual downhole gauge – final model (v4) – end-to-end run.

    python run_v4.py               everything: 3 splits, v1 baseline, selection, robustness, overfitting check,
                                   leave-one-well-out, ablation, reconstruction (about 3 minutes)
    python run_v4.py --stage A     step A diagnostic only (shut-in reservoir points + quality flags)

All parameters come from config_v4.json; outputs go to results/<date>_<config hash>/ (read by app.py),
figures/full_series_v4.html and RESULTS.md.
"""

from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

from vg_v4 import data, quality, reservoir
from vg_v4.config import load_config, config_hash, results_dir

pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)
pd.set_option("display.max_rows", 200)


def prepare(cfg: dict, share: float):
    raw = data.load_raw(cfg)
    cal, events = data.build_calendar(raw, cfg)
    cal = data.add_target(cal, raw, cfg)
    boundary = data.split_boundaries(raw, cfg, share)
    cal, thresholds, drops = quality.add_flags(cal, boundary, cfg)
    return raw, cal, events, boundary, thresholds, drops


def stage_a(cfg: dict, out) -> None:
    t0 = time.time()
    raw, cal, events, boundary, thresholds, drops = prepare(cfg, cfg["split"]["main_share"])
    wells = data.producers(raw, cfg)
    print(f"[{time.time() - t0:5.1f} s] calendar: {len(cal):,} days, wells {wells}")

    # same 1,606 production test days as v1
    test_rows = data.main_test_rows(raw, cfg, cfg["split"]["main_share"])
    print(f"main test rows: {len(test_rows):,}")

    main_cal = test_rows.merge(cal, on=["well", "DATEPRD"], how="left")
    hit = main_cal[main_cal["is_frozen"] | main_cal["is_unphysical"] | main_cal["is_isolated_drop"]]
    print(f"of these, flagged now: {len(hit)} ->", ", ".join(f"{w} {d:%Y-%m-%d} ({b:.0f} bar)" for w, d, b in
                                                    zip(hit["well"], hit["DATEPRD"], hit[data.TARGET])))
    flags = quality.flag_table(cal)
    print("\nQuality flags (70/30 split):\n", flags)
    print("thresholds:", {k: round(v, 1) for k, v in thresholds.items()})

    print("\nIsolated-drop candidates (1-2 days beyond drop_bar from both valid neighbours):")
    show = drops.drop(columns="index").copy()
    for c in ["previous", "next", "deviation (bar)"]:
        show[c] = show[c].round(1)
    show["DATEPRD"] = show["DATEPRD"].dt.date
    print(show.to_string(index=False))

    print("\nF-14 points cited (147, 175, 165, 218, 140 bar), F-14 days within 1 bar of these values:")
    f14 = cal[(cal["well"] == "F-14") & cal["bhp_raw"].notna()].copy()
    f14["prev"] = f14["bhp_raw"].shift(1)
    f14["next"] = f14["bhp_raw"].shift(-1)
    hits = f14[np.any([(f14["bhp_raw"] - v).abs() < 1 for v in (147, 175, 165, 218, 140)], axis=0)
               & ((f14["prev"] - f14["bhp_raw"]).abs() > 15)]
    hits = hits.assign(DATEPRD=hits["DATEPRD"].dt.date)
    print(hits[["DATEPRD", "bhp_raw", "prev", "next", "day_type", "shut_frac", "q_eff_liq", "split",
                "is_unphysical", "is_isolated_drop", "is_hampel"]].round(1).to_string(index=False))

    usable = cal["train_ok"]
    points = reservoir.shutin_points(cal, usable, cfg)
    model = reservoir.fit_level(points, wells, cfg)
    last_train = cal[cal["DATEPRD"] == cal["well"].map(boundary) - pd.Timedelta(days=1)]
    table = reservoir.level_table(points, model, wells, at_dates=last_train)
    print(f"\n[{time.time() - t0:5.1f} s] Step A – shut-in points (training period only): {len(points)}")
    pts = points.copy()
    pts["point date"] = pts["point date"].dt.date
    print(pts[["well", "point date", "length (days)", "measured days", "dt last (days)", "tp (days)",
               "p flowing before", "p last day", "p Horner", "p_res", "method", "note", "cum_well",
               "net_voidage"]].round(2).to_string(index=False))
    print("\nLevel model P_res = p0_w + a_w * cum_well + b * net_voidage")
    print(f"field slope a_field = {model.a_field:.2f} bar per 1e6 Sm3, voidage coefficient b = {model.b:.2f} bar per 1e6 Sm3")
    tab = table.copy()
    for c in ["first point", "last point"]:
        tab[c] = tab[c].dt.date
    print(tab.round(2).to_string())

    out.mkdir(parents=True, exist_ok=True)
    flags.to_csv(out / "stageA_flags.csv")
    drops.assign(index=drops["index"].map(lambda v: " ".join(map(str, v)))).to_csv(
        out / "stageA_isolated_drop_candidates.csv", index=False)
    points.to_csv(out / "stageA_shutin_points.csv", index=False)
    table.to_csv(out / "stageA_level_table.csv")
    (out / "config_v4.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print(f"\nsaved to {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", default="all", choices=["A", "all"])
    args = parser.parse_args()
    cfg = load_config()
    np.random.seed(cfg["seed"])
    out = results_dir(cfg)
    print(f"config hash {config_hash(cfg)} -> {out}")
    if args.stage == "A":
        stage_a(cfg, out)
    else:
        from vg_v4.report import full_run
        res = full_run(cfg, out)
        cols = ["MAE (bar)", "bias (bar)", "Total-variation ratio", "Band coverage (target 80 %)"]
        print("\nv1 against v4, clean production test days (bar):\n", res["m_clean"][cols].round(2))
        print("\nHistory of the versions (70/30):\n", res["history"][cols].round(2))
        print("\nRobustness (clean MAE, bar):\n", res["robustness"].round(2))
        print("\nOverfitting check (MAE production days, bar):\n", res["overfitting"].round(2))
        print("\nLeave-one-well-out:\n", res["lowo"].round(1))


if __name__ == "__main__":
    main()
