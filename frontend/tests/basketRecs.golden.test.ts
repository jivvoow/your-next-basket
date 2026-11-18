// Python ↔ JavaScript golden test (D-002 7.5, Phase 4-8).
// tests/golden/playground_cases.json is written by the Python export from
// ynb.recommend.session.recommend_for_basket. The JS port must reproduce every case EXACTLY
// (same products, order, sources, contributors and bit-identical float scores).
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeAll, describe, expect, it } from 'vitest';
import { loadVerifiedData } from '../src/data/loader';
import type { AppData } from '../src/data/types';
import { basketItemInfluence, contributionsFor, recommendForBasket, type NeighborTable } from '../src/lib/basketRecs';
import { fetcherFrom, realFiles } from './fixtures';

interface Golden {
  dataset: string;
  rules: string;
  k: number;
  neighbors_subset: Record<string, [number, number][]>;
  popularity_head: number[];
  cases: { basket: number[]; expected: { product_id: number; score: number; source: string; because_of: number | null; rank: number }[] }[];
}

const golden: Golden = JSON.parse(readFileSync(resolve(__dirname, '..', '..', 'tests', 'golden', 'playground_cases.json'), 'utf-8'));
const subset: NeighborTable = new Map(Object.entries(golden.neighbors_subset).map(([k, v]) => [Number(k), v]));

let data: AppData;
beforeAll(async () => {
  data = await loadVerifiedData(fetcherFrom(realFiles()));
});

describe('golden file', () => {
  it('is the synthetic reference with enough cases', () => {
    expect(golden.dataset).toBe('synthetic');
    expect(golden.rules).toBe('ynb.recommend.session.recommend_for_basket');
    expect(golden.cases.length).toBeGreaterThanOrEqual(30);
    expect(golden.cases.some((c) => c.basket.length === 0)).toBe(true);
    expect(golden.cases.some((c) => c.expected.some((r) => r.source === 'popularity_fallback'))).toBe(true);
  });
});

describe.each([
  ['the golden neighbor subset', () => ({ nb: subset, pop: golden.popularity_head })],
  ['the full neighbors.json the app serves', () => ({ nb: data.neighbors, pop: data.popularity })],
])('JS reproduces every Python case from %s', (_label, src) => {
  it.each(golden.cases.map((c, i) => [i, c] as const))('case %i', (_i, c) => {
    const { nb, pop } = src();
    const got = recommendForBasket(c.basket, nb, pop, golden.k);
    expect(got).toEqual(c.expected); // product, rank, source, contributor AND exact score
  });
});

describe('reference rules (same toy case as tests/test_serving_export.py)', () => {
  const nb: NeighborTable = new Map([
    [1, [[10, 0.5], [11, 0.2]]],
    [2, [[10, 0.25], [12, 0.2], [1, 0.9]]],
    [3, []],
  ]);
  it('sums, breaks ties by smaller id, excludes the basket and fills from popularity', () => {
    const out = recommendForBasket([2, 1], nb, [1, 13, 14, 15], 5);
    expect(out.map((r) => r.product_id)).toEqual([10, 11, 12, 13, 14]);
    expect(out[0]!.score).toBeCloseTo(0.75, 12);
    expect(out[0]!.because_of).toBe(1);
    expect(out.map((r) => r.source)).toEqual(['item_cf', 'item_cf', 'item_cf', 'popularity_fallback', 'popularity_fallback']);
    expect(out.map((r) => r.rank)).toEqual([1, 2, 3, 4, 5]);
    expect(recommendForBasket([], nb, [5, 6], 2)[0]!.source).toBe('popularity_fallback');
  });
  it('duplicate basket entries count once', () => {
    expect(recommendForBasket([1, 1, 2], nb, [], 5)).toEqual(recommendForBasket([2, 1], nb, [], 5));
  });
  it('per-item contributions add up to the score in the same order', () => {
    const c = contributionsFor(10, [2, 1], nb);
    expect(c).toEqual([{ from: 1, sim: 0.5 }, { from: 2, sim: 0.25 }]);
    const out = recommendForBasket([2, 1], nb, [], 5);
    expect(c.reduce((a, x) => a + x.sim, 0)).toBe(out[0]!.score);
  });
});

describe('contributions on the real table', () => {
  it('sum exactly to every golden score and the contributor is the largest one', () => {
    for (const c of golden.cases)
      for (const r of c.expected.filter((x) => x.source === 'item_cf')) {
        const parts = contributionsFor(r.product_id, c.basket, data.neighbors);
        expect(parts.reduce((a, x) => a + x.sim, 0)).toBe(r.score);
        const top = Math.max(...parts.map((p) => p.sim));
        expect(parts.find((p) => p.sim === top)!.from).toBe(r.because_of);
      }
  });
  it('influence counts match the list', () => {
    const basket = golden.cases.find((c) => c.basket.length >= 3)!.basket;
    const recs = recommendForBasket(basket, data.neighbors, data.popularity);
    const inf = basketItemInfluence(basket, recs, data.neighbors);
    const leads = [...inf.values()].reduce((a, v) => a + v.leads, 0);
    expect(leads).toBe(recs.filter((r) => r.source === 'item_cf').length);
  });
});
