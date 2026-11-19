import type { ReactNode } from 'react';
import { SectionIndex } from './SectionHeader';

/**
 * One page grid for every page (2026-11-19, symmetric layout): a 2-column index on the left, content in the
 * remaining 10 columns — the same 2/10 split as the Home sections, so titles, paragraphs and tables of
 * every page start on the same vertical line. Below `md` the index sits above the content.
 */
export function PageHeader({ index, title, children, titleId = 'page-title' }: { index?: string; title: string; titleId?: string; children?: ReactNode }) {
  return (
    <header className="grid-12 border-b border-line pb-8 pt-12 md:pt-16">
      {/* the index is optional: pages whose index would only repeat the title leave the column empty */}
      {index && <p className="col-span-12 m-0 mb-3 text-small text-ink-2 md:col-span-2 md:mb-0 md:mt-3">{index}</p>}
      <div className={`col-span-12 min-w-0 md:col-span-10${index ? '' : ' md:col-start-3'}`}>
        <h1 id={titleId} className="m-0 font-display text-page">
          {title}
        </h1>
        {children}
      </div>
    </header>
  );
}

/** Lead paragraph under a page title. */
export function PageLead({ children }: { children: ReactNode }) {
  return <p className="m-0 mt-4 max-w-text text-body leading-prose text-ink-2">{children}</p>;
}

/** Sage-ruled note under the lead. */
export function PageNote({ children }: { children: ReactNode }) {
  return (
    <p className="m-0 mt-3 max-w-text border-l-2 border-sage pl-3 text-small leading-prose text-ink-2" role="note">
      {children}
    </p>
  );
}

/** Numbered page section: "01 / label" index column + h2 (+ intro) and content. */
export function PageSection({ number, label, title, id, intro, last = false, children }: {
  number: string;
  label: string;
  title: string;
  id: string;
  intro?: ReactNode;
  last?: boolean;
  children?: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className={`grid-12 py-10 ${last ? '' : 'border-b border-ink'}`}>
      <SectionIndex number={number} label={label} className="col-span-12 mb-3 md:col-span-2 md:mb-0 md:mt-1.5" />
      <div className="col-span-12 min-w-0 md:col-span-10">
        <h2 id={id} className="m-0 font-display text-subsection">
          {title}
        </h2>
        {intro && <div className="mt-3 max-w-text text-sm leading-prose text-ink-2">{intro}</div>}
        <div className="mt-6">{children}</div>
      </div>
    </section>
  );
}
