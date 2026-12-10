"""Step B – flow term: superposition with wellbore storage (capacity) and a pseudo-steady cap.

Kernel of one rate change at time t_k (days):  F(dt) = log(1 + min(dt, t_pss) / tau)
- tau (days): wellbore-storage time; a small tau gives a fast pressure response, a large tau a slow one
  (no more instantaneous dive at each restart, slower build-up at short times);
- t_pss (days): after t_pss the effect of a rate change stops growing (pseudo-steady state): old rate changes
  then add a constant that the reservoir level (step A, cum production) and the c x q term take over.
  t_pss = 0 means no cap (the plain log of the specification).
The value kept for day i is the exact MEAN of sum_k dq_k F(t - t_k) over [i, i + 1), like the daily gauge:
    mean_i = sum_k dq_k [G(i + 1 - t_k) - G(max(i - t_k, 0))],   G(u) = integral_0^u F(s) ds
    G(u) = (u + tau) ln(1 + u / tau) - u                   for u <= t_pss
    G(u) = G(t_pss) + (u - t_pss) ln(1 + t_pss / tau)      for u >  t_pss
Rates are hourly (partial days split into producing and shut-in hours, see data.rate_events), in 1000 Sm3/d.
Causal: day i only uses rate changes with t_k < i + 1.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

RATE_SCALE = 1000.0      # Sm3/d -> 1000 Sm3/d


def _G(u: np.ndarray, tau: float, t_pss: float) -> np.ndarray:
    if t_pss and t_pss > 0:
        uc = np.minimum(u, t_pss)
        g = (uc + tau) * np.log1p(uc / tau) - uc
        return g + np.maximum(u - t_pss, 0.0) * np.log1p(t_pss / tau)
    return (u + tau) * np.log1p(u / tau) - u


def superposition_daily(n_days: int, times: np.ndarray, steps: np.ndarray, tau: float, t_pss: float) -> np.ndarray:
    """Daily mean of the capped superposition sum for one well (days 0 .. n_days - 1)."""
    out = np.zeros(n_days)
    if len(times) == 0:
        return out
    day = np.arange(n_days, dtype=float)[:, None]
    s = np.asarray(steps, float) / RATE_SCALE
    for k in range(0, len(times), 400):
        tk = np.asarray(times[k:k + 400], float)[None, :]
        u1 = np.clip(day + 1 - tk, 0, None)
        u0 = np.clip(day - tk, 0, None)
        out += (_G(u1, tau, t_pss) - _G(u0, tau, t_pss)) @ s[k:k + 400]
    return out


def flow_cache(cal: pd.DataFrame, events: dict, taus, t_psses) -> dict:
    """{(tau, t_pss): array aligned with the rows of cal} for every grid value (computed once)."""
    out = {}
    groups = {w: g.index.to_numpy() for w, g in cal.groupby("well")}
    for tau in taus:
        for t_pss in t_psses:
            arr = np.zeros(len(cal))
            for w, idx in groups.items():
                ev = events[w]
                n = int(cal.loc[idx, "day_index"].max()) + 1
                full = superposition_daily(n, ev["times"], ev["steps"], tau, t_pss)
                arr[idx] = full[cal.loc[idx, "day_index"].to_numpy(int)]
            out[(float(tau), float(t_pss))] = arr
    return out
