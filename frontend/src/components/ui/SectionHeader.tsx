import type { ReactNode } from 'react';

/** Section index in the left column: serif numeral (same family as the card rank numerals) over a
 *  plain-text label ("01 / 다시 구매"). Margins come from `className`. (2026-11-19: was 11px mono for both.) */
export function SectionIndex({ number, label, className = '' }: { number: string; label: string; className?: string }) {
  return (
    <p className={`m-0 flex flex-col gap-1${className ? ` ${className}` : ''}`}>
      <span className="font-latin text-index text-ink">{number}</span>
      <span className="text-small text-ink-2">{label}</span>
    </p>
  );
}

/** Stacked header used on /compare: index, title, optional description. */
export function SectionHeader({ index, title, id, children }: { index: string; title: string; id: string; children?: ReactNode }) {
  return (
    <div className="mb-6">
      <p className="meta m-0 mb-2">{index}</p>
      <h2 id={id} className="m-0 font-display text-subsection">
        {title}
      </h2>
      {children && <div className="mt-3 max-w-text text-sm leading-prose text-ink-2">{children}</div>}
    </div>
  );
}
