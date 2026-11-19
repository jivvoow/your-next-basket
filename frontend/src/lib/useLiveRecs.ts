import { useEffect, useRef, useState } from 'react';
import type { AppData, Customer, CustomerRecs } from '../data/types';
import { apiBase, fetchLive, type FetchLike, type LiveLists } from './liveApi';

/** off = no server configured · loading = asking · live = verified LIVE lists shown · fallback = server failed, precomputed kept */
export type LiveStatus = 'off' | 'loading' | 'live' | 'fallback';

/**
 * Lists for the selected customer: PRECOMPUTED immediately, replaced by verified LIVE M1 / M0 / M2 when the server
 * answers. M3-B always stays precomputed. Verified answers are cached per customer for the session.
 */
export function useLiveRecs(data: AppData, customer: Customer, opts: { base?: string | null; fetchImpl?: FetchLike } = {}): { recs: CustomerRecs; status: LiveStatus } {
  const base = opts.base === undefined ? apiBase() : opts.base;
  const cache = useRef(new Map<string, LiveLists>());
  const failed = useRef(new Set<string>());
  const id = customer.demo_id;
  const [, force] = useState(0);

  useEffect(() => {
    if (!base || cache.current.has(id) || failed.current.has(id)) return;
    const ctrl = new AbortController();
    fetchLive(base, data, customer, { signal: ctrl.signal, fetchImpl: opts.fetchImpl })
      .then((lists) => cache.current.set(id, lists))
      .catch((e: Error) => {
        if (ctrl.signal.aborted) return; // customer changed: not a server failure
        failed.current.add(id);
        console.warn(`[ynb] LIVE recommendations unavailable for ${id}, showing precomputed lists:`, e.message);
      })
      .finally(() => {
        if (ctrl.signal.aborted) return;
        force((n) => n + 1);
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one request per customer; data/customer identity follow `id`
  }, [base, id, data]);

  const pre = data.recs[id]!;
  const live = cache.current.get(id);
  if (live) return { recs: { repeat: { M1: live.M1, M0: live.M0, M3_B: pre.repeat.M3_B }, discovery: { M2_cosine: live.M2_cosine } }, status: 'live' };
  if (!base) return { recs: pre, status: 'off' };
  return { recs: pre, status: failed.current.has(id) ? 'fallback' : 'loading' };
}
