import { expect, expectNoHorizontalOverflow, test, unnamedControls } from './fixtures';

const ROUTES = ['/', '/compare', '/playground?b=238,261', '/about'];

for (const path of ROUTES) {
  test(`${path}: lang, one h1, named controls, no horizontal overflow`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
    expect(await page.getAttribute('html', 'lang')).toBe('ko');
    expect(await unnamedControls(page)).toEqual([]);
    await expectNoHorizontalOverflow(page);
  });
}

test('mobile touch targets are at least 24×24 px', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'mobile only');
  for (const path of ['/', '/playground?b=238']) {
    await page.goto(path);
    const small = await page.evaluate(() =>
      Array.from(document.querySelectorAll<HTMLElement>('button, a[href], input, select'))
        .filter((el) => el.offsetParent !== null && !el.closest('.sr-only'))
        .map((el) => ({ el: (el.getAttribute('aria-label') ?? el.textContent ?? '').trim().slice(0, 30), r: el.getBoundingClientRect() }))
        .filter(({ r }) => r.width > 0 && (r.width < 24 || r.height < 24))
        .map(({ el, r }) => `${el} ${Math.round(r.width)}x${Math.round(r.height)}`),
    );
    expect(small, path).toEqual([]);
  }
});

test('keyboard: skip link first, visible focus ring, model switch by keyboard', async ({ page }) => {
  await page.goto('/');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: '본문으로 건너뛰기' })).toBeFocused();
  const modelBtn = page.getByRole('group', { name: '추천 방식' }).getByRole('button', { name: /구매 습관 기반/ });
  await modelBtn.focus();
  await page.keyboard.press('Tab');
  const next = page.getByRole('group', { name: '추천 방식' }).getByRole('button', { name: /구매 패턴 AI/ });
  await expect(next).toBeFocused();
  expect(await next.evaluate((e) => getComputedStyle(e).outlineStyle)).not.toBe('none');
  await page.keyboard.press('Enter');
  await expect(next).toHaveAttribute('aria-pressed', 'true');
});

test('detail panel is a modal dialog that traps focus and closes with Escape', async ({ page }) => {
  await page.goto('/');
  const card = page.locator('#repeat button[aria-label^="1위"]');
  await card.click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toHaveAttribute('aria-modal', 'true');
  await expect(dialog.getByRole('button', { name: '닫기' })).toBeFocused();
  for (let i = 0; i < 4; i++) {
    await page.keyboard.press('Tab');
    expect(await page.evaluate(() => !!document.activeElement?.closest('[role="dialog"]'))).toBe(true);
  }
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(card).toBeFocused();
});

test('customer type cards are buttons with pressed state', async ({ page }) => {
  await page.goto('/');
  const types = page.getByRole('group', { name: '고객 유형' }).getByRole('button');
  await types.nth(2).focus();
  await page.keyboard.press('Enter');
  await expect(types.nth(2)).toHaveAttribute('aria-pressed', 'true');
  await expect(types.nth(0)).toHaveAttribute('aria-pressed', 'false');
});
