import type { CI, RecItem } from '../data/types';
import { rankMove, type Move } from './reasons';

export interface BaseRow {
  item: RecItem;
  /** rank of the same product in the other list, or null if it is not there */
  otherRank: number | null;
}
export interface OtherRow {
  item: RecItem;
  move: Move;
}
export interface SideBySide {
  base: BaseRow[];
  other: OtherRow[];
  overlap: number;
  sameRank: number;
  rankChanged: number;
  onlyOther: number;
}

/** Same customer, two models: align by product and summarise the differences (no new scores). */
export function sideBySide(base: RecItem[], other: RecItem[]): SideBySide {
  const baseRank = new Map(base.map((r) => [r.product_id, r.rank]));
  const otherRank = new Map(other.map((r) => [r.product_id, r.rank]));
  const both = other.filter((r) => baseRank.has(r.product_id));
  return {
    base: base.map((item) => ({ item, otherRank: otherRank.get(item.product_id) ?? null })),
    other: other.map((item) => ({ item, move: rankMove(item, baseRank) })),
    overlap: both.length,
    sameRank: both.filter((r) => baseRank.get(r.product_id) === r.rank).length,
    rankChanged: both.filter((r) => baseRank.get(r.product_id) !== r.rank).length,
    onlyOther: other.length - both.length,
  };
}

export type Verdict = 'higher' | 'lower' | 'inconclusive';

/** Paired bootstrap interval of (A − B): a difference is claimed only when the interval excludes 0. */
export function ciVerdict(ci: CI): Verdict {
  if (ci.lo > 0) return 'higher';
  if (ci.hi < 0) return 'lower';
  return 'inconclusive';
}

export const fmt3 = (x: number) => x.toFixed(3);
export const fmtSigned = (x: number) => (x > 0 ? '+' : x < 0 ? '−' : '±') + Math.abs(x).toFixed(3);
export const pct = (x: number, d = 1) => `${(x * 100).toFixed(d)}%`;
