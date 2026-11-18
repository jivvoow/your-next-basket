import type { ReactNode } from 'react';

/** "+ / −" row that reveals the rest of a list (height animated by the .expander-panel class). */
export function Expander({ id, open, onToggle, label, children }: { id: string; open: boolean; onToggle: () => void; label: string; children: ReactNode }) {
  return (
    <>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={onToggle}
        className="mt-12 flex w-full items-center justify-between border-0 border-b border-t border-b-line border-t-ink bg-transparent py-4 text-left text-sm transition-colors hover:bg-tile"
      >
        <span>
          {open ? '접기' : label}
          {/* keeps the open state's name unique and tied to its list ("접기: Top 10 …"); visible text unchanged */}
          {open && <span className="sr-only">: {label}</span>}
        </span>
        <span className="w-6 text-center font-mono text-base" aria-hidden="true">
          {open ? '−' : '+'}
        </span>
      </button>
      <div id={id} className="expander-panel" data-open={open} inert={!open}>
        <div>{children}</div>
      </div>
    </>
  );
}
