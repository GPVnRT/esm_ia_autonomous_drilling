"""v4 unit tests (plain asserts).   Run:  python tests/test_v4.py

1. leakage      inputs identical when BHP, AVG_DP_TUBING and the downhole temperature are replaced by noise
2. causality    no input of day J uses data after J (calendar and flow term recomputed on data cut at J)
3. build-up     constant rate then shut-in: the predicted pressure rises and is concave during the shut-in
4. repeatable   two successive runs of the 70/30 split give identical predictions
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vg_v4 import data, flow, pipeline  # noqa: E402
from vg_v4.config import load_config  # noqa: E402
from vg_v4.model import add_model_columns  # noqa: E402

CFG = load_config()
FEATURES = ["shut_frac", "q_liq", "q_eff_liq", "day_type", "days_since_restart", "shutin_elapsed",
            "shutin_duration_before", "tp", "cycle_id", "is_restart", "AVG_WHP_P", "AVG_WHT_P", "AVG_CHOKE_SIZE_P",
            "water_cut", "GOR", "cum_well", "net_voidage", "lgor", "whp_flow", "q_eff_k"]
GRID = (CFG["flow"]["tau_grid_days"][:2], CFG["flow"]["t_pss_grid_days"][:2])


def _features(raw: pd.DataFrame):
    cal, events = data.build_calendar(raw, CFG)
    cal = add_model_columns(cal)
    return cal, flow.flow_cache(cal, events, *GRID)


def test_leakage(raw: pd.DataFrame) -> None:
    rng = np.random.default_rng(CFG["seed"])
    noisy = raw.copy()
    for column in data.FORBIDDEN:
        noisy[column] = rng.normal(200, 50, len(raw))
    cal_a, S_a = _features(raw)
    cal_b, S_b = _features(noisy)
    pd.testing.assert_frame_equal(cal_a[["well", "DATEPRD"] + FEATURES], cal_b[["well", "DATEPRD"] + FEATURES])
    for key in S_a:
        assert np.array_equal(S_a[key], S_b[key]), f"flow term {key} changed with noisy forbidden columns"
    assert not set(data.INPUT_COLUMNS) & set(data.FORBIDDEN)
    print("ok leakage: inputs identical with noisy BHP / DP tubing / downhole temperature")


def test_causality(raw: pd.DataFrame, cut: str = "2012-06-30") -> None:
    cal_full, S_full = _features(raw)
    cal_cut, S_cut = _features(raw[raw["DATEPRD"] <= cut])
    a = cal_full.reset_index().merge(cal_cut.reset_index(), on=["well", "DATEPRD"], suffixes=("", "_cut"))
    assert len(a) == len(cal_cut), "the cut calendar has days the full one does not have"
    for c in FEATURES:
        x, y = a[c], a[f"{c}_cut"]
        same = (x == y) | (x.isna() & y.isna())
        if x.dtype.kind == "f":
            same |= np.isclose(x, y, rtol=0, atol=1e-9)
        assert same.all(), f"{c} on days <= {cut} depends on later data"
    for key in S_full:
        assert np.allclose(S_full[key][a["index"]], S_cut[key][a["index_cut"]], atol=1e-9), f"flow term {key} not causal"
    print(f"ok causality: {len(FEATURES)} features and the flow term on days <= {cut} unchanged when later data is removed")


def test_buildup() -> None:
    n_on, n_off = 100, 30
    hours = np.r_[np.full(n_on, 24.0), np.zeros(n_off)]
    q = np.r_[np.full(n_on, 3000.0), np.zeros(n_off)]
    ev = data.rate_events(hours, q, np.zeros(n_on + n_off, bool), CFG)
    for tau in CFG["flow"]["tau_grid_days"]:
        for t_pss in CFG["flow"]["t_pss_grid_days"]:
            S = flow.superposition_daily(n_on + n_off, ev["times"], ev["steps"], tau, t_pss)
            p = 300.0 - 2.0 * S
            shut = p[n_on:]
            d1, d2 = np.diff(shut), np.diff(shut, 2)
            assert (d1 >= -1e-9).all(), f"pressure falls during the shut-in (tau {tau}, t_pss {t_pss})"
            assert (d2 <= 1e-9).all(), f"build-up not concave (tau {tau}, t_pss {t_pss})"
            assert shut[0] > p[n_on - 1], "no pressure rise on the first shut-in day"
    print("ok build-up: increasing and concave during the shut-in for every tau and t_pss of the grid")


def test_repeatable(raw: pd.DataFrame) -> None:
    preds = []
    for _ in range(2):
        cfg = load_config()
        r, cal0, events, S = pipeline.base_data(cfg)
        res = pipeline.run_split(cfg, r, cal0, S, cfg["split"]["main_share"], log=lambda *a: None)
        preds.append(res["test"]["pred_v4"].to_numpy())
    assert np.array_equal(preds[0], preds[1]), "two successive runs differ"
    print(f"ok repeatable: two runs give identical predictions ({len(preds[0]):,} test days)")


if __name__ == "__main__":
    t0 = time.time()
    raw = data.load_raw(CFG)
    test_buildup()
    test_leakage(raw)
    test_causality(raw)
    test_repeatable(raw)
    print(f"all v4 tests passed ({time.time() - t0:.0f} s)")
