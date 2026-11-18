// Playground (BROWSER) recommendations — exact port of the Python reference
// ynb.recommend.session.recommend_for_basket (D-018, golden tests D-002 7.5). Keep the rules identical:
//   * score(j) = Σ over basket items i, in ascending product_id order, of sim(i, j) (neighbor-list order inside i)
//   * basket items are never recommended; keep score > 0
//   * order: score descending, then product_id ascending
//   * fewer than K -> fill from the popularity ranking, skipping basket / listed items ('popularity_fallback')
//   * contributor(j) = basket item with the largest sim(i, j); ties -> smaller product_id
// The summation order matters for floating point equality with Python, so do not "simplify" the loops.

export type NeighborTable = Map<number, [number, number][]>;

export interface BasketRec {
  rank: number;
  product_id: number;
  score: number;
  source: 'item_cf' | 'popularity_fallback';
  because_of: number | null;
}

export function recommendForBasket(basket: number[], neighbors: NeighborTable, popularity: number[], k = 10): BasketRec[] {
  const items = [...new Set(basket)].sort((a, b) => a - b);
  const inBasket = new Set(items);
  const scores = new Map<number, number>();
  const best = new Map<number, [number, number]>(); // j -> [sim, i]
  for (const i of items) {
    for (const [j, s] of neighbors.get(i) ?? []) {
      if (inBasket.has(j)) continue;
      scores.set(j, (scores.get(j) ?? 0) + s);
      const cur = best.get(j);
      if (cur === undefined || s > cur[0] || (s === cur[0] && i < cur[1])) best.set(j, [s, i]);
    }
  }
  const ranked = [...scores.entries()]
    .filter(([, v]) => v > 0)
    .sort((a, b) => (a[1] !== b[1] ? (b[1] > a[1] ? 1 : -1) : a[0] - b[0]))
    .slice(0, k)
    .map(([j]) => j);
  const out: Omit<BasketRec, 'rank'>[] = ranked.map((j) => ({ product_id: j, score: scores.get(j)!, source: 'item_cf', because_of: best.get(j)![1] }));
  const taken = new Set([...items, ...ranked]);
  for (const p of popularity) {
    if (out.length >= k) break;
    if (!taken.has(p)) {
      out.push({ product_id: p, score: 0, source: 'popularity_fallback', because_of: null });
      taken.add(p);
    }
  }
  return out.map((r, idx) => ({ ...r, rank: idx + 1 }));
}

/** Per-basket-item similarity to a recommended product, in the same order as the score sum. */
export function contributionsFor(productId: number, basket: number[], neighbors: NeighborTable): { from: number; sim: number }[] {
  const items = [...new Set(basket)].sort((a, b) => a - b);
  const out: { from: number; sim: number }[] = [];
  for (const i of items) {
    if (i === productId) continue;
    const hit = (neighbors.get(i) ?? []).find(([j]) => j === productId);
    if (hit) out.push({ from: i, sim: hit[1] });
  }
  return out;
}

/** How much each basket item drives the current list: recommendations it contributes to, and those it leads. */
export function basketItemInfluence(basket: number[], recs: BasketRec[], neighbors: NeighborTable) {
  const res = new Map<number, { contributes: number; leads: number; simSum: number }>();
  for (const i of new Set(basket)) res.set(i, { contributes: 0, leads: 0, simSum: 0 });
  for (const r of recs) {
    if (r.source !== 'item_cf') continue;
    for (const c of contributionsFor(r.product_id, basket, neighbors)) {
      const e = res.get(c.from)!;
      e.contributes += 1;
      e.simSum += c.sim;
    }
    if (r.because_of !== null) res.get(r.because_of)!.leads += 1;
  }
  return res;
}
