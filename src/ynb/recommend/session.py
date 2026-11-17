"""Session (basket) recommendations for the Playground — Python REFERENCE of the
browser implementation (D-018: BROWSER, cosine). The JS version must reproduce
these outputs exactly (golden tests, D-002 7.5).

Rules (keep identical in JS):
  * neighbor table: per product, top-N cosine neighbors, similarity rounded to 6 decimals
  * score(j) = sum over basket items i (in ascending product_id order) of sim(i, j)
  * exclude basket items; keep score > 0
  * order: score descending, then product_id ascending
  * if fewer than K: fill from the popularity ranking (skipping basket / listed items),
    marked 'popularity_fallback'
  * contributor(j) = basket item with the largest sim(i, j) (ties -> smaller product_id)
"""

from __future__ import annotations

SIM_DECIMALS = 6


def recommend_for_basket(
    basket: list[int], neighbors: dict[int, list[tuple[int, float]]], popularity: list[int], k: int = 10
) -> list[dict]:
    items = sorted(set(basket))
    scores: dict[int, float] = {}
    best: dict[int, tuple[float, int]] = {}
    for i in items:
        for j, s in neighbors.get(i, []):
            if j in items:
                continue
            scores[j] = scores.get(j, 0.0) + s
            cur = best.get(j)
            if cur is None or s > cur[0] or (s == cur[0] and i < cur[1]):
                best[j] = (s, i)
    ranked = sorted((j for j, v in scores.items() if v > 0), key=lambda j: (-scores[j], j))[:k]
    out = [{"product_id": j, "score": scores[j], "source": "item_cf", "because_of": best[j][1]} for j in ranked]
    taken = set(items) | set(ranked)
    for p in popularity:
        if len(out) >= k:
            break
        if p not in taken:
            out.append({"product_id": p, "score": 0.0, "source": "popularity_fallback", "because_of": None})
            taken.add(p)
    for r, row in enumerate(out, start=1):
        row["rank"] = r
    return out
