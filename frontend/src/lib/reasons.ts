import type { RecItem } from '../data/types';

/**
 * Card display rule (docs/design-system.md §6): split the artifact reason on " · ",
 * drop segments that are the raw score, and drop parentheticals. Text is only removed,
 * never written; the detail panel always shows the original `reason`.
 */
export function shortReason(reason: string): string {
  return reason
    .split(' · ')
    .filter((s) => !/^(최근성 가중 )?추천 점수/.test(s))
    // only a space-separated "(...)" is a parenthetical; "을(를)" attached to a word is kept
    .map((s) => s.replace(/\s+\([^)]*\)/g, ''))
    .join(' · ');
}

export type Move = { kind: 'none' } | { kind: 'same' } | { kind: 'up' | 'down'; by: number } | { kind: 'new' };

export function rankMove(item: RecItem, prevRank: Map<number, number> | null): Move {
  if (!prevRank) return { kind: 'none' };
  const before = prevRank.get(item.product_id);
  if (before === undefined) return { kind: 'new' };
  if (before > item.rank) return { kind: 'up', by: before - item.rank };
  if (before < item.rank) return { kind: 'down', by: item.rank - before };
  return { kind: 'same' };
}

export function moveLabel(m: Move): string {
  switch (m.kind) {
    case 'up':
      return `▲ ${m.by}`;
    case 'down':
      return `▼ ${m.by}`;
    case 'new':
      return '새로 들어옴';
    case 'same':
      return '같은 순위';
    default:
      return '';
  }
}

export function moveAria(m: Move): string {
  switch (m.kind) {
    case 'up':
      return `순위 ${m.by}단계 상승`;
    case 'down':
      return `순위 ${m.by}단계 하락`;
    case 'new':
      return '새로 들어온 상품';
    case 'same':
      return '순위 변동 없음';
    default:
      return '';
  }
}

export interface ChangeSummary {
  moved: number;
  added: number;
  removed: number[];
}

export function changeSummary(list: RecItem[], prev: RecItem[]): ChangeSummary {
  const prevRank = new Map(prev.map((r) => [r.product_id, r.rank]));
  const now = new Set(list.map((r) => r.product_id));
  return {
    moved: list.filter((r) => prevRank.has(r.product_id) && prevRank.get(r.product_id) !== r.rank).length,
    added: list.filter((r) => !prevRank.has(r.product_id)).length,
    removed: prev.filter((r) => !now.has(r.product_id)).map((r) => r.product_id),
  };
}
