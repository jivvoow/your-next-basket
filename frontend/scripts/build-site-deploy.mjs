// Phase 6 (D-030): build the static site upload directory for the Vercel frontend project and check it.
//
//   node scripts/build-site-deploy.mjs --api https://<api-host> [--out ../.deploy/site]
//
// Steps (any failure -> the directory is removed and the script exits 1):
// 1. publication gate `stage` (only verified synthetic data in public/data), type check, `vite build` with VITE_API_URL
// 2. publication gate `verify` on the BUILT data folder
// 3. file set: index.html, assets/*.js|*.css, data/<the 7 public files>, vercel.json — nothing else (no source maps)
// 4. the API URL is baked in and is https; no localhost API, no secret-like strings in any file
// 5. writes ../.deploy/site.upload-manifest.json (path, bytes, sha256) outside the upload directory
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const front = resolve(here, '..');
const root = resolve(front, '..');
const arg = (k, d) => {
  const i = process.argv.indexOf(k);
  return i > 0 ? process.argv[i + 1] : d;
};
const api = arg('--api');
const out = resolve(arg('--out', join(root, '.deploy', 'site')));
if (!api || !/^https:\/\/[a-z0-9.-]+$/.test(api)) {
  console.error('--api https://<host> is required (no path, no trailing slash)');
  process.exit(64);
}
if (!out.startsWith(join(root, '.deploy'))) {
  console.error('--out must be inside .deploy/ (git-ignored)');
  process.exit(64);
}
const fail = (msg) => {
  rmSync(out, { recursive: true, force: true });
  console.error(`BLOCKED: ${msg} (upload directory removed)`);
  process.exit(1);
};
const run = (cmd, args, env = {}) => {
  const r = spawnSync(cmd, args, { cwd: front, stdio: 'inherit', shell: process.platform === 'win32', env: { ...process.env, ...env } });
  if (r.status !== 0) fail(`${cmd} ${args.join(' ')} failed`);
};

rmSync(out, { recursive: true, force: true });
run('node', ['scripts/run-gate.mjs', 'stage']);
run('npx', ['tsc', '-b']);
run('npx', ['vite', 'build', '--outDir', out, '--emptyOutDir'], { VITE_API_URL: api });
run('node', ['scripts/run-gate.mjs', 'verify', join(out, 'data')]);

// SPA: every non-file path goes to index.html (React Router); data and assets are served as files.
const vercel = {
  $schema: 'https://openapi.vercel.sh/vercel.json',
  framework: null,
  buildCommand: '',
  outputDirectory: '.',
  cleanUrls: false,
  rewrites: [{ source: '/((?!assets/|data/).*)', destination: '/index.html' }],
  headers: [
    { source: '/assets/(.*)', headers: [{ key: 'Cache-Control', value: 'public, max-age=31536000, immutable' }] },
    { source: '/data/(.*)', headers: [{ key: 'Cache-Control', value: 'no-cache' }] },
  ],
};
writeFileSync(join(out, 'vercel.json'), JSON.stringify(vercel, null, 2) + '\n');

const walk = (d) => readdirSync(d).flatMap((n) => (statSync(join(d, n)).isDirectory() ? walk(join(d, n)) : [join(d, n)]));
const files = walk(out).map((p) => relative(out, p).split('\\').join('/')).sort();
const DATA = ['categories.json', 'customers.json', 'manifest.json', 'metrics.json', 'neighbors.json', 'products.json', 'recommendations.json'];
const allowed = (f) => f === 'index.html' || f === 'vercel.json' || /^assets\/[\w.-]+\.(js|css)$/.test(f) || DATA.map((x) => `data/${x}`).includes(f);
const extra = files.filter((f) => !allowed(f));
if (extra.length) fail(`files outside the allowlist: ${extra.join(', ')}`);
const missing = ['index.html', ...DATA.map((x) => `data/${x}`)].filter((f) => !files.includes(f));
if (missing.length) fail(`missing: ${missing.join(', ')}`);

// value-shaped secrets (library code legitimately contains words like "password", so words alone are not checked)
const SECRET = /(VERCEL_[A-Z_]*TOKEN|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|BEGIN [A-Z ]*PRIVATE KEY|YNB_[A-Z_]+=)/;
let baked = false;
for (const f of files) {
  const t = readFileSync(join(out, f), 'utf8');
  if (f.startsWith('assets/') && t.includes(api)) baked = true;
  if (/(127\.0\.0\.1|localhost):\d+/.test(t) && f.startsWith('assets/')) fail(`local API address in ${f}`);
  const m = f.startsWith('data/') ? null : t.match(SECRET);
  if (m) fail(`secret-like string in ${f}: ${m[0]}`);
}
if (!baked) fail('the API URL is not in the built bundle');
const manifest = JSON.parse(readFileSync(join(out, 'data', 'manifest.json'), 'utf8'));
if (manifest.dataset !== 'synthetic') fail('data is not synthetic');

const rows = files.map((f) => {
  const b = readFileSync(join(out, f));
  return { path: f, bytes: b.length, sha256: createHash('sha256').update(b).digest('hex') };
});
const total = rows.reduce((s, r) => s + r.bytes, 0);
writeFileSync(`${out}.upload-manifest.json`, JSON.stringify({ api, dataset: manifest.dataset, dataset_version: manifest.dataset_version, n_files: rows.length, total_bytes: total, files: rows }, null, 1));
console.log(`OK  ${rows.length} files, ${Math.round(total / 1024)} KB, API ${api}, ${manifest.dataset} ${manifest.dataset_version}`);
for (const r of rows) console.log(`  ${String(r.bytes).padStart(8)}  ${r.sha256.slice(0, 12)}  ${r.path}`);
