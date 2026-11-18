import { expect, expectNoHorizontalOverflow, test } from './fixtures';

const BLOCKED = '추천 데이터를 확인할 수 없어 화면을 표시하지 않습니다.';

test('loading state while data is being fetched', async ({ page }) => {
  let release: () => void = () => {};
  const gate = new Promise<void>((r) => (release = r));
  await page.route('**/data/manifest.json', async (route) => {
    await gate;
    await route.continue();
  });
  await page.goto('/');
  await expect(page.getByText('데이터를 불러오고 무결성을 확인하는 중입니다…')).toBeVisible();
  release();
  await expect(page.getByRole('heading', { level: 1, name: /다음 장바구니에 담길 상품을/ })).toBeVisible();
});

for (const path of ['/', '/compare', '/playground?b=238']) {
  test(`verification failure blocks ${path} and shows no recommendation`, async ({ page, consoleErrors }) => {
    await page.route('**/data/recommendations.json', async (route) => {
      const res = await route.fetch();
      const body = (await res.text()).replace('"rank":1', '"rank":2'); // same file, different bytes
      await route.fulfill({ response: res, body });
    });
    await page.goto(path);
    await expect(page.getByText(BLOCKED)).toBeVisible();
    await expect(page.locator('button[aria-label$="이유 자세히 보기"]')).toHaveCount(0);
    await expect(page.getByTestId('pg-rec')).toHaveCount(0);
    await expect(page.getByTestId('metrics-table')).toHaveCount(0);
    await expectNoHorizontalOverflow(page);
    consoleErrors.length = 0;
  });
}

test('load error shows retry, and retry recovers once the file is back', async ({ page, consoleErrors }) => {
  await page.route('**/data/metrics.json', (route) => route.fulfill({ status: 404, body: '' }));
  await page.goto('/');
  await expect(page.getByText('데이터를 불러오지 못했습니다.')).toBeVisible();
  await page.unroute('**/data/metrics.json');
  await page.getByRole('button', { name: '다시 시도' }).click();
  await expect(page.getByRole('heading', { level: 1, name: /다음 장바구니에 담길 상품을/ })).toBeVisible();
  consoleErrors.length = 0; // the 404 itself is logged by the browser
});

test('unknown route shows the 404 page', async ({ page }) => {
  await page.goto('/no-such-page');
  await expect(page.getByRole('heading', { level: 1, name: '페이지를 찾을 수 없습니다' })).toBeVisible();
});
