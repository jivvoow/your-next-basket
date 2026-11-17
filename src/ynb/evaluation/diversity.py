"""Beyond-accuracy diversity metrics for recommendation lists (D-019).

* within-list: distinct aisles / departments per list
* across users: mean Jaccard similarity of random user pairs' lists (lower = more personalised)
* exposure concentration: share of all recommendation slots taken by the k most-recommended products
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def within_list_diversity(recs: pd.DataFrame, products: pd.DataFrame) -> dict:
    p = products.set_index("product_id")
    r = recs.assign(aisle=recs["product_id"].map(p["aisle_id"]), dept=recs["product_id"].map(p["department_id"]))
    g = r.groupby("user_id")
    return {
        "mean_distinct_aisles_per_list": round(float(g["aisle"].nunique().mean()), 3),
        "mean_distinct_departments_per_list": round(float(g["dept"].nunique().mean()), 3),
    }


def pairwise_jaccard(recs: pd.DataFrame, n_pairs: int = 5000, seed: int = 0) -> float:
    lists = recs.groupby("user_id")["product_id"].agg(frozenset)
    users = lists.index.to_numpy()
    if len(users) < 2:
        return float("nan")
    rng = np.random.default_rng(seed)
    a = rng.integers(0, len(users), n_pairs)
    b = rng.integers(0, len(users), n_pairs)
    keep = a != b
    vals = []
    for i, j in zip(a[keep], b[keep]):
        x, y = lists.iloc[i], lists.iloc[j]
        vals.append(len(x & y) / len(x | y))
    return round(float(np.mean(vals)), 4)


def exposure_concentration(recs: pd.DataFrame, top: int = 10) -> float:
    counts = recs["product_id"].value_counts()
    return round(float(counts.head(top).sum() / counts.sum()), 4)
