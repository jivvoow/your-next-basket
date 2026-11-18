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

test('metrics are shown exactly as in metrics.json', async ({ page }) => {
  await page.goto('/compare');
  const m = readData('metrics.json').models;
  for (const key of ['M0', 'M1', 'M3_B', 'M2_cosine_discovery'])
    for (const k of ['ndcg@10', 'recall@10']) {
      const c = m[key].overall[k];
      await expect(page.getByTestId(`m-${key}-${k}`)).toHaveText(`${c.mean.toFixed(3)} [${c.lo.toFixed(3)}–${c.hi.toFixed(3)}]`);
    }
  await expect(page.getByTestId('p-M3_B - M1-ndcg@10')).toContainText('구분할 수 없음');
});
