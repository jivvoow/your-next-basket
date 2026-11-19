import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { beforeAll, describe, expect, it } from 'vitest';
import { DataProvider } from '../src/data/DataContext';
import { loadVerifiedData } from '../src/data/loader';
import type { AppData, RecItem } from '../src/data/types';
import { ciVerdict, sideBySide } from '../src/lib/compare';
import Compare, { CompareView } from '../src/pages/Compare';
import { fetcherFrom, readJson, realFiles, withJson } from './fixtures';

let data: AppData;
beforeAll(async () => {
  data = await loadVerifiedData(fetcherFrom(realFiles()));
});

const it_ = (product_id: number, rank: number) => ({ product_id, rank }) as RecItem;

describe('sideBySide', () => {
  it('counts overlap, same rank, changed rank and only-in-other', () => {
    const s = sideBySide([it_(1, 1), it_(2, 2), it_(3, 3)], [it_(1, 1), it_(3, 2), it_(9, 3)]);
    expect(s).toMatchObject({ overlap: 2, sameRank: 1, rankChanged: 1, onlyOther: 1 });
    expect(s.base.map((r) => r.otherRank)).toEqual([1, null, 2]);
    expect(s.other.map((r) => r.move.kind)).toEqual(['same', 'up', 'new']);
  });
  it('is consistent with the real artifacts for every customer', () => {
    for (const c of data.customers) {
      const r = data.recs[c.demo_id]!.repeat;
      for (const t of ['M3_B', 'M0'] as const) {
        const s = sideBySide(r.M1, r[t]);
        expect(s.overlap + s.onlyOther).toBe(r[t].length);
        expect(s.sameRank + s.rankChanged).toBe(s.overlap);
        expect(s.base.filter((x) => x.otherRank === null).length).toBe(r.M1.length - s.overlap);
      }
    }
  });
});

describe('ciVerdict', () => {
  it('claims a difference only when the interval excludes 0', () => {
    expect(ciVerdict({ mean: 0.2, lo: 0.1, hi: 0.3, n_users: 1 })).toBe('higher');
    expect(ciVerdict({ mean: -0.2, lo: -0.3, hi: -0.1, n_users: 1 })).toBe('lower');
    expect(ciVerdict({ mean: 0.01, lo: -0.01, hi: 0.03, n_users: 1 })).toBe('inconclusive');
  });
});

function LocationProbe() {
  const l = useLocation();
  return <output data-testid="loc">{l.search}</output>;
}

const renderAt = (url: string) =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route
          path="/compare"
          element={
            <>
              <CompareView data={data} />
              <LocationProbe />
            </>
          }
        />
      </Routes>
    </MemoryRouter>,
  );

describe('/compare page', () => {
  it('shows metrics exactly as in metrics.json', () => {
    renderAt('/compare');
    const raw = readJson(realFiles(), 'metrics.json');
    for (const mk of ['M0', 'M1', 'M3_B', 'M2_cosine_discovery'])
      for (const k of ['ndcg@10', 'recall@10', 'recall_repeat@10', 'recall_new@10']) {
        const c = raw.models[mk].overall[k];
        expect(screen.getByTestId(`m-${mk}-${k}`).textContent).toBe(`${c.mean.toFixed(3)} [${c.lo.toFixed(3)}–${c.hi.toFixed(3)}]`);
      }
  });

  it('labels M3-B − M1 as inconclusive and M1 − M0 as higher (from the paired intervals)', () => {
    renderAt('/compare');
    expect(screen.getByTestId('p-M3_B - M1-ndcg@10')).toHaveTextContent('구분할 수 없음');
    expect(screen.getByTestId('p-M1 - M0-ndcg@10')).toHaveTextContent('앞이 더 높음');
  });

  it('reads customer and model from the URL and lists both Top 10s', () => {
    renderAt('/compare?c=D19&m=M0');
    expect(screen.getByRole('combobox', { name: '고객' })).toHaveValue('D19');
    const group = screen.getByRole('group', { name: '비교할 방식' });
    expect(within(group).getByRole('button', { name: /인기 상품 기반/ })).toHaveAttribute('aria-pressed', 'true');
    const r = data.recs.D19!.repeat;
    const base = screen.getByRole('list', { name: '구매 습관 기반 Top 10' });
    const other = screen.getByRole('list', { name: '인기 상품 기반 Top 10' });
    expect(within(base).getAllByRole('listitem')).toHaveLength(r.M1.length);
    expect(within(other).getAllByRole('listitem')).toHaveLength(r.M0.length);
    expect(within(other).getAllByRole('listitem')[0]).toHaveTextContent(data.products.get(r.M0[0]!.product_id)!.name);
    const s = sideBySide(r.M1, r.M0);
    expect(screen.getByTestId('sbs-summary')).toHaveTextContent(`겹치는 상품 ${s.overlap}/10`);
  });

  it('falls back to safe defaults for unknown URL values', () => {
    renderAt('/compare?c=XX&m=M2_cosine');
    expect(screen.getByRole('combobox', { name: '고객' })).toHaveValue(data.customers[0]!.demo_id);
    expect(within(screen.getByRole('group', { name: '비교할 방식' })).getByRole('button', { name: /구매 패턴 AI/ })).toHaveAttribute('aria-pressed', 'true');
  });

  it('updates the URL when customer or model changes, and shows answers only when asked', async () => {
    const user = userEvent.setup();
    renderAt('/compare?c=D01&m=M3_B');
    await user.selectOptions(screen.getByRole('combobox', { name: '고객' }), 'D07');
    await user.click(within(screen.getByRole('group', { name: '비교할 방식' })).getByRole('button', { name: /인기 상품 기반/ }));
    expect(screen.getByTestId('loc').textContent).toBe('?c=D07&m=M0');
    expect(screen.queryByTestId('sbs-hits')).toBeNull();
    await user.click(screen.getByRole('checkbox', { name: '고객이 실제로 샀는지 확인하기' }));
    expect(screen.getByTestId('sbs-hits')).toBeInTheDocument();
  });
});

describe('/compare gate', () => {
  it('shows no metrics when verification fails', async () => {
    const tampered = withJson(realFiles(), 'metrics.json', (o) => (o.models.M1.overall['ndcg@10'].mean = 0.99), false);
    render(
      <MemoryRouter initialEntries={['/compare']}>
        <DataProvider fetcher={fetcherFrom(tampered)}>
          <Compare />
        </DataProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText('추천 데이터를 확인할 수 없어 화면을 표시하지 않습니다.')).toBeInTheDocument();
    expect(screen.queryByTestId('metrics-table')).toBeNull();
    expect(screen.queryByText(/0\.990/)).toBeNull();
  });
});
