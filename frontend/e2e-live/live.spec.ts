import { expect, test, type Page } from '@playwright/test';

// Phase 5 with the real server: LIVE M1 / M0 / M2, M3-B precomputed, and the precomputed fallback when the server fails.
const live = (page: Page) => page.locator('[data-live]');
const provenance = (page: Page) => page.getByTestId('repeat-provenance');
const modelButton = (page: Page, name: RegExp) => page.getByRole('group', { name: '추천 방식' }).getByRole('button', { name });

test('real server: M1 / M2 LIVE, M3-B PRECOMPUTED, M0 LIVE; switching customer asks again', async ({ page }) => {
  const calls: string[] = [];
  page.on('request', (r) => r.url().includes('/api/recommendations/') && calls.push(r.url()));
  await page.goto('/');
  await expect(live(page)).toHaveAttribute('data-live', 'live');
  await expect(provenance(page)).toHaveAttribute('data-provenance', 'LIVE');
  await expect(provenance(page)).toHaveAttribute('data-model-version', /^M1-/);
  await expect(page.getByTestId('disc-provenance')).toHaveAttribute('data-provenance', 'LIVE');
  await expect(page.getByTestId('disc-provenance')).toHaveAttribute('data-model-version', /^M2_cosine-/);
  await modelButton(page, /구매 패턴 AI/).click();
  await expect(provenance(page)).toHaveAttribute('data-provenance', 'PRECOMPUTED');
  await expect(provenance(page)).toHaveAttribute('data-model-version', /^M3_B-/);
  await modelButton(page, /인기 상품 기반/).click();
  await expect(provenance(page)).toHaveAttribute('data-provenance', 'LIVE');
  await expect(provenance(page)).toHaveAttribute('data-model-version', /^M0-/);
  await page.getByRole('button', { name: '자주 사는 단골의 다음 고객 보기' }).click();
  await expect(live(page)).toHaveAttribute('data-live', 'live');
  expect(calls.map((u) => u.split('/').pop())).toEqual(['D01', 'D02']);
  // the detail panel shows the record's provenance
  await modelButton(page, /구매 습관 기반/).click();
  await page.locator('#repeat [aria-label$="이유 자세히 보기"]').first().click();
  await expect(page.getByRole('dialog').getByTestId('detail-version')).toHaveAttribute('data-provenance', 'LIVE');
});

for (const [name, handler] of [
  ['HTTP 500', (route: import('@playwright/test').Route) => route.fulfill({ status: 500, body: 'boom' })],
  ['network failure', (route: import('@playwright/test').Route) => route.abort('connectionrefused')],
  ['tampered answer', async (route: import('@playwright/test').Route) => {
    const res = await route.fetch();
    const body = await res.json();
    body.repeat.M1[0].reason = '조작된 이유';
    await route.fulfill({ response: res, json: body });
  }],
] as const) {
  test(`server ${name}: the precomputed lists stay, nothing unverified is shown`, async ({ page }) => {
    await page.route('**/api/recommendations/**', handler);
    await page.goto('/');
    await expect(live(page)).toHaveAttribute('data-live', 'fallback');
    await expect(provenance(page)).toHaveAttribute('data-provenance', 'PRECOMPUTED');
  await expect(provenance(page)).toHaveAttribute('data-model-version', /^M1-/);
    await expect(page.locator('#repeat [aria-label$="이유 자세히 보기"]')).toHaveCount(10); // 5 cards + 5 rows (collapsed)
    await expect(page.getByText('조작된 이유')).toHaveCount(0);
  });
}

test('slow server: precomputed lists are visible right away, LIVE replaces them when verified', async ({ page }) => {
  await page.route('**/api/recommendations/**', async (route) => {
    await new Promise((r) => setTimeout(r, 1500));
    await route.continue();
  });
  await page.goto('/');
  await expect(live(page)).toHaveAttribute('data-live', 'loading');
  await expect(page.locator('#repeat [aria-label$="이유 자세히 보기"]').first()).toBeVisible();
  await expect(provenance(page)).toHaveAttribute('data-provenance', 'PRECOMPUTED');
  await expect(live(page)).toHaveAttribute('data-live', 'live');
  await expect(provenance(page)).toHaveAttribute('data-provenance', 'LIVE');
});
