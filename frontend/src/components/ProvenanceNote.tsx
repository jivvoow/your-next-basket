import type { Provenance } from '../data/types';

/** Plain-language provenance (B option, 2026-11-19). Model versions live in the detail panel and the footer. */
export const PROVENANCE_TEXT: Record<Provenance, string> = {
  LIVE: '서버에서 방금 계산한 추천이에요',
  PRECOMPUTED: '미리 계산해 둔 추천이에요',
  BROWSER: '브라우저에서 바로 계산했어요',
};

/** One short line under a list. The raw provenance / version stay machine-readable as data attributes. */
export function ProvenanceNote({ provenance, version, testId, className = '' }: { provenance: Provenance | undefined; version: string | undefined; testId: string; className?: string }) {
  if (!provenance) return null;
  return (
    <p className={`m-0 text-note text-muted${className ? ` ${className}` : ''}`} data-testid={testId} data-provenance={provenance} data-model-version={version}>
      {PROVENANCE_TEXT[provenance]} · 검증된 데이터
    </p>
  );
}
