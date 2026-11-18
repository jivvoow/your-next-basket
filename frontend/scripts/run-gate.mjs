// Runs the Python publication gate (scripts/publish_check.py) — the single source of truth
// for what may be served (D-011, D-024). Used by `predev` / `prebuild` and by CI.
//
// Python resolution order: $YNB_PYTHON -> repo .venv -> python3 -> python.
// Exit code != 0 (including "python not found") fails the npm script, so a build can never
// proceed with unverified data.
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, isAbsolute, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const mode = process.argv[2];
if (!['stage', 'verify'].includes(mode)) {
  console.error('usage: run-gate.mjs stage | verify [DIR]');
  process.exit(64);
}
const candidates = [
  process.env.YNB_PYTHON,
  resolve(root, '.venv', 'Scripts', 'python.exe'),
  resolve(root, '.venv', 'bin', 'python'),
  'python3',
  'python',
].filter(Boolean);

const args = [resolve(root, 'scripts', 'publish_check.py'), mode];
if (mode === 'verify') args.push(process.argv[3] ? resolve(process.argv[3]) : resolve(root, 'frontend', 'public', 'data'));
const env = { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONPATH: resolve(root, 'src') };

for (const py of candidates) {
  if (isAbsolute(py) && !existsSync(py)) continue;
  const r = spawnSync(py, args, { stdio: 'inherit', env, cwd: root });
  if (r.error && r.error.code === 'ENOENT') continue;
  process.exit(r.status ?? 1);
}
console.error('BLOCKED: no Python interpreter found for the publication gate (set YNB_PYTHON).');
process.exit(1);
