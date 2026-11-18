import type { ReactNode } from 'react';

/** Two-line section number in mono ("01 / 다시 구매"). Margins come from `className`.
 *  `tight` keeps the inherited line-height (used by the short "03 더 알아보기" row). */
export function SectionIndex({ number, label, className = '', tight = false }: { number: string; label: string; className?: string; tight?: boolean }) {
  return (
    <p className={`meta m-0${tight ? '' : ' leading-[1.7]'}${className ? ` ${className}` : ''}`}>
      {number}
      <br />
      {label}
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
      {children && <div className="mt-3 max-w-[68ch] text-sm leading-[1.7] text-ink-2">{children}</div>}
    </div>
  );
}
