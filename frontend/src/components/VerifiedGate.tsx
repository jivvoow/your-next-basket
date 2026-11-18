import type { ReactNode } from 'react';
import { useDataState } from '../data/DataContext';
import type { AppData } from '../data/types';
import { LoadErrorScreen, LoadingScreen, VerificationFailedScreen } from './StatusScreens';

/** Renders children only with verified data (D-022/D-024); otherwise one of the three status screens. */
export function VerifiedGate({ children }: { children: (data: AppData) => ReactNode }) {
  const { state, retry } = useDataState();
  if (state.status === 'loading') return <LoadingScreen />;
  if (state.status === 'invalid') return <VerificationFailedScreen message={state.message} />;
  if (state.status === 'error') return <LoadErrorScreen message={state.message} onRetry={retry} />;
  return <>{children(state.data)}</>;
}
