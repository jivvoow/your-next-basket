import { render, screen, within } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { describe, expect, it } from 'vitest';
import { routes } from '../src/app/App';
import { DataProvider } from '../src/data/DataContext';
import { fetcherFrom, realFiles } from './fixtures';

const renderAbout = () =>
  render(
    <DataProvider fetcher={fetcherFrom(realFiles())}>
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: ['/about'] })} />
    </DataProvider>,
  );

describe('/about — data and evaluation page (wireframe §6)', () => {
  it('has the seven sections in order, no "coming soon" text', async () => {
    renderAbout();
    await screen.findByRole('heading', { level: 1, name: '데이터와 평가' });
    const h2 = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent);
    expect(h2).toEqual(['왜 합성 데이터인가', '합성 데이터는 어떻게 만들었나', '추천은 어떻게 만드나', '어떻게 평가했나', '결과를 어떻게 읽나', '한계와 다음 연구', '기술 구성']);
    expect(screen.queryByText(/준비 중/)).toBeNull();
  });

  it('explains the three provenance labels and links to the synthetic metrics', async () => {
    renderAbout();
    const sec = (await screen.findByRole('heading', { name: '추천은 어떻게 만드나' })).closest('section')!;
    for (const p of ['LIVE', 'PRECOMPUTED', 'BROWSER']) expect(within(sec).getByText(p)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /합성 데이터 평가 수치 보기/ })).toHaveAttribute('href', '/compare');
  });

  it('shows the verified manifest versions once the data is loaded', async () => {
    renderAbout();
    const v = await screen.findByTestId('about-versions');
    expect(v).toHaveTextContent('synthetic-v1');
    expect(v).toHaveTextContent(/M1-[0-9a-f]{12}/);
  });
});
