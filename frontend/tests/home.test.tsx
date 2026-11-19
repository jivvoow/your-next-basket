import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeAll, describe, expect, it } from 'vitest';
import { DataProvider } from '../src/data/DataContext';
import { loadVerifiedData } from '../src/data/loader';
import type { AppData } from '../src/data/types';
import { customerLabel } from '../src/lib/models';
import { shortReason } from '../src/lib/reasons';
import Home, { HomeView } from '../src/pages/Home';
import { fetcherFrom, realFiles, withJson } from './fixtures';

let data: AppData;
beforeAll(async () => {
  data = await loadVerifiedData(fetcherFrom(realFiles()));
});

const renderHome = () =>
  render(
    <MemoryRouter>
      <HomeView data={data} />
    </MemoryRouter>,
  );

const modelButton = (name: RegExp) => within(screen.getByRole('group', { name: '추천 방식' })).getByRole('button', { name });

describe('Home — model switch keeps list, reasons and version in sync', () => {
  it.each([
    ['M1', /구매 습관 기반/],
    ['M3_B', /구매 패턴 AI/],
    ['M0', /인기 상품 기반/],
  ] as const)('%s: each card opens the record reason and the manifest version', async (key, label) => {
    const user = userEvent.setup();
    renderHome();
    if (key !== 'M1') await user.click(modelButton(label));
    expect(modelButton(label)).toHaveAttribute('aria-pressed', 'true');

    const recs = data.recs.D01!.repeat[key];
    const version = data.manifest.models[key]!.model_version;
    expect(screen.getByTestId('repeat-provenance')).toHaveAttribute('data-model-version', version);

    for (const r of recs.slice(0, 5)) {
      const name = data.products.get(r.product_id)!.name;
      const card = screen.getByRole('button', { name: `${r.rank}위 ${name}, 이유 자세히 보기` });
      await user.click(card);
      const dialog = await screen.findByRole('dialog');
      expect(within(dialog).getByTestId('detail-reason').textContent).toBe(r.reason);
      expect(within(dialog).getByTestId('detail-version')).toHaveAttribute('data-model-version', version);
      await user.keyboard('{Escape}');
      await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
      expect(card).toHaveFocus(); // focus returns to the card that opened the panel
    }
  });

  it('summarises what changed after a switch and shows the M1≈M3 note only for M3-B', async () => {
    const user = userEvent.setup();
    renderHome();
    expect(screen.queryByText(data.metricsNotes[1]!)).toBeNull();
    await user.click(modelButton(/구매 패턴 AI/));
    expect(screen.getByTestId('change-summary')).toHaveTextContent('‘구매 습관 기반’ 대비');
    expect(screen.getByText(data.metricsNotes[1]!)).toBeInTheDocument();
  });
});

describe('Home — all 10 items stay in sync across customers and models', () => {
  it('cards/rows show each record in rank order with its short reason and version, for one customer per segment', async () => {
    const user = userEvent.setup();
    renderHome();
    await user.click(within(document.getElementById('repeat')!).getByRole('button', { name: /Top 10 전체 보기/ }));
    for (const seg of ['자주 사는 단골', '새로운 걸 찾는 고객', '이제 막 시작한 고객', '오래 이용한 고객']) {
      await user.click(within(screen.getByRole('group', { name: '고객 유형' })).getByRole('button', { name: new RegExp(seg) }));
      const shownName = screen.getByTestId('profile-title').textContent!.match(/고객 \d+/)![0];
      const id = data.customers.find((c) => customerLabel(c.demo_id) === shownName)!.demo_id;
      for (const [key, label] of [['M1', /구매 습관 기반/], ['M3_B', /구매 패턴 AI/], ['M0', /인기 상품 기반/]] as const) {
        await user.click(modelButton(label));
        const recs = data.recs[id]!.repeat[key];
        const expected = recs.map((r) => `${r.rank}위 ${data.products.get(r.product_id)!.name}, 이유 자세히 보기`);
        // the list cross-fades when the customer changes: wait for the new customer's items
        await waitFor(() => expect(Array.from(document.querySelectorAll('#repeat [aria-label$="이유 자세히 보기"]')).map((el) => el.getAttribute('aria-label'))).toEqual(expected));
        const shown = Array.from(document.querySelectorAll('#repeat [aria-label$="이유 자세히 보기"]'));
        shown.forEach((el, i) => expect(el.textContent).toContain(shortReason(recs[i]!.reason)));
        expect(screen.getByTestId('repeat-provenance')).toHaveAttribute('data-model-version', data.manifest.models[key]!.model_version);
      }
    }
  });

  it('links to the side-by-side comparison for the current customer and model', async () => {
    const user = userEvent.setup();
    renderHome();
    expect(screen.getByRole('link', { name: '기본 추천과 비교하기 →' })).toHaveAttribute('href', '/compare?c=D01&m=M3_B');
    await user.click(modelButton(/인기 상품 기반/));
    expect(screen.getByRole('link', { name: '기본 추천과 비교하기 →' })).toHaveAttribute('href', '/compare?c=D01&m=M0');
  });
});

describe('Home — customer selection labels (UX 2026-11-18)', () => {
  it('shows the question, four selectable types, and the selected customer in one line without internal ids', async () => {
    const user = userEvent.setup();
    renderHome();
    expect(screen.getByRole('heading', { name: '어떤 고객의 추천을 볼까요?' })).toBeInTheDocument();
    const group = screen.getByRole('group', { name: '고객 유형' });
    const types = within(group).getAllByRole('button');
    expect(types).toHaveLength(4);
    expect(types[0]).toHaveAttribute('aria-pressed', 'true');
    expect(types[2]).toHaveTextContent('이제 막 시작한 고객');
    expect(types[2]).toHaveTextContent('구매 이력이 짧은 고객');
    const c = data.customers[0]!;
    const name = customerLabel(c.demo_id);
    expect(name).toBe(`고객 ${Number(c.demo_id.slice(1))}`);
    expect(screen.getByTestId('profile-title')).toHaveTextContent(
      `${name} · 자주 사는 단골 · 주문 ${c.n_past_orders}회 · 평균 주문 간격 ${c.median_interval_days}일`,
    );
    expect(screen.getByTestId('repeat-title')).toHaveTextContent(`${name}의 다음 장바구니 추천`);
    expect(screen.getByTestId('repeat-context')).toHaveTextContent(`지난 주문 ${c.n_past_orders}회`);
    const firstFrequent = data.products.get(c.frequent_items[0]!.product_id)!.name;
    expect(screen.getByTestId('profile-frequent')).toHaveTextContent(`자주 산 상품: ${firstFrequent}`);
    // no stat cards, no internal ids (D01…) anywhere in the rendered text
    expect(screen.queryByText('지금까지 주문')).toBeNull();
    expect(document.body.textContent).not.toMatch(/D\d{2}/);
    await user.click(types[3]!);
    expect(types[3]).toHaveAttribute('aria-pressed', 'true');
    expect(types[0]).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByTestId('profile-title')).toHaveTextContent('오래 이용한 고객');
  });

  it('prev/next customer buttons (only in the selection area) change the customer, title and list', async () => {
    const user = userEvent.setup();
    renderHome();
    const loyal = data.customers.filter((c) => c.segment === 'loyal');
    const next = screen.getAllByRole('button', { name: '자주 사는 단골의 다음 고객 보기' });
    expect(next).toHaveLength(1); // the hero is static
    await user.click(next[0]!);
    expect(screen.getByTestId('profile-title')).toHaveTextContent(customerLabel(loyal[1]!.demo_id));
    expect(screen.getByTestId('repeat-title')).toHaveTextContent(`${customerLabel(loyal[1]!.demo_id)}의 다음 장바구니 추천`);
    const first = data.recs[loyal[1]!.demo_id]!.repeat.M1[0]!;
    await waitFor(() => expect(document.querySelector('#repeat [aria-label$="이유 자세히 보기"]')!.getAttribute('aria-label')).toBe(`1위 ${data.products.get(first.product_id)!.name}, 이유 자세히 보기`));
    await user.click(screen.getByRole('button', { name: '자주 사는 단골의 이전 고객 보기' }));
    await user.click(screen.getByRole('button', { name: '자주 사는 단골의 이전 고객 보기' }));
    expect(screen.getByTestId('profile-title')).toHaveTextContent(`${customerLabel(loyal[loyal.length - 1]!.demo_id)} ·`); // wraps around
  });

  it('hero preview shows the selected customer, model and the same Top 3 as the list, and follows changes', async () => {
    const user = userEvent.setup();
    renderHome();
    const hero = () => screen.getByTestId('hero-preview');
    const names = () => within(hero()).getAllByRole('listitem').map((li) => `${li.lastElementChild!.textContent}${li.querySelector('svg')!.getAttribute('aria-label')}`);
    const expectTop3 = (id: string, key: 'M1' | 'M3_B' | 'M0') =>
      data.recs[id]!.repeat[key].slice(0, 3).map((r, i) => `${i + 1}위${data.products.get(r.product_id)!.name} 패키지 그래픽`);
    const loyal = data.customers.filter((c) => c.segment === 'loyal');
    expect(hero()).toHaveTextContent(`${customerLabel(loyal[0]!.demo_id)} · 자주 사는 단골`);
    expect(hero()).toHaveTextContent('구매 습관 기반');
    expect(hero()).toHaveTextContent(`지난 주문 ${loyal[0]!.n_past_orders}회`);
    expect(names()).toEqual(expectTop3(loyal[0]!.demo_id, 'M1'));
    await user.click(screen.getByRole('button', { name: '자주 사는 단골의 다음 고객 보기' }));
    expect(hero()).toHaveTextContent(customerLabel(loyal[1]!.demo_id));
    await waitFor(() => expect(names()).toEqual(expectTop3(loyal[1]!.demo_id, 'M1')));
    await user.click(modelButton(/구매 패턴 AI/));
    await waitFor(() => expect(names()).toEqual(expectTop3(loyal[1]!.demo_id, 'M3_B')));
    await user.click(modelButton(/인기 상품 기반/));
    await waitFor(() => expect(hero()).toHaveTextContent('기준선'));
  });

  it('model buttons explain themselves (description attached for hover / focus / screen readers)', () => {
    renderHome();
    const m3 = modelButton(/구매 패턴 AI/);
    const tip = document.getElementById(m3.getAttribute('aria-describedby')!)!;
    expect(tip).toHaveTextContent('여러 신호를 결합');
    expect(m3).toHaveTextContent('M3-B · LightGBM');
    expect(screen.getByRole('button', { name: '추천 방식 설명 보기' })).toBeInTheDocument();
  });
});

describe('Home — compare toggle', () => {
  it('is OFF by default and shows hits only when turned on', async () => {
    const user = userEvent.setup();
    renderHome();
    const toggle = screen.getByRole('checkbox', { name: '고객이 실제로 샀는지 확인하기' });
    expect(toggle).not.toBeChecked();
    expect(screen.queryAllByText('✓ 실제로 담았어요')).toHaveLength(0);
    await user.click(toggle);
    const hits = new Set(data.customers[0]!.next_basket.map((x) => x.product_id));
    const expected = data.recs.D01!.repeat.M1.filter((r) => hits.has(r.product_id)).length;
    expect(screen.getByTestId('hit-summary')).toHaveTextContent(`추천 10개 중 ${expected}개`);
  });
});

describe('Home — keyboard', () => {
  it('model buttons and the Top 10 expander work with the keyboard', async () => {
    const user = userEvent.setup();
    renderHome();
    modelButton(/구매 습관 기반/).focus();
    await user.tab();
    expect(modelButton(/구매 패턴 AI/)).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(modelButton(/구매 패턴 AI/)).toHaveAttribute('aria-pressed', 'true');

    const more = within(document.getElementById('repeat')!).getByRole('button', { name: /Top 10 전체 보기/ });
    expect(more).toHaveAttribute('aria-expanded', 'false');
    more.focus();
    await user.keyboard(' ');
    expect(more).toHaveAttribute('aria-expanded', 'true');
  });
});

describe('Home gate — never renders unverified recommendations', () => {
  it('shows the blocking screen and no product when verification fails', async () => {
    const tampered = withJson(realFiles(), 'recommendations.json', (o) => (o.by_customer.D01.repeat.M1[0].reason = '조작된 이유'), false);
    render(
      <MemoryRouter>
        <DataProvider fetcher={fetcherFrom(tampered)}>
          <Home />
        </DataProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText('추천 데이터를 확인할 수 없어 화면을 표시하지 않습니다.')).toBeInTheDocument();
    expect(screen.queryByText('조작된 이유')).toBeNull();
    expect(screen.queryByText('그래놀라')).toBeNull();
    expect(screen.queryAllByRole('button', { name: /이유 자세히 보기/ })).toHaveLength(0);
  });

  it('shows the load-error screen with retry when a file is missing', async () => {
    const f = realFiles();
    f.delete('neighbors.json');
    render(
      <MemoryRouter>
        <DataProvider fetcher={fetcherFrom(f)}>
          <Home />
        </DataProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText('데이터를 불러오지 못했습니다.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '다시 시도' })).toBeInTheDocument();
  });
});
