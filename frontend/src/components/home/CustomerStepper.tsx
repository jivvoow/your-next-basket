/** "‹ 이전 · 1 / 6 · 다음 ›" — move between customers of the selected type (used in the hero and the profile). */
export function CustomerStepper({ index, count, segmentLabel, demoId, onPrev, onNext, compact = false }: {
  index: number;
  count: number;
  segmentLabel: string;
  demoId: string;
  onPrev: () => void;
  onNext: () => void;
  compact?: boolean;
}) {
  const btn = 'inline-flex min-h-11 min-w-11 items-center justify-center gap-1 border border-ink bg-paper px-2.5 text-small text-ink transition-colors hover:bg-ink hover:text-paper';
  return (
    <div className="flex items-center gap-2" role="group" aria-label={`${segmentLabel} 고객 넘기기`}>
      <button type="button" onClick={onPrev} aria-label={`${segmentLabel}의 이전 고객 보기`} className={btn}>
        <span aria-hidden="true">‹</span>
        {!compact && <span aria-hidden="true">이전</span>}
      </button>
      <span className="min-w-[3.5rem] text-center font-mono text-small text-ink-2" aria-live="polite">
        {index + 1} / {count}
        <span className="sr-only">, 현재 고객 {demoId}</span>
      </span>
      <button type="button" onClick={onNext} aria-label={`${segmentLabel}의 다음 고객 보기`} className={btn}>
        {!compact && <span aria-hidden="true">다음</span>}
        <span aria-hidden="true">›</span>
      </button>
    </div>
  );
}
