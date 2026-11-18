// Phase 4-7: browser-side reason <-> number consistency (defence in depth).
// The Python export already re-derives every reason independently (src/ynb/serving/verify_reasons.py)
// and fails on any mismatch. Here we repeat what the artifacts alone allow: re-render the sentence
// from `reason_detail` + `score` with the same templates, and check value ranges / SHAP sums.
// An item with problems keeps its place in the list, but its reason is NOT shown.

import type { AppData, Customer, ModelKey, RecItem } from '../data/types';
import { FEATURE_LABEL } from './models';

const DIGIT_HAS_FINAL: Record<string, boolean> = { '0': true, '1': true, '2': false, '3': true, '4': false, '5': false, '6': true, '7': true, '8': true, '9': false };

/** Same rule as ynb.models.explain.object_particle. */
export function objectParticle(word: string): string {
  const w = word.trimEnd();
  const ch = w.slice(-1);
  if (!ch) return '을(를)';
  const code = ch.charCodeAt(0);
  if (code >= 0xac00 && code <= 0xd7a3) return (code - 0xac00) % 28 ? '을' : '를';
  if (ch in DIGIT_HAS_FINAL) return DIGIT_HAS_FINAL[ch] ? '을' : '를';
  return '을(를)';
}

export const renderM1 = (n: number, freq: number, osl: number, score: number) =>
  `최근 ${n}번 주문 중 ${freq}번 구매 · 마지막 구매는 ${osl === 1 ? '직전 주문' : `${osl}번 전 주문`} · 최근성 가중 추천 점수 ${score.toFixed(2)}`;

export const renderM2 = (label: string, share: number, score: number) =>
  `'${label}'${objectParticle(label)} 구매한 고객이 함께 구매 (이 상품 추천 점수 중 ${(share * 100).toFixed(0)}% 기여) · 추천 점수 ${score.toFixed(3)}`;

export const renderM0 = (rank: number, count: number) => `전체 고객 구매 순위 ${rank}위 (학습 고객 ${count.toLocaleString('en-US')}건 주문에 포함)`;

const M1_FALLBACK = '개인화 추천이 부족해 많이 구매된 상품으로 채움';
const M2_FALLBACK = '연관 상품이 부족해 많이 구매된 상품으로 채움';
const M3_NONE = '여러 신호의 결합으로 높은 점수 (단일 주요 이유 없음)';

const isNum = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x);
const isInt = (x: unknown): x is number => Number.isInteger(x);

/** Bounds of Σ λ^(n−o) over `freq` purchases with the latest one `osl` orders ago (orders 1..n). */
export function m1ScoreBounds(n: number, freq: number, osl: number, lam: number): [number, number] {
  let hi = 0;
  for (let j = 0; j < freq; j++) hi += lam ** (osl - 1 + j); // the other purchases as recent as possible
  let lo = lam ** (osl - 1);
  for (let j = 0; j < freq - 1; j++) lo += lam ** (n - 1 - j); // the other purchases as old as possible
  return [lo, hi];
}

interface Ctx {
  data: AppData;
  customer: Customer;
  model: ModelKey;
  /** M1 records of the same customer, for cross-checking M3's "최근 N번 주문 중 k번 구매" */
  m1ByProduct: Map<number, RecItem>;
  lambda: number | null;
}

export function verifyReason(item: RecItem, ctx: Ctx): string[] {
  const p: string[] = [];
  const d = item.reason_detail;
  const { data, model } = ctx;
  if (!isNum(item.score)) p.push('score is not a finite number');
  if (!['PRECOMPUTED', 'LIVE', 'BROWSER'].includes(item.provenance)) p.push(`unknown provenance ${item.provenance}`);

  if (item.source === 'popularity_fallback') {
    if (item.reason !== M1_FALLBACK) p.push('fallback reason text differs');
    return p;
  }

  if (model === 'M1') {
    const { n_orders: n, freq, orders_since_last: osl, lambda: lam } = d;
    if (!isInt(n) || !isInt(freq) || !isInt(osl) || !isNum(lam)) return [...p, 'M1 detail incomplete'];
    if (ctx.lambda !== null && lam !== ctx.lambda) p.push(`M1 lambda ${lam} != manifest ${ctx.lambda}`);
    if (!(freq >= 1 && freq <= n && osl >= 1 && osl <= n - freq + 1)) p.push('M1 counts out of range');
    else {
      const [lo, hi] = m1ScoreBounds(n, freq, osl, lam);
      if (item.score < lo - 1e-9 || item.score > hi + 1e-9) p.push(`M1 score ${item.score} outside [${lo}, ${hi}]`);
    }
    if (item.reason !== renderM1(n, freq, osl, item.score)) p.push('M1 reason text does not match its detail/score');
  } else if (model === 'M0') {
    const { pop_rank: r, pop_count: c } = d;
    if (!isInt(r) || !isInt(c)) return [...p, 'M0 detail incomplete'];
    if (r !== item.rank) p.push('M0 pop_rank != rank');
    if (data.products.get(item.product_id)?.popularity_rank !== r) p.push('M0 pop_rank != catalog popularity_rank');
    if (item.reason !== renderM0(r, c)) p.push('M0 reason text does not match its detail');
  } else if (model === 'M2_cosine') {
    if (item.source !== 'item_cf') {
      if (item.reason !== M2_FALLBACK) p.push('M2 fallback reason text differs');
      return p;
    }
    const { because_of: b, because_share: s } = d;
    if (!isInt(b) || !isNum(s)) return [...p, 'M2 detail incomplete'];
    const label = data.products.get(b)?.name;
    if (!label) return [...p, `M2 because_of ${b} not in catalog`];
    if (b === item.product_id) p.push('M2 because_of is the recommended product itself');
    if (!(s > 0 && s <= 1) || !(item.score > 0)) p.push('M2 share/score out of range');
    const known = new Set([...ctx.customer.frequent_items.map((x) => x.product_id), ...ctx.customer.recent_orders.flatMap((o) => o.items)]);
    if (known.has(item.product_id)) p.push('M2 recommends a product the customer already bought');
    if (item.reason !== renderM2(label, s, item.score)) p.push('M2 reason text does not match its detail/score');
  } else if (model === 'M3_B') {
    const cs = d.top_contributions;
    if (!Array.isArray(cs) || !isNum(d.base_value) || !isNum(d.contrib_sum)) return [...p, 'M3 detail incomplete'];
    if (Math.abs(d.base_value + d.contrib_sum - item.score) > 1e-5) p.push('M3 base_value + contributions != score');
    if (cs.some((c) => !(c.value > 0) || !(c.feature in FEATURE_LABEL))) p.push('M3 listed contribution not positive or unknown feature');
    if (cs.some((c, i) => i > 0 && c.value > cs[i - 1]!.value)) p.push('M3 contributions not in descending order');
    const segs = item.reason.split(' · ');
    if (cs.length === 0 ? item.reason !== M3_NONE : segs.length !== cs.length) p.push('M3 reason segments != listed contributions');
    // cross-check the M1-score sentence with the M1 record of the same product, when present
    const i = cs.findIndex((c) => c.feature === 'up_m1_score');
    const m1 = ctx.m1ByProduct.get(item.product_id);
    if (i >= 0 && m1 && m1.source === 'personal') {
      const want = `최근 ${m1.reason_detail.n_orders}번 주문 중 ${m1.reason_detail.freq}번 구매`;
      if (segs[i] !== want) p.push('M3 purchase-count sentence disagrees with the M1 record');
    }
  }
  return p;
}

/** Runs every check once at load. Key: the record object itself (records are never copied). */
export function verifyAllReasons(data: AppData): Map<RecItem, string[]> {
  const issues = new Map<RecItem, string[]>();
  const lamRaw = data.manifest.models.M1?.params?.lambda;
  const lambda = typeof lamRaw === 'number' ? lamRaw : null;
  for (const customer of data.customers) {
    const r = data.recs[customer.demo_id]!;
    const m1ByProduct = new Map(r.repeat.M1.map((x) => [x.product_id, x]));
    const lists: [ModelKey, RecItem[]][] = [['M1', r.repeat.M1], ['M3_B', r.repeat.M3_B], ['M0', r.repeat.M0], ['M2_cosine', r.discovery.M2_cosine]];
    for (const [model, items] of lists)
      for (const item of items) {
        const p = verifyReason(item, { data, customer, model, m1ByProduct, lambda });
        if (p.length) issues.set(item, p);
      }
  }
  return issues;
}
