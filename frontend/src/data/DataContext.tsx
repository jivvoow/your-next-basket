import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { DataLoadError, DataVerificationError, loadVerifiedData, type FetchBytes } from './loader';
import type { AppData } from './types';

export type DataState =
  | { status: 'loading' }
  | { status: 'ready'; data: AppData }
  | { status: 'invalid'; message: string } // verification failed: never show any recommendation
  | { status: 'error'; message: string }; // could not load: offer retry

const Ctx = createContext<{ state: DataState; retry: () => void } | null>(null);

export function DataProvider({ children, fetcher }: { children: ReactNode; fetcher?: FetchBytes }) {
  const [state, setState] = useState<DataState>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let alive = true;
    setState({ status: 'loading' });
    loadVerifiedData(fetcher)
      .then((data) => alive && setState({ status: 'ready', data }))
      .catch((e: unknown) => {
        if (!alive) return;
        if (e instanceof DataVerificationError) setState({ status: 'invalid', message: e.message });
        else if (e instanceof DataLoadError) setState({ status: 'error', message: e.message });
        else setState({ status: 'error', message: e instanceof Error ? e.message : String(e) });
      });
    return () => {
      alive = false;
    };
  }, [attempt, fetcher]);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return <Ctx.Provider value={{ state, retry }}>{children}</Ctx.Provider>;
}

export function useDataState() {
  const v = useContext(Ctx);
  if (!v) throw new Error('useDataState outside DataProvider');
  return v;
}
