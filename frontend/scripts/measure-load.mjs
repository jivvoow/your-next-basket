// First-screen load measurement for the production build (vite preview), local Chrome via Playwright.
// Usage: node scripts/measure-load.mjs <label=baseUrl>[,<label=baseUrl>...] [runs=7] [outFile]
// Several builds are measured INTERLEAVED (A, B, A, B, ...) so machine-load drift affects them equally.
// Each run: fresh browser context (empty cache), CDP throttling (network ~"Fast 4G", CPU 4x slower), page '/'.
// Records JS requested before the first recommendation card is visible, FCP, LCP, and "ready" (first card visible).
import { chromium } from '@playwright/test';
import { writeFileSync } from 'node:fs';

const [targetsArg = 'run=http://localhost:4181', runsArg = '7', out] = process.argv.slice(2);
const targets = targetsArg.split(',').map((t) => t.split('='));
const runs = Number(runsArg);
const NET = { offline: false, latency: 60, downloadThroughput: (9 * 1024 * 1024) / 8, uploadThroughput: (1.5 * 1024 * 1024) / 8 };
const CPU = 4;

const med = (xs) => {
  const s = [...xs].sort((a, b) => a - b);
  return Math.round(s[Math.floor((s.length - 1) / 2)] * 10) / 10;
};

const browser = await chromium.launch({ channel: 'chrome' });
const rows = Object.fromEntries(targets.map(([l]) => [l, []]));
for (let i = 0; i < runs; i++) for (const [label, base] of targets) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', NET);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: CPU });
  await page.addInitScript(() => {
    window.__lcp = 0;
    new PerformanceObserver((l) => l.getEntries().forEach((e) => (window.__lcp = e.startTime))).observe({ type: 'largest-contentful-paint', buffered: true });
  });
  await page.goto(`${base}/`, { waitUntil: 'commit' });
  await page.locator('#repeat [aria-label$="이유 자세히 보기"]').first().waitFor({ state: 'visible', timeout: 60_000 });
  const ready = await page.evaluate(() => performance.now());
  await page.waitForTimeout(300);
  const m = await page.evaluate(() => {
    const res = performance.getEntriesByType('resource');
    const js = res.filter((r) => r.name.endsWith('.js'));
    const json = res.filter((r) => r.name.includes('/data/'));
    const dcl = performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd;
    const entry = js.filter((r) => r.startTime <= dcl);
    const mark = (n) => Math.round(performance.getEntriesByName(n)[0]?.startTime ?? -1);
    return {
      marks: { data_start: mark('ynb:data-start'), data_fetched: mark('ynb:data-fetched'), data_verified: mark('ynb:data-verified') },
      fcp: performance.getEntriesByName('first-contentful-paint')[0]?.startTime ?? null,
      lcp: window.__lcp,
      entry_js_files: entry.length,
      entry_js_kb: Math.round(entry.reduce((a, r) => a + r.encodedBodySize, 0) / 102.4) / 10,
      js_files: js.length,
      js_kb: Math.round(js.reduce((a, r) => a + r.encodedBodySize, 0) / 102.4) / 10,
      data_kb: Math.round(json.reduce((a, r) => a + r.encodedBodySize, 0) / 102.4) / 10,
      js_names: js.map((r) => r.name.split('/').pop()),
    };
  });
  rows[label].push({ ...m.marks, ready_ms: Math.round(ready), fcp_ms: Math.round(m.fcp), lcp_ms: Math.round(m.lcp), entry_js_files: m.entry_js_files, entry_js_kb: m.entry_js_kb, js_files: m.js_files, js_kb: m.js_kb, data_kb: m.data_kb, js_names: m.js_names });
  await ctx.close();
}
await browser.close();
const summary = { runs, measured_at: new Date().toISOString(), throttling: { network: 'latency 60 ms, 9 Mbps down', cpu: `${CPU}x` }, note: 'local vite preview (gzip), fresh context per run, page /', builds: {} };
for (const [label] of targets) {
  const rs = rows[label];
  const s = { median: {}, js_names: rs[0].js_names, rows: rs.map(({ js_names, ...r }) => r) };
  for (const k of ['data_start', 'data_fetched', 'data_verified', 'ready_ms', 'fcp_ms', 'lcp_ms', 'entry_js_files', 'entry_js_kb', 'js_files', 'js_kb', 'data_kb']) s.median[k] = med(rs.map((r) => r[k]));
  summary.builds[label] = s;
}
console.log(JSON.stringify(summary, null, 1));
if (out) writeFileSync(out, JSON.stringify(summary, null, 1));
