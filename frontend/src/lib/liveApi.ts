// Phase 5 (D-018 option A): LIVE M1 / M0 / M2 from the FastAPI server, with the precomputed lists as fallback.
//
// The page always renders the manifest-verified PRECOMPUTED lists first. When VITE_API_URL is set, it asks the
// server for the selected customer; the LIVE answer replaces those three lists ONLY if every check below passes.
// Anything else (no URL, network error, timeout, HTTP error, bad shape, wrong version, reason mismatch, or a list
// that disagrees with the verified snapshot of the same model version) keeps the PRECOMPUTED lists — the UI
// never shows unverified records. M3-B is never fetched: it is precomputed by design.

import type { AppData, Customer, ModelKey, RecItem } from '../data/types';
import { verifyReason } from './verifyReason';

export const LIVE_TIMEOUT_MS = 8000;
const LIVE_MODELS = [
  ['repeat', 'M1'],
  ['repeat', 'M0'],
  ['discovery', 'M2_cosine'],
] as const;

export interface LiveLists {
  M1: RecItem[];
  M0: RecItem[];
  M2_cosine: RecItem[];
}

export class LiveRejected extends Error {
  override name = 'LiveRejected';
}

/** The API base URL baked in at build time (public value, never a secret), or null when the server is not used. */
export function apiBase(): string | null {
  const v = (import.meta.env.VITE_API_URL as string | undefined)?.trim();
  return v ? v.replace(/\/+$/, '') : null;
}

const isObj = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);

/** Same fields as the snapshot except provenance; scores may differ only by float noise. */
function sameRecord(a: RecItem, b: RecItem): boolean {
  return (
    a.rank === b.rank &&
    a.product_id === b.product_id &&
    a.source === b.source &&
    a.model_version === b.model_version &&
    a.reason === b.reason &&
    Math.abs(a.score - b.score) <= 1e-9 * Math.max(1, Math.abs(b.score)) &&
    JSON.stringify(a.reason_detail) === JSON.stringify(b.reason_detail)
  );
}

/** Validate a server answer for `customer`. Throws LiveRejected with the first problem found. */
export function checkLive(body: unknown, data: AppData, customer: Customer): LiveLists {
  const no = (msg: string): never => {
    throw new LiveRejected(msg);
  };
  if (!isObj(body)) no('response is not an object');
  const b = body as Record<string, unknown>;
  if (b.dataset !== 'synthetic') no(`dataset is '${String(b.dataset)}'`);
  if (b.demo_id !== customer.demo_id) no('response is for another customer');
  const pre = data.recs[customer.demo_id]!;
  const lamRaw = data.manifest.models.M1?.params?.lambda;
  const lambda = typeof lamRaw === 'number' ? lamRaw : null;
  const out: Partial<LiveLists> = {};
  for (const [section, model] of LIVE_MODELS) {
    const sec = b[section];
    const items = isObj(sec) ? sec[model] : undefined;
    if (!Array.isArray(items)) no(`${section}.${model} missing`);
    const list = items as RecItem[];
    const snap: RecItem[] = section === 'repeat' ? pre.repeat[model as 'M1' | 'M0'] : pre.discovery.M2_cosine;
    if (list.length !== snap.length) no(`${model}: ${list.length} items, expected ${snap.length}`);
    const version = data.manifest.models[model]!.model_version;
    const m1ByProduct = new Map(pre.repeat.M1.map((x) => [x.product_id, x]));
    list.forEach((it, i) => {
      if (!isObj(it)) no(`${model}[${i}] is not an object`);
      if (it.provenance !== 'LIVE') no(`${model}[${i}] provenance ${String(it.provenance)}`);
      if (it.model_version !== version) no(`${model}[${i}] model_version ${String(it.model_version)} != manifest ${version}`);
      if (it.rank !== i + 1) no(`${model}[${i}] rank ${String(it.rank)}`);
      if (!data.products.has(it.product_id)) no(`${model}[${i}] unknown product ${String(it.product_id)}`);
      const problems = verifyReason(it, { data, customer, model: model as ModelKey, m1ByProduct, lambda });
      if (problems.length) no(`${model}[${i}] reason check: ${problems.join('; ')}`);
      if (!sameRecord(it, snap[i]!)) no(`${model}[${i}] differs from the verified snapshot of the same model version`);
    });
    out[model] = list;
  }
  return out as LiveLists;
}

export type FetchLike = (url: string, init: { signal: AbortSignal; headers: Record<string, string> }) => Promise<Pick<Response, 'ok' | 'status' | 'json'>>;

/** Fetch + validate. Rejects (never resolves with unverified data) on any failure, including the timeout. */
export async function fetchLive(
  base: string,
  data: AppData,
  customer: Customer,
  { signal, timeoutMs = LIVE_TIMEOUT_MS, fetchImpl = fetch as unknown as FetchLike }: { signal?: AbortSignal; timeoutMs?: number; fetchImpl?: FetchLike } = {},
): Promise<LiveLists> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(new LiveRejected(`timeout after ${timeoutMs} ms`)), timeoutMs);
  const onAbort = () => ctrl.abort(signal?.reason);
  signal?.addEventListener('abort', onAbort);
  try {
    const res = await fetchImpl(`${base}/api/recommendations/${encodeURIComponent(customer.demo_id)}`, { signal: ctrl.signal, headers: { Accept: 'application/json' } });
    if (!res.ok) throw new LiveRejected(`HTTP ${res.status}`);
    return checkLive(await res.json(), data, customer);
  } catch (e) {
    if (e instanceof LiveRejected) throw e;
    if (ctrl.signal.aborted && ctrl.signal.reason instanceof LiveRejected) throw ctrl.signal.reason;
    throw new LiveRejected(`request failed: ${(e as Error).message ?? String(e)}`);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', onAbort);
  }
}
