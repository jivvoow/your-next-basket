import { describe, expect, it } from 'vitest';
import { DataLoadError, DataVerificationError, loadVerifiedData } from '../src/data/loader';
import { fetcherFrom, readJson, realFiles, withJson } from './fixtures';

const files = realFiles();

describe('loadVerifiedData — accepts the staged synthetic artifacts', () => {
  it('verifies and returns typed data', async () => {
    const d = await loadVerifiedData(fetcherFrom(files));
    expect(d.manifest.dataset).toBe('synthetic');
    expect(d.customers.length).toBe(24);
    expect(d.products.size).toBe(400);
    const m = readJson(files, 'manifest.json');
    for (const c of d.customers) {
      const r = d.recs[c.demo_id]!;
      for (const k of ['M1', 'M3_B', 'M0'] as const) for (const it of r.repeat[k]) expect(it.model_version).toBe(m.models[k].model_version);
    }
  });
});

describe('loadVerifiedData — blocks anything not matching the manifest', () => {
  const expectBlocked = async (f: Map<string, Uint8Array>, msg: RegExp) => {
    const p = loadVerifiedData(fetcherFrom(f));
    await expect(p).rejects.toBeInstanceOf(DataVerificationError);
    await expect(p).rejects.toThrow(msg);
  };

  it('a modified file whose hash no longer matches', async () => {
    const f = new Map(files);
    const b = f.get('recommendations.json')!.slice();
    b[100] = b[100] === 0x31 ? 0x32 : 0x31; // change one byte, same size
    f.set('recommendations.json', b);
    await expectBlocked(f, /SHA-256 differs/);
  });

  it('a file with a different size', async () => {
    await expectBlocked(withJson(files, 'products.json', (o) => o.products.pop(), false), /size .* differs/);
  });

  it('manifest declaring a non-synthetic dataset', async () => {
    await expectBlocked(withJson(files, 'manifest.json', (o) => (o.dataset = 'instacart'), false), /only 'synthetic'/);
  });

  it('a data file declaring a non-synthetic dataset (even with a matching hash)', async () => {
    await expectBlocked(withJson(files, 'customers.json', (o) => (o.dataset = 'instacart'), true), /customers\.json: dataset/);
  });

  it('a record whose model_version differs from the manifest (even with a matching hash)', async () => {
    const f = withJson(files, 'recommendations.json', (o) => (o.by_customer.D01.repeat.M3_B[0].model_version = 'M3_B-000000000000'), true);
    await expectBlocked(f, /D01\/M3_B record model_version/);
  });

  it('neighbors.json with a foreign model_version', async () => {
    await expectBlocked(withJson(files, 'neighbors.json', (o) => (o.model_version = 'M2_cosine-x'), true), /neighbors\.json/);
  });

  it('a manifest missing a required model', async () => {
    await expectBlocked(withJson(files, 'manifest.json', (o) => delete o.models.M3_B, false), /model M3_B missing/);
  });

  it('a manifest whose file list differs from the public contract', async () => {
    await expectBlocked(withJson(files, 'manifest.json', (o) => (o.files['extra.json'] = { sha256: 'a'.repeat(64), bytes: 1 }), false), /file list differs/);
  });

  it('a recommendation pointing at a product that is not in the catalog', async () => {
    const f = withJson(files, 'recommendations.json', (o) => (o.by_customer.D01.repeat.M1[0].product_id = 999999), true);
    await expectBlocked(f, /unknown product_id 999999/);
  });

  it('a manifest that is not JSON', async () => {
    const f = new Map(files);
    f.set('manifest.json', new TextEncoder().encode('<html>not json</html>'));
    await expectBlocked(f, /not valid UTF-8 JSON/);
  });
});

describe('loadVerifiedData — load errors are distinguished from verification failures', () => {
  it('a missing file is a DataLoadError', async () => {
    const f = new Map(files);
    f.delete('metrics.json');
    await expect(loadVerifiedData(fetcherFrom(f))).rejects.toBeInstanceOf(DataLoadError);
  });
});
