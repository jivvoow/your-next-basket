"""Customer-level bootstrap (D-006): 1,000 resamples, 95% percentile intervals.

Resample indices depend only on (number of users, n_boot, seed) and users are
sorted by user_id, so two models evaluated on the same population share
identical resamples -> paired differences.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd


def _indices(n: int, n_boot: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, n, size=(n_boot, n))


def bootstrap_ci(per_user: pd.DataFrame, metrics: list[str], n_boot: int = 1000, seed: int = 0, level: float = 0.95) -> dict:
    pu = per_user.sort_index()
    idx = _indices(len(pu), n_boot, seed)
    lo_q, hi_q = (1 - level) / 2, 1 - (1 - level) / 2
    out = {}
    for m in metrics:
        v = pu[m].to_numpy(dtype=float)
        valid = ~np.isnan(v)
        n_valid = int(valid.sum())
        if n_valid == 0:
            out[m] = {"mean": None, "lo": None, "hi": None, "n_users": 0}
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # a resample may contain no valid user
            boots = np.nanmean(v[idx], axis=1)  # users without this metric are excluded per resample
        out[m] = {
            "mean": float(np.nanmean(v)),
            "lo": float(np.nanquantile(boots, lo_q)),
            "hi": float(np.nanquantile(boots, hi_q)),
            "n_users": n_valid,
        }
    return out


def paired_difference(
    a: pd.DataFrame, b: pd.DataFrame, metrics: list[str], n_boot: int = 1000, seed: int = 0, level: float = 0.95
) -> dict:
    """Bootstrap CI of mean(a - b) over users present in both, same resamples."""
    common = a.index.intersection(b.index).sort_values()
    if len(common) != len(a) or len(common) != len(b):
        raise ValueError("paired comparison requires the same user population")
    da = a.loc[common, metrics].astype(float) - b.loc[common, metrics].astype(float)
    return bootstrap_ci(da, metrics, n_boot=n_boot, seed=seed, level=level)
