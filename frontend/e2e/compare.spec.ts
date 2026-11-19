import { expect, expectNoHorizontalOverflow, nameOf, readData, recs, test } from './fixtures';

test('URL selects customer and model; both Top 10 lists render', async ({ page }) => {
  await page.goto('/compare?c=D19&m=M0');
  await expect(page.getByRole('combobox', { name: '고객' })).toHaveValue('D19');
  await expect(page.getByRole('group', { name: '비교할 방식' }).getByRole('button', { name: /인기 상품 기반/ })).toHaveAttribute('aria-pressed', 'true');
  const other = page.getByRole('list', { name: '인기 상품 기반 Top 10' }).getByRole('listitem');
  await expect(other).toHaveCount(10);
  await expect(other.first()).toContainText(nameOf(recs.D19!.repeat.M0![0]!.product_id));
  await expectNoHorizontalOverflow(page);
});

test('changing customer and model updates the URL', async ({ page }) => {
  await page.goto('/compare');
  await page.getByRole('combobox', { name: '고객' }).selectOption('D07');
  await page.getByRole('group', { name: '비교할 방식' }).getByRole('button', { name: /인기 상품 기반/ }).click();
  await expect(page).toHaveURL(/\/compare\?c=D07&m=M0$/);
  await expect(page.getByTestId('sbs-summary')).toContainText('고객 7');
});

test('evaluation summary: plain headline and bars from metrics.json, no cherry-picking', async ({ page }) => {
  await page.goto('/compare');
  const d = readData('metrics.json');
  const m = d.models;
  await expect(page.getByRole('heading', { level: 2, name: '개인화 추천은 인기순 추천보다 고객이 실제로 구매할 상품을 더 잘 맞혔어요' })).toBeVisible();
  for (const key of ['M1', 'M3_B', 'M0']) await expect(page.getByTestId(`bar-${key}`)).toContainText(m[key].overall['ndcg@10'].mean.toFixed(3));
  const oneIn = (x: number) => Math.round(1 / x);
  await expect(page.getByTestId('summary-text')).toContainText(`${oneIn(m.M1.overall['recall@10'].mean)}개 중 1개꼴`);
  // 구매 패턴 AI vs 구매 습관 기반 is inconclusive on synthetic data, and the summary must say so
  await expect(page.getByTestId('summary-text')).toContainText('차이가 뚜렷하지 않았어요');
  await expect(page.getByTestId('summary-discovery')).toContainText(`${(m.M2_cosine_discovery.overall['recall_new@10'].mean * 100).toFixed(1)}%`);
  // details are folded by default
  const more = page.getByRole('button', { name: '상세 지표 보기' });
  await expect(more).toHaveAttribute('aria-expanded', 'false');
  await expect(page.getByTestId('metrics-table')).not.toBeInViewport();
  expect(d.dataset).toBe('synthetic');
});

test('metrics are shown exactly as in metrics.json', async ({ page }) => {
  await page.goto('/compare');
  await page.getByRole('button', { name: '상세 지표 보기' }).click();
  await expect(page.getByTestId('metrics-table')).toBeVisible();
  const m = readData('metrics.json').models;
  for (const key of ['M0', 'M1', 'M3_B', 'M2_cosine_discovery'])
    for (const k of ['ndcg@10', 'recall@10']) {
      const c = m[key].overall[k];
      await expect(page.getByTestId(`m-${key}-${k}`)).toHaveText(`${c.mean.toFixed(3)} [${c.lo.toFixed(3)}–${c.hi.toFixed(3)}]`);
    }
  await expect(page.getByTestId('p-M3_B - M1-ndcg@10')).toContainText('구분할 수 없음');
});
