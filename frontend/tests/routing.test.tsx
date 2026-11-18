import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { routes } from '../src/app/App';
import { DataProvider } from '../src/data/DataContext';
import { fetcherFrom, realFiles } from './fixtures';

const fetcher = fetcherFrom(realFiles());

function renderApp(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <DataProvider fetcher={fetcher}>
      <RouterProvider router={router} />
    </DataProvider>,
  );
  return router;
}

afterEach(() => vi.restoreAllMocks());

describe('client-side navigation', () => {
  it('Home → Compare via the side-by-side link keeps working when scrollTo returns a Promise (regression)', async () => {
    // newer browsers return a Promise from scrollTo; returning it from an effect crashed React on route change
    vi.spyOn(window, 'scrollTo').mockImplementation((() => Promise.resolve()) as unknown as typeof window.scrollTo);
    const user = userEvent.setup();
    const router = renderApp('/');
    await user.click(await screen.findByRole('link', { name: '기본 방식과 나란히 보기 →' }));
    expect(router.state.location.pathname + router.state.location.search).toBe('/compare?c=D01&m=M3_B');
    expect(await screen.findByRole('heading', { level: 1, name: '추천 방식 비교' })).toBeInTheDocument();
    await user.click(screen.getAllByRole('link', { name: '추천 체험' })[0]!);
    expect(await screen.findByRole('heading', { level: 1, name: /다음 장바구니에 담길 상품을/ })).toBeInTheDocument();
  });

  it.each([
    ['/playground', '장바구니로 추천받기'],
    ['/about', '데이터와 평가'],
    ['/no-such-page', '페이지를 찾을 수 없습니다'],
  ])('%s renders its page', async (path, title) => {
    renderApp(path);
    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument();
  });
});
