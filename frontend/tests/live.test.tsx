import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { loadVerifiedData } from '../src/data/loader';
import type { AppData, RecItem } from '../src/data/types';
import { checkLive, fetchLive, LiveRejected, type FetchLike } from '../src/lib/liveApi';
import { HomeView } from '../src/pages/Home';
import { fetcherFrom, realFiles } from './fixtures';

let data: AppData;
beforeAll(async () => {
  data = await loadVerifiedData(fetcherFrom(realFiles()));
});

const live = (items: RecItem[]) => items.map((x) => ({ ...structuredClone(x), provenance: 'LIVE' as const }));
/** What server/app.py answers for a customer (same records as the snapshot, provenance LIVE). */
function serverBody(id = 'D01') {
  const r = data.recs[id]!;
  return { dataset: 'synthetic', demo_id: id, instance: 'test', timing_ms: { m1: 1, m0: 1, m2: 1 }, repeat: { M1: live(r.repeat.M1), M0: live(r.repeat.M0) }, discovery: { M2_cosine: live(r.discovery.M2_cosine) } };
}
const ok = (body: unknown): FetchLike => async () => ({ ok: true, status: 200, json: async () => body });
const c0 = () => data.customers[0]!;

describe('checkLive — LIVE lists are shown only when they pass every check', () => {
  it('accepts the server answer', () => {
    const l = checkLive(serverBody(), data, c0());
    expect(l.M1).toHaveLength(10);
    expect(l.M2_cosine.every((x) => x.provenance === 'LIVE')).toBe(true);
  });

  it.each([
    ['not synthetic', (b: ReturnType<typeof serverBody>) => void ((b as { dataset: string }).dataset = 'instacart'), /dataset/],
    ['another customer', (b: ReturnType<typeof serverBody>) => void (b.demo_id = 'D02'), /another customer/],
    ['model version', (b: ReturnType<typeof serverBody>) => void (b.repeat.M1[0]!.model_version = 'M1-000000000000'), /model_version/],
    ['provenance', (b: ReturnType<typeof serverBody>) => void (b.discovery.M2_cosine[3]!.provenance = 'PRECOMPUTED' as 'LIVE'), /provenance/],
    ['rank', (b: ReturnType<typeof serverBody>) => void (b.repeat.M0[2]!.rank = 9), /rank/],
    ['reason text', (b: ReturnType<typeof serverBody>) => void (b.repeat.M1[0]!.reason = '조작된 이유'), /reason check/],
    ['unknown product', (b: ReturnType<typeof serverBody>) => void (b.discovery.M2_cosine[0]!.product_id = 999999), /unknown product/],
    ['different list', (b: ReturnType<typeof serverBody>) => void ([b.repeat.M1[0]!.product_id, b.repeat.M1[1]!.product_id] = [b.repeat.M1[1]!.product_id, b.repeat.M1[0]!.product_id]), /reason check|differs/],
    ['short list', (b: ReturnType<typeof serverBody>) => void b.discovery.M2_cosine.pop(), /9 items/],
    ['missing list', (b: ReturnType<typeof serverBody>) => void delete (b.repeat as Partial<typeof b.repeat>).M0, /M0 missing/],
  ])('rejects: %s', (_, mutate, msg) => {
    const b = serverBody();
    mutate(b);
    expect(() => checkLive(b, data, c0())).toThrow(msg);
  });
});

describe('fetchLive — every failure rejects (the page keeps the precomputed lists)', () => {
  it('HTTP error, network error, invalid JSON and timeout', async () => {
    await expect(fetchLive('http://api', data, c0(), { fetchImpl: async () => ({ ok: false, status: 503, json: async () => ({}) }) })).rejects.toThrow('HTTP 503');
    await expect(fetchLive('http://api', data, c0(), { fetchImpl: async () => Promise.reject(new TypeError('Failed to fetch')) })).rejects.toThrow(/request failed/);
    await expect(fetchLive('http://api', data, c0(), { fetchImpl: async () => ({ ok: true, status: 200, json: async () => Promise.reject(new SyntaxError('bad json')) }) })).rejects.toBeInstanceOf(LiveRejected);
    const hang: FetchLike = (_u, { signal }) => new Promise((_r, rej) => signal.addEventListener('abort', () => rej(new DOMException('aborted', 'AbortError'))));
    await expect(fetchLive('http://api', data, c0(), { fetchImpl: hang, timeoutMs: 30 })).rejects.toThrow(/timeout after 30 ms/);
  });

  it('asks the right URL', async () => {
    const f = vi.fn(ok(serverBody()));
    await fetchLive('http://api.example', data, c0(), { fetchImpl: f });
    expect(f.mock.calls[0]![0]).toBe('http://api.example/api/recommendations/D01');
  });
});

const renderHome = (fetchImpl: FetchLike) =>
  render(
    <MemoryRouter>
      <HomeView data={data} live={{ base: 'http://api', fetchImpl }} />
    </MemoryRouter>,
  );
const modelButton = (name: RegExp) => within(screen.getByRole('group', { name: '추천 방식' })).getByRole('button', { name });

describe('Home with the server (D-018 A)', () => {
  it('shows LIVE M1 / M0 / M2, keeps M3-B precomputed', async () => {
    const user = userEvent.setup();
    const { container } = renderHome(async (url) => ({ ok: true, status: 200, json: async () => serverBody(url.split('/').pop()) }));
    await waitFor(() => expect(container.querySelector('[data-live]')).toHaveAttribute('data-live', 'live'));
    expect(screen.getByTestId('repeat-provenance')).toHaveAttribute('data-provenance', 'LIVE');
    expect(screen.getByTestId('repeat-provenance').dataset.modelVersion).toMatch(/^M1-/);
    expect(screen.getByTestId('disc-provenance')).toHaveAttribute('data-provenance', 'LIVE');
    expect(screen.getByTestId('disc-provenance').dataset.modelVersion).toMatch(/^M2_cosine-/);
    await user.click(modelButton(/구매 패턴 AI/));
    expect(screen.getByTestId('repeat-provenance')).toHaveAttribute('data-provenance', 'PRECOMPUTED');
    expect(screen.getByTestId('repeat-provenance').dataset.modelVersion).toMatch(/^M3_B-/);
    await user.click(modelButton(/인기 상품 기반/));
    expect(screen.getByTestId('repeat-provenance')).toHaveAttribute('data-provenance', 'LIVE');
    expect(screen.getByTestId('repeat-provenance').dataset.modelVersion).toMatch(/^M0-/);
  });

  it.each([
    ['server error', async () => ({ ok: false, status: 500, json: async () => ({}) })],
    ['network error', async () => Promise.reject(new TypeError('Failed to fetch'))],
    ['tampered answer', async () => ({ ok: true, status: 200, json: async () => ({ ...serverBody(), repeat: { ...serverBody().repeat, M1: serverBody().repeat.M1.map((x) => ({ ...x, score: x.score + 1 })) } }) })],
  ] as [string, FetchLike][])('falls back to the precomputed lists on %s (same records, PRECOMPUTED shown)', async (_, f) => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const { container } = renderHome(f);
    await waitFor(() => expect(container.querySelector('[data-live]')).toHaveAttribute('data-live', 'fallback'));
    expect(screen.getByTestId('repeat-provenance')).toHaveAttribute('data-provenance', 'PRECOMPUTED');
    expect(screen.getByTestId('repeat-provenance').dataset.modelVersion).toMatch(/^M1-/);
    const labels = Array.from(document.querySelectorAll('#repeat [aria-label$="이유 자세히 보기"]')).map((el) => el.getAttribute('aria-label'));
    expect(labels).toHaveLength(10);
    expect(labels[0]).toBe(`1위 ${data.products.get(data.recs.D01!.repeat.M1[0]!.product_id)!.name}, 이유 자세히 보기`);
    expect(warn).toHaveBeenCalled();
    warn.mockRestore();
  });

  it('without VITE_API_URL nothing is requested', () => {
    const f = vi.fn(ok(serverBody()));
    const { container } = render(
      <MemoryRouter>
        <HomeView data={data} live={{ base: null, fetchImpl: f }} />
      </MemoryRouter>,
    );
    expect(container.querySelector('[data-live]')).toHaveAttribute('data-live', 'off');
    expect(f).not.toHaveBeenCalled();
  });
});
