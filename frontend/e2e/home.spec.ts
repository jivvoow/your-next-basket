import { customers, expect, expectNoHorizontalOverflow, manifest, nameOf, recs, test } from './fixtures';

const cardLabels = (ids: { product_id: number; rank: number }[]) => ids.map((r) => `${r.rank}위 ${nameOf(r.product_id)}, 이유 자세히 보기`);
const repeatButtons = (page: import('@playwright/test').Page) => page.locator('#repeat button[aria-label$="이유 자세히 보기"]');

test.beforeEach(async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1, name: /다음 장바구니에 담길 상품을/ })).toBeVisible();
});

test('first screen: customer profile, types and the default model', async ({ page }) => {
  await expect(page.getByRole('heading', { name: '어떤 고객의 추천을 볼까요?' })).toBeVisible();
  await expect(page.getByRole('group', { name: '고객 유형' }).getByRole('button')).toHaveCount(4);
  await expect(page.getByTestId('profile-title')).toContainText('고객 1 · 자주 사는 단골');
  await expect(page.getByTestId('repeat-title')).toContainText('고객 1의 다음 장바구니 추천');
  await expect(page.locator('main')).not.toContainText('D01');
  await expect(page.getByRole('group', { name: '추천 방식' }).getByRole('button', { name: /구매 습관 기반/ })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('repeat-provenance')).toHaveText('미리 계산해 두었어요 · 데이터 검증을 마쳤어요');
  await expect(page.getByTestId('repeat-provenance')).toHaveAttribute('data-model-version', manifest.models.M1!.model_version);
  await expect(repeatButtons(page)).toHaveCount(10); // 5 cards + 5 rows (rows collapsed)
  await expect(repeatButtons(page).first()).toHaveAttribute('aria-label', cardLabels(recs.D01!.repeat.M1!)[0]!);
  await expectNoHorizontalOverflow(page);
});

for (const [key, label] of [['M3_B', /구매 패턴 AI/], ['M0', /인기 상품 기반/]] as const) {
  test(`switching to ${key} keeps list, reasons and version in sync`, async ({ page }) => {
    await page.getByRole('group', { name: '추천 방식' }).getByRole('button', { name: label }).click();
    const list = recs.D01!.repeat[key]!;
    await expect(repeatButtons(page)).toHaveCount(10);
    const labels = await repeatButtons(page).evaluateAll((els) => els.map((e) => e.getAttribute('aria-label')));
    expect(labels).toEqual(cardLabels(list));
    await expect(page.getByTestId('repeat-provenance')).toHaveAttribute('data-model-version', manifest.models[key]!.model_version);
    await expect(page.getByTestId('change-summary')).toContainText('‘구매 습관 기반’ 대비');
    // detail panel shows the record's own reason and version
    await repeatButtons(page).first().click();
    const dialog = page.getByRole('dialog');
    await expect(dialog.getByTestId('detail-reason')).toHaveText(list[0]!.reason);
    await expect(dialog.getByTestId('detail-version')).toHaveAttribute('data-model-version', list[0]!.model_version);
    await page.keyboard.press('Escape');
    await expect(dialog).toHaveCount(0);
    await expect(repeatButtons(page).first()).toBeFocused();
  });
}

test('Top 10 expander reveals ranks 6–10', async ({ page }) => {
  const row6 = page.getByRole('button', { name: cardLabels(recs.D01!.repeat.M1!)[5]!, exact: true });
  await expect(row6).not.toBeInViewport();
  const more = page.locator('[aria-controls="repeat-rest"]');
  await expect(more).toHaveAttribute('aria-expanded', 'false');
  await more.click();
  await expect(more).toHaveAttribute('aria-expanded', 'true');
  await expect(more).toHaveAccessibleName(/^접기\s?: Top 10 전체 보기 · 6–10위$/);
  await expect(row6).toBeVisible();
  await row6.click(); // rows open the same detail panel
  await expect(page.getByRole('dialog').getByTestId('detail-reason')).toHaveText(recs.D01!.repeat.M1![5]!.reason);
});

test('discovery expander reveals ranks 6–10 (regression: rows were invisible)', async ({ page }) => {
  const more = page.locator('[aria-controls="disc-rest"]');
  await more.click();
  await expect(more).toHaveAttribute('aria-expanded', 'true');
  const d = recs.D01!.discovery.M2_cosine;
  const row6 = page.getByRole('button', { name: `6위 ${nameOf(d[5]!.product_id)}, 이유 자세히 보기`, exact: true });
  await expect(row6).toBeVisible();
  expect(await row6.evaluate((e) => getComputedStyle(e).visibility)).toBe('visible');
});

test('compare-with-real-basket toggle is off by default and counts hits when on', async ({ page }) => {
  await expect(page.getByText('✓ 실제로 담았어요')).toHaveCount(0);
  await page.getByRole('checkbox', { name: '고객이 실제로 샀는지 확인하기' }).check();
  const hits = new Set(customers[0]!.next_basket.map((x) => x.product_id));
  const n = recs.D01!.repeat.M1!.filter((r) => hits.has(r.product_id)).length;
  await expect(page.getByTestId('hit-summary')).toContainText(`추천 10개 중 ${n}개`);
});

test('choosing a customer type and the next customer changes profile and list', async ({ page }) => {
  await page.getByRole('group', { name: '고객 유형' }).getByRole('button', { name: /오래 이용한 고객/ }).click();
  const long = customers.filter((c) => c.segment === 'long');
  await expect(page.getByTestId('profile-title')).toContainText(`고객 ${Number(long[0]!.demo_id.slice(1))} · 오래 이용한 고객`);
  await page.getByRole('button', { name: '오래 이용한 고객의 다음 고객 보기' }).click();
  await expect(page.getByTestId('profile-title')).toContainText(`고객 ${Number(long[1]!.demo_id.slice(1))} ·`);
  await expect(repeatButtons(page).first()).toHaveAttribute('aria-label', cardLabels(recs[long[1]!.demo_id]!.repeat.M1!)[0]!);
});

test('side-by-side link carries customer and model to /compare', async ({ page }) => {
  await page.getByRole('group', { name: '추천 방식' }).getByRole('button', { name: /인기 상품 기반/ }).click();
  await page.getByRole('link', { name: '기본 추천과 비교하기 →' }).click();
  await expect(page).toHaveURL(/\/compare\?c=D01&m=M0$/);
  await expect(page.getByRole('heading', { level: 1, name: '추천 방식 비교' })).toBeVisible();
});

test('reduced motion: switching models moves nothing', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.reload();
  await page.getByRole('group', { name: '추천 방식' }).getByRole('button', { name: /인기 상품 기반/ }).click();
  const moving = await repeatButtons(page).evaluateAll((els) => els.filter((e) => getComputedStyle(e).transform !== 'none').length);
  expect(moving).toBe(0);
});

test('hero CTA scrolls to the customer section and focuses it', async ({ page }) => {
  await page.getByRole('link', { name: /추천 체험하기/ }).click();
  await expect(page.locator('#pick')).toBeFocused({ timeout: 3000 });
  await expect(page.getByRole('heading', { name: '어떤 고객의 추천을 볼까요?' })).toBeInViewport();
});

test('model info button shows the three short explanations (tap / click)', async ({ page }) => {
  await page.getByRole('button', { name: '추천 방식 설명 보기' }).click();
  const tip = page.getByRole('tooltip').filter({ hasText: '인기 상품 기반' }).first();
  await expect(tip).toBeVisible();
  await expect(tip).toContainText('M3-B');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('button', { name: '추천 방식 설명 보기' })).toHaveAttribute('aria-expanded', 'false');
});
