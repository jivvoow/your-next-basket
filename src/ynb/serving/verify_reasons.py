"""Phase 4-7: reason ↔ computation consistency checks for exported recommendations.

Each check recomputes the numbers behind a reason INDEPENDENTLY of the model code path
(plain loops over the customer's history / the similarity matrix / the SHAP vector) and
re-renders the reason text from the exported `reason_detail` + `score`. The export fails if
any check reports a problem, so an inconsistent reason can never reach the artifacts.
The browser repeats the text/number checks it can do from the artifacts alone
(frontend/src/lib/verifyReason.ts) and hides a reason that does not match.

Each function returns a list of problems; empty means consistent.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ynb.models.explain import explain_row
from ynb.models.explain_m3 import TEMPLATES, reasons

M1_TOL = 1e-9
M2_REL_TOL = 1e-5  # model multiplies float32 weights
M3_TOL = 1e-6


def render_m1(detail: dict, score: float) -> str:
    return explain_row(pd.Series({"source": "personal", "n_orders": detail["n_orders"], "freq": detail["freq"],
                                  "orders_since_last": detail["orders_since_last"], "score": score}))


def render_m2(detail: dict, score: float, names: dict[int, str]) -> str:
    return explain_row(pd.Series({"source": "item_cf", "because_of": detail["because_of"],
                                  "because_share": detail["because_share"], "score": score}), names)


def render_m0(detail: dict) -> str:
    return explain_row(pd.Series({"source": "popularity", "pop_rank": detail["pop_rank"], "pop_count": detail["pop_count"]}))


def _weights(user_history: pd.DataFrame, lam: float) -> dict[int, tuple[float, int, int, int]]:
    """product -> (recency score, freq, n_orders, orders_since_last), plain Python."""
    n = int(user_history["order_number"].max())
    out: dict[int, list] = {}
    for o, p in zip(user_history["order_number"].astype(int), user_history["product_id"].astype(int)):
        s, f, last = out.get(p, [0.0, 0, 0])
        out[p] = [s + lam ** (n - o), f + 1, max(last, o)]
    return {p: (s, f, n, n - last + 1) for p, (s, f, last) in out.items()}


def check_m1(item: dict, user_history: pd.DataFrame, lam: float) -> list[str]:
    if item["source"] != "personal":
        return []
    d, pid = item["reason_detail"], int(item["product_id"])
    w = _weights(user_history, lam).get(pid)
    if w is None:
        return [f"M1 {pid}: product not in the customer's history"]
    score, freq, n, osl = w
    probs = []
    if not math.isclose(score, item["score"], rel_tol=0, abs_tol=M1_TOL):
        probs.append(f"M1 {pid}: score {item['score']} != recomputed {score}")
    if (d["freq"], d["n_orders"], d["orders_since_last"]) != (freq, n, osl) or d["lambda"] != lam:
        probs.append(f"M1 {pid}: detail {d} != recomputed freq={freq} n={n} since_last={osl} lambda={lam}")
    if item["reason"] != render_m1(d, item["score"]):
        probs.append(f"M1 {pid}: reason text does not match its detail/score")
    return probs


def check_m2(item: dict, user_history: pd.DataFrame, lam: float, sim_csr, products: pd.Index, names: dict[int, str]) -> list[str]:
    if item["source"] != "item_cf":
        return []
    d, pid = item["reason_detail"], int(item["product_id"])
    w = _weights(user_history, lam)
    if pid in w:
        return [f"M2 {pid}: recommends a product the customer already bought"]
    j = products.get_indexer([pid])[0]
    col = sim_csr[:, j].toarray().ravel()
    contrib = {}
    for p, (s, *_rest) in w.items():
        i = products.get_indexer([p])[0]
        if i >= 0 and col[i] > 0:
            contrib[p] = s * float(col[i])
    total = sum(contrib.values())
    probs = []
    if total <= 0 or not math.isclose(total, item["score"], rel_tol=M2_REL_TOL):
        return [f"M2 {pid}: score {item['score']} != recomputed {total}"]
    best = max(sorted(contrib), key=lambda p: contrib[p])  # ties -> smallest product_id
    if d["because_of"] != best and not math.isclose(contrib.get(d["because_of"], -1), contrib[best], rel_tol=M2_REL_TOL):
        probs.append(f"M2 {pid}: because_of {d['because_of']} is not the top contributor {best}")
    if d["because_of"] not in w:
        probs.append(f"M2 {pid}: because_of {d['because_of']} is not in the customer's history")
    share = contrib.get(d["because_of"], 0.0) / total
    if not math.isclose(share, d["because_share"], abs_tol=2e-6):
        probs.append(f"M2 {pid}: because_share {d['because_share']} != recomputed {share:.6f}")
    if item["reason"] != render_m2(d, item["score"], names):
        probs.append(f"M2 {pid}: reason text does not match its detail/score")
    return probs


def check_m3(item: dict, feat_row: pd.Series, contrib_row: pd.Series) -> list[str]:
    d, pid = item["reason_detail"], int(item["product_id"])
    probs = []
    full = float(contrib_row.sum())  # bias + all features = raw score (TreeSHAP additivity)
    if not math.isclose(full, item["score"], rel_tol=0, abs_tol=M3_TOL):
        probs.append(f"M3 {pid}: SHAP sum {full} != score {item['score']}")
    if not math.isclose(d["base_value"] + d["contrib_sum"], item["score"], rel_tol=0, abs_tol=1e-5):
        probs.append(f"M3 {pid}: exported base_value + contrib_sum != score")
    expect = reasons(feat_row, contrib_row)
    got = d["top_contributions"]
    if [x["feature"] for x in expect] != [x["feature"] for x in got] or any(
        not math.isclose(a["contribution"], b["value"], abs_tol=1e-6) for a, b in zip(expect, got)
    ):
        probs.append(f"M3 {pid}: listed contributions are not the top positive templated contributions")
    if any(x["value"] <= 0 or x["feature"] not in TEMPLATES for x in got):
        probs.append(f"M3 {pid}: a listed contribution is not positive or has no template")
    text = " · ".join(x["text"] for x in expect) if expect else "여러 신호의 결합으로 높은 점수 (단일 주요 이유 없음)"
    if item["reason"] != text:
        probs.append(f"M3 {pid}: reason text does not match the contributions")
    return probs


def check_m0(item: dict, pop_rank: dict[int, int], pop_count: dict[int, int]) -> list[str]:
    d, pid = item["reason_detail"], int(item["product_id"])
    probs = []
    if d["pop_rank"] != pop_rank.get(pid) or d["pop_count"] != pop_count.get(pid) or d["pop_rank"] != item["rank"]:
        probs.append(f"M0 {pid}: popularity detail {d} != ranking (rank {pop_rank.get(pid)}, count {pop_count.get(pid)})")
    if item["reason"] != render_m0(d):
        probs.append(f"M0 {pid}: reason text does not match its detail")
    return probs


def sim_column_csr(S) -> "np.ndarray":
    """Column-friendly copy of the similarity matrix (rows = source i, cols = target j)."""
    return S.tocsc()
