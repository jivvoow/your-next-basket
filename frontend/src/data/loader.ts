// Browser-side integrity check (D-022, D-024). Mirrors src/ynb/serving/manifest.py::verify_public_dir.
// Nothing is returned to the UI unless EVERY check passes; there is no partial result.
// Limits of this check are documented in docs/build-and-release.md §4.

import { verifyAllReasons } from '../lib/verifyReason';
import type { AppData, Customer, CustomerRecs, Manifest, Metrics, Product } from './types';

export const MANIFEST_FILE = 'manifest.json';
export const PUBLIC_FILES = [
  'products.json',
  'categories.json',
  'customers.json',
  'recommendations.json',
  'neighbors.json',
  'metrics.json',
] as const;
export const REQUIRED_MODELS = ['M0', 'M1', 'M2_cosine', 'M3_B'] as const;

/** The data was reached but is not trustworthy -> show the blocking "verification failed" screen. */
export class DataVerificationError extends Error {
  override name = 'DataVerificationError';
}

/** The data could not be fetched (network, 404, server error) -> show the "load error" screen with retry. */
export class DataLoadError extends Error {
  override name = 'DataLoadError';
}

export type FetchBytes = (file: string) => Promise<ArrayBuffer>;

/** Default fetcher: `<base>data/<file>`; any non-2xx or network failure is a DataLoadError. */
export function httpFetcher(base = import.meta.env.BASE_URL): FetchBytes {
  return async (file) => {
    let res: Response;
    try {
      res = await fetch(`${base}data/${file}`, { cache: 'no-cache' });
    } catch (e) {
      throw new DataLoadError(`${file}: network error (${(e as Error).message})`);
    }
    if (!res.ok) throw new DataLoadError(`${file}: HTTP ${res.status}`);
    return res.arrayBuffer();
  };
}

export async function sha256Hex(buf: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', buf);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('');
}

function fail(msg: string): never {
  throw new DataVerificationError(msg);
}

function parseJson(file: string, buf: ArrayBuffer): Record<string, unknown> {
  try {
    const v: unknown = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(buf));
    if (v === null || typeof v !== 'object' || Array.isArray(v)) fail(`${file}: top level is not an object`);
    return v as Record<string, unknown>;
  } catch (e) {
    if (e instanceof DataVerificationError) throw e;
    return fail(`${file}: not valid UTF-8 JSON`);
  }
}

const isStr = (v: unknown): v is string => typeof v === 'string' && v.length > 0;
const isObj = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);

function checkManifest(m: Record<string, unknown>): Manifest {
  for (const k of ['schema_version', 'dataset', 'dataset_version', 'created_at', 'inputs', 'models', 'files']) {
    if (!(k in m)) fail(`manifest.json: missing field '${k}'`);
  }
  if (m.dataset !== 'synthetic') fail(`manifest.json: dataset is '${String(m.dataset)}' — only 'synthetic' may be shown`);
  if (!isObj(m.models) || !isObj(m.files)) fail('manifest.json: models/files must be objects');
  for (const k of REQUIRED_MODELS) {
    const e = m.models[k];
    if (!isObj(e) || !isStr(e.model_version)) fail(`manifest.json: model ${k} missing or without model_version`);
  }
  const listed = Object.keys(m.files).sort();
  const expected = [...PUBLIC_FILES].sort();
  if (listed.join() !== expected.join()) fail(`manifest.json: file list differs from the public contract (${listed.join(', ')})`);
  for (const f of PUBLIC_FILES) {
    const e = m.files[f];
    if (!isObj(e) || typeof e.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(e.sha256)) fail(`manifest.json: bad sha256 for ${f}`);
  }
  return m as unknown as Manifest;
}

export async function loadVerifiedData(fetchBytes: FetchBytes = httpFetcher()): Promise<AppData> {
  performance.mark?.('ynb:data-start'); // load timing marks (scripts/measure-load.mjs)
  const manifest = checkManifest(parseJson(MANIFEST_FILE, await fetchBytes(MANIFEST_FILE)));

  const bufs = await Promise.all(PUBLIC_FILES.map((f) => fetchBytes(f)));
  performance.mark?.('ynb:data-fetched');
  const data: Record<string, Record<string, unknown>> = {};
  for (const [i, f] of PUBLIC_FILES.entries()) {
    const buf = bufs[i]!;
    const entry = manifest.files[f]!;
    if (buf.byteLength !== entry.bytes) fail(`${f}: size ${buf.byteLength} differs from manifest ${entry.bytes} (artifact modified)`);
    if ((await sha256Hex(buf)) !== entry.sha256) fail(`${f}: SHA-256 differs from manifest (artifact modified)`);
    const obj = parseJson(f, buf);
    if (obj.dataset !== 'synthetic') fail(`${f}: dataset is '${String(obj.dataset)}' — only 'synthetic' may be shown`);
    data[f] = obj;
  }

  const versions = Object.fromEntries(REQUIRED_MODELS.map((k) => [k, manifest.models[k]!.model_version]));
  const recsFile = data['recommendations.json']!;
  if (!isObj(recsFile.by_customer)) fail('recommendations.json: by_customer missing');
  const recs = recsFile.by_customer as Record<string, CustomerRecs>;
  for (const [cust, r] of Object.entries(recs)) {
    for (const section of ['repeat', 'discovery'] as const) {
      const sec = (r as unknown as Record<string, unknown>)[section];
      if (!isObj(sec)) fail(`recommendations.json: ${cust}/${section} missing`);
      for (const [model, items] of Object.entries(sec)) {
        if (!Array.isArray(items)) fail(`recommendations.json: ${cust}/${model} is not a list`);
        for (const it of items as Record<string, unknown>[]) {
          if (it.model_version !== versions[model]) {
            fail(`recommendations.json: ${cust}/${model} record model_version ${String(it.model_version)} != manifest ${String(versions[model])}`);
          }
        }
      }
    }
    for (const k of ['M1', 'M3_B', 'M0'] as const) if (!Array.isArray(r.repeat[k])) fail(`recommendations.json: ${cust} lacks repeat.${k}`);
    if (!Array.isArray(r.discovery.M2_cosine)) fail(`recommendations.json: ${cust} lacks discovery.M2_cosine`);
  }
  if (data['neighbors.json']!.model_version !== versions.M2_cosine) fail('neighbors.json: model_version differs from manifest M2_cosine');
  const nbFile = data['neighbors.json']!;
  if (!isObj(nbFile.neighbors) || !Array.isArray(nbFile.popularity)) fail('neighbors.json: neighbors/popularity missing');
  const metrics = data['metrics.json']!;
  if (!isObj(metrics.models)) fail('metrics.json: models missing');
  for (const [model, entry] of Object.entries(metrics.models)) {
    const e = entry as Record<string, unknown>;
    const key = isStr(e.model_key) ? e.model_key : model;
    if (e.model_version !== versions[key]) fail(`metrics.json ${model}: model_version mismatch`);
    const ov = e.overall as Record<string, unknown> | undefined;
    for (const k of ['ndcg@10', 'recall@10', 'recall_repeat@10', 'recall_new@10']) {
      const ci = ov?.[k] as Record<string, unknown> | undefined;
      if (!ci || ![ci.mean, ci.lo, ci.hi, ci.n_users].every((x) => typeof x === 'number')) fail(`metrics.json ${model}: ${k} missing or not numeric`);
    }
  }
  if (!isObj(metrics.paired)) fail('metrics.json: paired missing');

  const products = new Map<number, Product>();
  for (const p of (data['products.json']!.products ?? []) as Product[]) products.set(p.product_id, p);
  const customers = (data['customers.json']!.customers ?? []) as Customer[];
  if (customers.length === 0) fail('customers.json: no demo customers');
  // every product referenced by what the UI renders must exist in the catalog
  for (const c of customers) {
    const r = recs[c.demo_id];
    if (!r) fail(`recommendations.json: no recommendations for ${c.demo_id}`);
    const ids = [...Object.values(r.repeat).flat(), ...r.discovery.M2_cosine].flatMap((x) => [x.product_id, x.reason_detail.because_of ?? x.product_id]);
    for (const id of [...ids, ...c.next_basket.map((x) => x.product_id)]) if (!products.has(id)) fail(`unknown product_id ${id} referenced for ${c.demo_id}`);
  }
  // playground neighbor table: every id must be a catalog product, similarities in (0, 1], popularity a ranking of the catalog
  const neighbors = new Map<number, [number, number][]>();
  for (const [k, list] of Object.entries(nbFile.neighbors as Record<string, unknown>)) {
    const i = Number(k);
    if (!products.has(i) || !Array.isArray(list)) fail(`neighbors.json: bad entry for ${k}`);
    const rows = list as unknown[];
    for (const row of rows) {
      const [j, s] = row as [unknown, unknown];
      if (!Number.isInteger(j) || !products.has(j as number) || j === i || typeof s !== 'number' || !(s > 0 && s <= 1)) fail(`neighbors.json: bad neighbor of ${k}`);
    }
    neighbors.set(i, rows as [number, number][]);
  }
  const popularity = nbFile.popularity as number[];
  if (new Set(popularity).size !== popularity.length || popularity.some((p) => !products.has(p))) fail('neighbors.json: popularity is not a ranking of catalog products');
  const categories = new Map<number, string>();
  for (const c of (data['categories.json']!.categories ?? []) as { department_id: number; name: string }[]) categories.set(c.department_id, c.name);

  const out: AppData = {
    manifest,
    products,
    categories,
    customers,
    customerNote: String(data['customers.json']!.note ?? ''),
    scoreNote: String(recsFile.score_note ?? ''),
    metricsNotes: ((metrics.notes ?? []) as unknown[]).map(String),
    metrics: metrics as unknown as Metrics,
    recs,
    neighbors,
    popularity,
    reasonIssues: new Map(),
  };
  out.reasonIssues = verifyAllReasons(out);
  performance.mark?.('ynb:data-verified');
  if (out.reasonIssues.size) console.warn('[ynb] reasons hidden after consistency check:', [...out.reasonIssues.values()]);
  return out;
}
