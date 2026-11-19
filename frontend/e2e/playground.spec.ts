import { recommendForBasket } from '../src/lib/basketRecs';
import { expect, expectNoHorizontalOverflow, nameOf, readData, test } from './fixtures';

const nbFile = readData<{ neighbors: Record<string, [number, number][]>; popularity: number[] }>('neighbors.json');
const neighbors = new Map(Object.entries(nbFile.neighbors).map(([k, v]) => [Number(k), v]));
const expectedNames = (basket: number[]) => recommendForBasket(basket, neighbors, nbFile.popularity).map((r) => `${r.rank}위 ${nameOf(r.product_id)}`);

const recRows = (page: import('@playwright/test').Page) => page.getByTestId('pg-rec');

test('empty state, then the pasta example basket gives the reference recommendations', async ({ page }) => {
  await page.goto('/playground');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(page.getByTestId('basket-empty')).toBeVisible();
  await expect(page.getByTestId('recs-empty')).toBeVisible();
  await page.getByRole('button', { name: '파스타 재료', exact: true }).click();
  await expect(page).toHaveURL(/\?b=238%2C261$/);
  await expect(recRows(page)).toHaveCount(10);
  const texts = await recRows(page).evaluateAll((els) => els.map((e) => e.querySelector('.font-medium')?.textContent ?? ''));
  expect(texts).toEqual(expectedNames([238, 261]));
  await expect(page.getByTestId('pg-provenance')).toHaveAttribute('data-provenance', 'BROWSER');
  await expectNoHorizontalOverflow(page);
});

test('search, add with the keyboard, remove, clear', async ({ page }) => {
  await page.goto('/playground');
  const box = page.getByRole('searchbox', { name: '상품 이름이나 카테고리로 찾기' });
  await box.fill('식빵');
  await page.getByRole('list', { name: '검색 결과' }).getByRole('button', { name: '식빵 담기', exact: true }).focus();
  await page.keyboard.press('Enter');
  const basket = page.getByRole('list', { name: '장바구니 상품' });
  await expect(basket.getByRole('listitem')).toHaveCount(1);
  await expect(page.getByRole('button', { name: '식빵 (담김)', exact: true })).toBeDisabled();
  await page.getByRole('button', { name: `${nameOf(117)} 빼기`, exact: true }).click();
  await expect(page.getByTestId('basket-empty')).toBeVisible();
  await box.fill('없는상품이름');
  await expect(page.getByTestId('search-empty')).toBeVisible();
});

test('adding a recommendation updates the list; the basket survives a reload', async ({ page }) => {
  await page.goto('/playground?b=117,69');
  await expect(recRows(page)).toHaveCount(10);
  const first = recommendForBasket([117, 69], neighbors, nbFile.popularity)[0]!.product_id;
  await page.getByRole('button', { name: `${nameOf(first)} 장바구니에 담기`, exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`\\?b=117%2C69%2C${first}$`));
  const texts = await recRows(page).evaluateAll((els) => els.map((e) => e.querySelector('.font-medium')?.textContent ?? ''));
  expect(texts).toEqual(expectedNames([117, 69, first]));
  await page.reload();
  await expect(page.getByRole('list', { name: '장바구니 상품' }).getByRole('listitem')).toHaveCount(3);
  await page.getByRole('button', { name: '비우기', exact: true }).click();
  await expect(page).toHaveURL(/\/playground$/);
});
