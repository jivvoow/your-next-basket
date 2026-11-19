// Starts the Phase 5 FastAPI server (server/app.py) with the repo's Python — for local E2E / measurements only.
// Usage: node scripts/run-api.mjs [PORT]
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const port = process.argv[2] ?? '8000';
const py = [process.env.YNB_PYTHON, resolve(root, '.venv', 'Scripts', 'python.exe'), resolve(root, '.venv', 'bin', 'python')].find((p) => p && existsSync(p)) ?? 'python';
const child = spawn(py, ['-m', 'uvicorn', 'server.app:app', '--host', '127.0.0.1', '--port', port], { cwd: root, stdio: 'inherit', env: { ...process.env, PYTHONPATH: resolve(root, 'src') } });
for (const sig of ['SIGINT', 'SIGTERM']) process.on(sig, () => child.kill(sig));
child.on('exit', (code) => process.exit(code ?? 0));
