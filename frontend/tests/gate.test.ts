// @vitest-environment node
// Phase 4-9: the build gate (npm prebuild -> scripts/run-gate.mjs -> scripts/publish_check.py) really blocks.
import { spawnSync } from 'node:child_process';
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';

const FRONTEND = resolve(__dirname, '..');
const DATA = resolve(FRONTEND, 'public', 'data');
const dirs: string[] = [];

function copyData(): string {
  const d = mkdtempSync(join(tmpdir(), 'ynb-gate-'));
  cpSync(DATA, d, { recursive: true });
  dirs.push(d);
  return d;
}
const verify = (dir: string) => spawnSync(process.execPath, [resolve(FRONTEND, 'scripts', 'run-gate.mjs'), 'verify', dir], { encoding: 'utf-8' });

afterEach(() => {
  while (dirs.length) rmSync(dirs.pop()!, { recursive: true, force: true });
});

describe('publication gate via run-gate.mjs', { timeout: 60_000 }, () => {
  it('passes the staged synthetic artifacts', () => {
    const r = verify(copyData());
    expect(r.stderr).not.toMatch(/BLOCKED/);
    expect(r.status).toBe(0);
  });

  it('blocks a modified artifact (hash mismatch)', () => {
    const d = copyData();
    const f = join(d, 'recommendations.json');
    writeFileSync(f, readFileSync(f, 'utf-8').replace('"rank":1', '"rank":2'));
    const r = verify(d);
    expect(r.status).not.toBe(0);
    expect(r.stderr).toMatch(/BLOCKED: .*SHA-256/);
  });

  it('blocks a stray file (possible real-data output)', () => {
    const d = copyData();
    writeFileSync(join(d, 'orders.json'), '{}');
    const r = verify(d);
    expect(r.status).not.toBe(0);
    expect(r.stderr).toMatch(/BLOCKED: unexpected files/);
  });

  it('blocks a non-synthetic dataset', () => {
    const d = copyData();
    const f = join(d, 'manifest.json');
    writeFileSync(f, readFileSync(f, 'utf-8').replace('"dataset": "synthetic"', '"dataset": "instacart"'));
    const r = verify(d);
    expect(r.status).not.toBe(0);
    expect(r.stderr).toMatch(/BLOCKED: .*only 'synthetic'/);
  });
});
