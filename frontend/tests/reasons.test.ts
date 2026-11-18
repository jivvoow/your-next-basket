import { describe, expect, it } from 'vitest';
import type { RecItem } from '../src/data/types';
import { changeSummary, moveLabel, rankMove, shortReason } from '../src/lib/reasons';
import { readJson, realFiles } from './fixtures';

describe('shortReason only removes text', () => {
  it('M1: drops the score segment', () => {
    expect(shortReason('최근 18번 주문 중 9번 구매 · 마지막 구매는 직전 주문 · 최근성 가중 추천 점수 4.95')).toBe('최근 18번 주문 중 9번 구매 · 마지막 구매는 직전 주문');
  });
  it('M2: drops the score segment and the parenthetical share', () => {
    expect(shortReason("'유기농 버터'을(를) 구매한 고객이 함께 구매 (이 상품 추천 점수 중 9% 기여) · 추천 점수 8.859")).toBe("'유기농 버터'을(를) 구매한 고객이 함께 구매");
  });
  it('M3-B unchanged; M0 loses only the parenthetical', () => {
    expect(shortReason('최근 18번 주문 중 9번 구매 · 주문의 50%에 포함')).toBe('최근 18번 주문 중 9번 구매 · 주문의 50%에 포함');
    expect(shortReason('전체 고객 구매 순위 1위 (학습 고객 2,641건 주문에 포함)')).toBe('전체 고객 구매 순위 1위');
  });
  it('every word of the short form appears in the original', () => {
    const r = '최근 7번 주문 중 2번 구매 · 마지막 구매는 3번 전 주문 · 최근성 가중 추천 점수 1.20';
    for (const w of shortReason(r).split(/\s+/)) expect(r).toContain(w);
  });
});

describe('shortReason on every real artifact reason', () => {
  it('keeps the first segment start and never adds text', () => {
    const recs = readJson(realFiles(), 'recommendations.json').by_customer as Record<string, Record<string, Record<string, RecItem[]>>>;
    let n = 0;
    for (const c of Object.values(recs))
      for (const sec of Object.values(c))
        for (const items of Object.values(sec))
          for (const r of items) {
            const s = shortReason(r.reason);
            expect(s.length).toBeGreaterThan(0);
            expect(r.reason.startsWith(s.split(' · ')[0]!.slice(0, 8))).toBe(true);
            for (const w of s.split(/\s+/)) expect(r.reason).toContain(w);
            expect(s).not.toMatch(/추천 점수 \d/);
            n++;
          }
    expect(n).toBe(24 * 4 * 10);
  });
});

const item = (product_id: number, rank: number) => ({ product_id, rank }) as RecItem;

describe('rank changes', () => {
  const prev = [item(1, 1), item(2, 2), item(3, 3)];
  const now = [item(2, 1), item(1, 2), item(4, 3)];
  const pr = new Map(prev.map((r) => [r.product_id, r.rank]));
  it('marks up / down / new', () => {
    expect(moveLabel(rankMove(now[0]!, pr))).toBe('▲ 1');
    expect(moveLabel(rankMove(now[1]!, pr))).toBe('▼ 1');
    expect(moveLabel(rankMove(now[2]!, pr))).toBe('새로 들어옴');
    expect(rankMove(now[0]!, null).kind).toBe('none');
  });
  it('summarises moved / added / removed', () => {
    expect(changeSummary(now, prev)).toEqual({ moved: 2, added: 1, removed: [3] });
  });
});
