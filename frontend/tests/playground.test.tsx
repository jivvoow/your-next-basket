import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { beforeAll, describe, expect, it } from 'vitest';
import { BasketRecList, FALLBACK_REASON } from '../src/components/playground/BasketRecList';
import { DataProvider } from '../src/data/DataContext';
import { loadVerifiedData } from '../src/data/loader';
import type { AppData } from '../src/data/types';
import { contributionsFor, recommendForBasket } from '../src/lib/basketRecs';
import { withParticle } from '../src/lib/korean';
import { parseBasketParam, PRESETS, resolvePreset, searchProducts } from '../src/lib/playground';
import Playground, { PlaygroundView } from '../src/pages/Playground';
import { fetcherFrom, realFiles, withJson } from './fixtures';

let data: AppData;
beforeAll(async () => {
  data = await loadVerifiedData(fetcherFrom(realFiles()));
});
const name = (id: number) => data.products.get(id)!.name;

function Loc() {
  const l = useLocation();
  return <output data-testid="loc">{l.search}</output>;
}
const renderAt = (url = '/playground') =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route
          path="/playground"
          element={
            <>
              <PlaygroundView data={data} />
              <Loc />
            </>
          }
        />
      </Routes>
    </MemoryRouter>,
  );
const shownRecs = () => screen.queryAllByTestId('pg-rec').map((li) => li.textContent ?? '');
const basketList = () => screen.queryByRole('list', { name: '장바구니 상품' });

describe('playground helpers', () => {
  it('every preset product exists in the synthetic catalog', () => {
    for (const p of PRESETS) expect(resolvePreset(p.names, data.products)).toHaveLength(p.names.length);
  });
  it('search ignores spaces, filters by category and ranks by popularity', () => {
    const r = searchProducts(data.products, '파스타소스', null);
    expect(r.length).toBeGreaterThan(0);
    expect(r.every((p) => p.name.replace(/\s/g, '').includes('파스타소스'))).toBe(true);
    expect(r.map((p) => p.popularity_rank)).toEqual([...r.map((p) => p.popularity_rank)].sort((a, b) => a - b));
    const dep = data.products.get(238)!.department_id;
    expect(searchProducts(data.products, '', dep).every((p) => p.department_id === dep)).toBe(true);
    expect(searchProducts(data.products, '없는상품이름', null)).toEqual([]);
  });
  it('basket URL parameter keeps order and drops duplicates and unknown ids', () => {
    expect(parseBasketParam('261,238,261,999999,abc', data.products)).toEqual([261, 238]);
    expect(parseBasketParam(null, data.products)).toEqual([]);
  });
  it('와/과 follows the final consonant', () => {
    expect(withParticle('스파게티면')).toBe('과');
    expect(withParticle('식빵')).toBe('과');
    expect(withParticle('주방세제')).toBe('와');
    expect(withParticle('Milk')).toBe('와(과)');
  });
});

describe('/playground', () => {
  it('starts empty with guidance and the three example baskets', () => {
    renderAt();
    expect(screen.getByTestId('basket-empty')).toBeInTheDocument();
    expect(screen.getByTestId('recs-empty')).toBeInTheDocument();
    for (const p of PRESETS) expect(screen.getByRole('button', { name: p.label })).toBeInTheDocument();
    expect(screen.getByTestId('pg-provenance')).toHaveTextContent('브라우저에서 바로 계산했어요 · 데이터 검증을 마쳤어요');
    expect(screen.getByTestId('pg-provenance')).toHaveAttribute('data-provenance', 'BROWSER');
    expect(screen.getByTestId('pg-provenance')).toHaveAttribute('data-model-version', data.manifest.models.M2_cosine!.model_version);
  });

  it.each(PRESETS.map((p) => [p.label, p] as const))('preset “%s” shows exactly the reference recommendations with reasons and contributions', async (_l, preset) => {
    const user = userEvent.setup();
    renderAt();
    await user.click(screen.getByRole('button', { name: preset.label }));
    const ids = resolvePreset(preset.names, data.products);
    expect(screen.getByTestId('loc').textContent).toBe(`?b=${ids.join('%2C')}`);
    expect(within(basketList()!).getAllByRole('listitem')).toHaveLength(ids.length);
    const expected = recommendForBasket(ids, data.neighbors, data.popularity, 10);
    const rows = screen.getAllByTestId('pg-rec');
    expect(rows).toHaveLength(10);
    rows.forEach((row, i) => {
      const r = expected[i]!;
      expect(row).toHaveTextContent(`${r.rank}위 ${name(r.product_id)}`);
      const reason = within(row).getByTestId('pg-reason').textContent;
      if (r.source === 'item_cf') {
        const x = name(r.because_of!);
        expect(reason).toBe(`‘${x}’${withParticle(x)} 함께 구매되는 경향이 가장 큼`);
        const bars = within(row).getByTestId('pg-contrib');
        for (const c of contributionsFor(r.product_id, ids, data.neighbors)) expect(bars).toHaveTextContent(`${name(c.from)}`);
        expect(bars).toHaveTextContent(`유사도 합계 ${r.score.toFixed(3)}`);
      } else expect(reason).toBe(FALLBACK_REASON);
    });
  });

  it('adding from the recommendations updates basket, URL and list; remove and clear work', async () => {
    const user = userEvent.setup();
    renderAt('/playground?b=238,261');
    const first = recommendForBasket([238, 261], data.neighbors, data.popularity)[0]!;
    await user.click(screen.getByRole('button', { name: `${name(first.product_id)} 장바구니에 담기` }));
    expect(screen.getByTestId('loc').textContent).toBe(`?b=238%2C261%2C${first.product_id}`);
    expect(shownRecs().some((t) => t.includes(`1위 ${name(first.product_id)}`))).toBe(false);
    const now = recommendForBasket([238, 261, first.product_id], data.neighbors, data.popularity);
    expect(screen.getAllByTestId('pg-rec')[0]).toHaveTextContent(`1위 ${name(now[0]!.product_id)}`);
    await user.click(screen.getByRole('button', { name: `${name(238)} 빼기` }));
    expect(screen.getByTestId('loc').textContent).toBe(`?b=261%2C${first.product_id}`);
    await user.click(screen.getByRole('button', { name: '비우기' }));
    expect(screen.getByTestId('loc').textContent).toBe('');
    expect(screen.getByTestId('recs-empty')).toBeInTheDocument();
  });

  it('shows per-item influence for the basket', async () => {
    renderAt('/playground?b=238,261');
    const recs = recommendForBasket([238, 261], data.neighbors, data.popularity);
    const leads238 = recs.filter((r) => r.because_of === 238).length;
    expect(screen.getByTestId('influence-238')).toHaveTextContent(`가장 큰 근거 ${leads238}개`);
  });

  it('search: results, add with the keyboard, already-added state, and no-result message', async () => {
    const user = userEvent.setup();
    renderAt();
    const box = screen.getByRole('searchbox', { name: '상품 이름이나 카테고리로 찾기' });
    await user.click(box);
    await user.keyboard('식빵');
    const results = screen.getByRole('list', { name: '검색 결과' });
    const btn = within(results).getByRole('button', { name: '식빵 담기' });
    btn.focus();
    await user.keyboard('{Enter}');
    expect(within(basketList()!).getByText('식빵')).toBeInTheDocument();
    expect(within(results).getByRole('button', { name: '식빵 (담김)' })).toBeDisabled();
    await user.clear(box);
    await user.keyboard('없는상품이름');
    expect(screen.getByTestId('search-empty')).toHaveTextContent('‘없는상품이름’에 맞는 상품이 없어요');
  });

  it('category filter narrows the results', async () => {
    const user = userEvent.setup();
    renderAt();
    const dep = data.products.get(345)!; // 주방세제
    await user.selectOptions(screen.getByRole('combobox', { name: '카테고리' }), String(dep.department_id));
    const n = searchProducts(data.products, '', dep.department_id).length;
    expect(screen.getByTestId('search-count')).toHaveTextContent(`${n}개 중`);
  });

  it('explains when no related product is found (all fallback)', () => {
    const empty = { ...data, neighbors: new Map() };
    const recs = recommendForBasket([238], empty.neighbors, data.popularity);
    render(<BasketRecList data={empty} basket={[238]} recs={recs} onAdd={() => {}} full={false} />);
    expect(screen.getByTestId('recs-no-related')).toBeInTheDocument();
    expect(screen.getAllByTestId('pg-reason').every((e) => e.textContent === FALLBACK_REASON)).toBe(true);
  });
});

describe('/playground gate', () => {
  it('does not render when neighbors.json fails verification', async () => {
    const tampered = withJson(realFiles(), 'neighbors.json', (o) => (o.neighbors['238'][0][1] = 0.999), false);
    render(
      <MemoryRouter initialEntries={['/playground?b=238']}>
        <DataProvider fetcher={fetcherFrom(tampered)}>
          <Playground />
        </DataProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText('추천 데이터를 확인할 수 없어 화면을 표시하지 않습니다.')).toBeInTheDocument();
    expect(screen.queryAllByTestId('pg-rec')).toHaveLength(0);
  });
  it('rejects a neighbor table that points outside the catalog, even with a matching hash', async () => {
    const tampered = withJson(realFiles(), 'neighbors.json', (o) => (o.neighbors['238'][0][0] = 999999), true);
    await expect(loadVerifiedData(fetcherFrom(tampered))).rejects.toThrow(/bad neighbor of 238/);
  });
});
