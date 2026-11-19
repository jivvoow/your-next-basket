import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeAll, describe, expect, it } from 'vitest';
import { REASON_HIDDEN } from '../src/components/ProductCard';
import { loadVerifiedData } from '../src/data/loader';
import type { AppData, ModelKey, RecItem } from '../src/data/types';
import { shortReason } from '../src/lib/reasons';
import { m1ScoreBounds, objectParticle, renderM0, renderM1, renderM2, verifyReason } from '../src/lib/verifyReason';
import { HomeView } from '../src/pages/Home';
import { fetcherFrom, realFiles, withJson } from './fixtures';

let data: AppData;
beforeAll(async () => {
  data = await loadVerifiedData(fetcherFrom(realFiles()));
});

const ctxFor = (cid: string, model: ModelKey) => {
  const customer = data.customers.find((c) => c.demo_id === cid)!;
  return { data, customer, model, m1ByProduct: new Map(data.recs[cid]!.repeat.M1.map((x) => [x.product_id, x])), lambda: 0.9 };
};
const tweak = (it: RecItem, patch: Partial<RecItem> & { reason_detail?: Partial<RecItem['reason_detail']> }): RecItem => ({
  ...it,
  ...patch,
  reason_detail: { ...it.reason_detail, ...(patch.reason_detail ?? {}) },
});

describe('objectParticle (same rule as Python explain.object_particle)', () => {
  it.each([
    ['베이컨', '을'], ['햄', '을'], ['유기농 버터', '를'], ['그래놀라', '를'], ['아보카도', '를'],
    ['생수 1', '을'], ['생수 2', '를'], ['생수 10', '을'], ['Milk', '을(를)'], ['', '을(를)'],
  ])('%s → %s', (w, p) => expect(objectParticle(w)).toBe(p));
});

describe('every exported reason passes the browser check', () => {
  it('no record of the 24 customers × 4 models is hidden', () => {
    expect(data.reasonIssues.size).toBe(0);
  });
  it('templates reproduce the artifact sentences exactly', () => {
    let n = 0;
    for (const r of Object.values(data.recs)) {
      for (const it of r.repeat.M1.filter((x) => x.source === 'personal')) {
        const d = it.reason_detail;
        expect(renderM1(d.n_orders!, d.freq!, d.orders_since_last!, it.score)).toBe(it.reason);
        n++;
      }
      for (const it of r.repeat.M0) expect(renderM0(it.reason_detail.pop_rank!, it.reason_detail.pop_count!)).toBe(it.reason);
      for (const it of r.discovery.M2_cosine) {
        expect(renderM2(data.products.get(it.reason_detail.because_of!)!.name, it.reason_detail.because_share!, it.score)).toBe(it.reason);
        expect(it.reason).not.toContain('을(를)');
      }
    }
    expect(n).toBeGreaterThan(200);
  });
  it('M1 score bounds contain every exported M1 score', () => {
    for (const r of Object.values(data.recs))
      for (const it of r.repeat.M1.filter((x) => x.source === 'personal')) {
        const d = it.reason_detail;
        const [lo, hi] = m1ScoreBounds(d.n_orders!, d.freq!, d.orders_since_last!, d.lambda!);
        expect(it.score).toBeGreaterThanOrEqual(lo - 1e-9);
        expect(it.score).toBeLessThanOrEqual(hi + 1e-9);
      }
  });
});

describe('inconsistent reasons are detected', () => {
  it('M1: text, counts or a score outside the possible range', () => {
    const it0 = data.recs.D01!.repeat.M1[0]!;
    const c = ctxFor('D01', 'M1');
    expect(verifyReason(it0, c)).toEqual([]);
    expect(verifyReason(tweak(it0, { reason: it0.reason.replace('9번 구매', '10번 구매') }), c).length).toBeGreaterThan(0);
    expect(verifyReason(tweak(it0, { score: 99 }), c).join()).toMatch(/outside/);
    expect(verifyReason(tweak(it0, { reason_detail: { freq: 30 } }), c).join()).toMatch(/out of range/);
    expect(verifyReason(tweak(it0, { reason_detail: { lambda: 0.8 } }), c).join()).toMatch(/lambda/);
  });
  it('M2: wrong particle, share or contributing product', () => {
    const it0 = data.recs.D01!.discovery.M2_cosine[0]!;
    const c = ctxFor('D01', 'M2_cosine');
    expect(verifyReason(it0, c)).toEqual([]);
    expect(verifyReason(tweak(it0, { reason: it0.reason.replace("'를", "'을(를)") }), c).length).toBeGreaterThan(0);
    expect(verifyReason(tweak(it0, { reason_detail: { because_share: 0.5 } }), c).length).toBeGreaterThan(0);
    expect(verifyReason(tweak(it0, { reason_detail: { because_of: it0.product_id } }), c).join()).toMatch(/itself/);
    const bought = data.customers[0]!.frequent_items[0]!.product_id;
    expect(verifyReason(tweak(it0, { product_id: bought }), c).join()).toMatch(/already bought/);
  });
  it('M3-B: SHAP sum, order of contributions, sentence count, M1 cross-check', () => {
    const it0 = data.recs.D01!.repeat.M3_B[0]!;
    const c = ctxFor('D01', 'M3_B');
    expect(verifyReason(it0, c)).toEqual([]);
    expect(verifyReason(tweak(it0, { score: it0.score + 0.01 }), c).join()).toMatch(/!= score/);
    const cs = it0.reason_detail.top_contributions!;
    expect(verifyReason(tweak(it0, { reason_detail: { top_contributions: [...cs].reverse() } }), c).join()).toMatch(/descending/);
    expect(verifyReason(tweak(it0, { reason: it0.reason.split(' · ')[0]! }), c).join()).toMatch(/segments/);
    expect(verifyReason(tweak(it0, { reason: it0.reason.replace('9번 구매', '8번 구매') }), c).join()).toMatch(/M1 record/);
  });
  it('M0: rank or count that does not match', () => {
    const it0 = data.recs.D01!.repeat.M0[0]!;
    const c = ctxFor('D01', 'M0');
    expect(verifyReason(it0, c)).toEqual([]);
    expect(verifyReason(tweak(it0, { reason_detail: { pop_rank: 2 } }), c).length).toBeGreaterThan(0);
    expect(verifyReason(tweak(it0, { reason_detail: { pop_count: 1 } }), c).join()).toMatch(/text/);
  });
});

describe('Home hides a reason that fails the check (even when the file hash is consistent)', () => {
  it('card and detail panel show no reason, the rest of the list is unchanged', async () => {
    const files = withJson(realFiles(), 'recommendations.json', (o) => {
      o.by_customer.D01.repeat.M1[0].reason = '최근 18번 주문 중 18번 구매 · 마지막 구매는 직전 주문 · 최근성 가중 추천 점수 4.95';
    }, true);
    const tampered = await loadVerifiedData(fetcherFrom(files));
    expect(tampered.reasonIssues.size).toBe(1);
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <HomeView data={tampered} />
      </MemoryRouter>,
    );
    const card = screen.getByRole('button', { name: '1위 그래놀라, 이유 자세히 보기' });
    expect(card).toHaveTextContent(REASON_HIDDEN);
    expect(screen.queryByText(/18번 중 18번|18번 구매/)).toBeNull();
    const second = tampered.recs.D01!.repeat.M1[1]!;
    expect(screen.getByRole('button', { name: `2위 ${tampered.products.get(second.product_id)!.name}, 이유 자세히 보기` })).toHaveTextContent(shortReason(second.reason));
    await user.click(card);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByTestId('detail-reason-hidden')).toBeInTheDocument();
    expect(within(dialog).queryByTestId('detail-reason')).toBeNull();
    expect(within(dialog).queryByText('지난 주문')).toBeNull();
  });
});

describe('detail panel: score note, provenance and version for every model', () => {
  it('shows them for M2 discovery too', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <HomeView data={data} />
      </MemoryRouter>,
    );
    const it0 = data.recs.D01!.discovery.M2_cosine[0]!;
    await user.click(screen.getByRole('button', { name: `1위 ${data.products.get(it0.product_id)!.name}, 이유 자세히 보기` }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByTestId('detail-reason').textContent).toBe(it0.reason);
    expect(within(dialog).getByTestId('score-note')).toHaveTextContent('살 확률을 뜻하지 않습니다');
    expect(within(dialog).getByTestId('detail-version')).toHaveAttribute('data-provenance', 'PRECOMPUTED');
    expect(within(dialog).getByText(/미리 계산해 두었어요/)).toBeInTheDocument();
    expect(within(dialog).getByTestId('detail-version')).toHaveAttribute('data-model-version', data.manifest.models.M2_cosine!.model_version);
  });
});
