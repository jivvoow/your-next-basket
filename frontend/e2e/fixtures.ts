import { expect, test as base, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

/** The same staged synthetic artifacts the built site serves (frontend/public/data). */
const DATA = resolve(dirname(fileURLToPath(import.meta.url)), '..', 'public', 'data');
export const readData = <T = any>(file: string): T => JSON.parse(readFileSync(resolve(DATA, file), 'utf-8')); // eslint-disable-line @typescript-eslint/no-explicit-any

export const products = new Map<number, { name: string; department_id: number }>(
  readData<{ products: { product_id: number; name: string; department_id: number }[] }>('products.json').products.map((p) => [p.product_id, p]),
);
export const recs = readData('recommendations.json').by_customer as Record<string, { repeat: Record<string, { product_id: number; rank: number; reason: string; model_version: string }[]>; discovery: { M2_cosine: { product_id: number }[] } }>;
export const customers = readData('customers.json').customers as { demo_id: string; segment: string; next_basket: { product_id: number }[] }[];
export const manifest = readData('manifest.json') as { models: Record<string, { model_version: string }> };
export const nameOf = (id: number) => products.get(id)!.name;

/** Fails the test on any console error / uncaught exception (e.g. the scrollTo-Promise crash found in 4-6). */
export const test = base.extend<{ consoleErrors: string[] }>({
  consoleErrors: [
    async ({ page }, use) => {
      const errors: string[] = [];
      page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
      page.on('pageerror', (e) => errors.push(String(e)));
      await use(errors);
      expect(errors, 'console errors / uncaught exceptions').toEqual([]);
    },
    { auto: true },
  ],
});
export { expect };

export async function expectNoHorizontalOverflow(page: Page) {
  const [w, sw] = await page.evaluate(() => [window.innerWidth, document.documentElement.scrollWidth]);
  expect(sw, `page is wider than the ${w}px viewport`).toBeLessThanOrEqual(w);
}

/** Accessible-name check for every interactive element on the page (no external a11y library). */
export async function unnamedControls(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const out: string[] = [];
    document.querySelectorAll<HTMLElement>('button, a[href], input, select, textarea, [role="button"], [role="img"]').forEach((el) => {
      const labelled = el.getAttribute('aria-labelledby')?.split(' ').map((id) => document.getElementById(id)?.textContent ?? '').join(' ');
      const labels = 'labels' in el ? Array.from((el as HTMLInputElement).labels ?? []).map((l) => l.textContent ?? '').join(' ') : '';
      const name = (el.getAttribute('aria-label') ?? labelled ?? labels ?? '').trim() || labels.trim() || (el.textContent ?? '').trim() || el.getAttribute('title') || '';
      if (!name && el.offsetParent !== null) out.push(el.outerHTML.slice(0, 120));
    });
    return out;
  });
}
