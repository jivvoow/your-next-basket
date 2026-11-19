import type { ModelKey, RepeatModel, Segment, Source } from '../data/types';

/** D-023: user-facing names first, technical names as secondary labels. */
export const MODEL_INFO: Record<ModelKey, { name: string; code: string; desc: string; short: string }> = {
  M1: {
    name: '구매 습관 기반',
    code: 'M1 · 기본',
    short: '내가 과거에 무엇을 얼마나 자주, 얼마나 최근에 샀는지를 바탕으로 다시 살 상품을 추천해요.',
    desc: '이 고객이 지난 주문에서 자주, 그리고 최근에 산 상품일수록 위에 놓습니다. 가장 단순하고 설명하기 쉬운 방식이라 기본으로 사용합니다.',
  },
  M3_B: {
    name: '구매 패턴 AI',
    code: 'M3-B · LightGBM 모델',
    short: '구매 습관에 재구매율·함께 구매·주문 주기 같은 여러 신호를 결합해 학습한 모델이 추천해요.',
    desc: '구매 습관에 상품의 재구매율, 함께 구매하는 상품, 주문 주기 같은 신호를 더해 학습한 모델이 순서를 다시 매깁니다. 이유는 점수를 높인 요인으로 보여줍니다.',
  },
  M0: {
    name: '인기 상품 기반',
    code: 'M0 · 기준선',
    short: '전체 고객에게 많이 팔린 상품을 그대로 추천해요. 모든 고객에게 같은 목록이에요.',
    desc: '모든 고객에게 같은 목록입니다. 개인화가 어떤 차이를 만드는지 비교하기 위한 기준선입니다.',
  },
  M2_cosine: {
    name: '함께 구매하는 상품',
    code: 'M2 · 코사인 유사도',
    short: '자주 사는 상품과 함께 담기는, 아직 사 보지 않은 상품을 추천해요.',
    desc: '아직 사 본 적 없는 상품 중, 이 고객이 자주 사는 상품과 함께 담기는 상품을 골랐습니다.',
  },
};

export const REPEAT_MODELS: RepeatModel[] = ['M1', 'M3_B', 'M0'];

export const SEGMENTS: { key: Segment; label: string; desc: string }[] = [
  { key: 'loyal', label: '자주 사는 단골', desc: '반복 구매가 많은 고객' },
  { key: 'explorer', label: '새로운 걸 찾는 고객', desc: '익숙한 상품과 새 상품을 함께 고르는 고객' },
  { key: 'short', label: '이제 막 시작한 고객', desc: '구매 이력이 짧은 고객' },
  { key: 'long', label: '오래 이용한 고객', desc: '주문 횟수가 많은 고객' },
];

/** User-facing page names (one place, so a rename touches nav, headings and links together). */
export const PAGE_NAMES = {
  home: '추천 체험',
  playground: '장바구니로 추천받기',
  compare: '추천 방식 비교',
  about: '데이터와 평가',
} as const;

export const SOURCE_TAG: Record<Source, { label: string; tone: 'sage' | 'muted' | 'dashed' }> = {
  personal: { label: '다시 구매', tone: 'sage' },
  item_cf: { label: '함께 구매', tone: 'sage' },
  popularity: { label: '인기 상품', tone: 'muted' },
  popularity_fallback: { label: '보충 · 인기 상품', tone: 'dashed' },
};

/** Display names for M3-B feature ids (labels only; values come from the artifact). */
export const FEATURE_LABEL: Record<string, string> = {
  up_m1_score: '구매 습관 점수',
  up_freq_ratio: '주문 포함 비율',
  up_freq: '구매 횟수',
  up_orders_since_last: '마지막 구매 시점',
  ctx_up_days_since_last: '마지막 구매 후 경과',
  ctx_up_gap_ratio: '평소 재구매 간격 대비',
  cf_score: '함께 구매 점수',
  cf_rank: '함께 구매 순위',
  p_popularity: '상품 인기도',
  p_repeat_buyer_rate: '재구매 고객 비율',
};

/** User-facing customer name ("고객 7"). The internal demo id (D07) stays in data, URLs and tests only. */
export function customerLabel(demoId: string): string {
  return `고객 ${Number(demoId.replace(/\D/g, ''))}`;
}
