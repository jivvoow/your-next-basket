import { useRef, type ReactNode } from 'react';
import { MOTION } from '../../design/motion';

/**
 * Keeps `el` at the same place on screen while the panel's height animates, so opening or closing never makes
 * the page jump (owner report 2026-11-19: opening "상세 지표 보기" sent the page upward).
 */
function holdInPlace(el: HTMLElement) {
  const top0 = el.getBoundingClientRect().top;
  const end = performance.now() + MOTION.move + 200;
  const step = () => {
    const d = el.getBoundingClientRect().top - top0;
    if (Math.abs(d) > 0.5) window.scrollBy({ top: d, behavior: 'instant' });
    if (performance.now() < end) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/** "+ / −" row that reveals the rest of a list (height animated by the .expander-panel class). */
export function Expander({ id, open, onToggle, label, children }: { id: string; open: boolean; onToggle: () => void; label: string; children: ReactNode }) {
  const btn = useRef<HTMLButtonElement>(null);
  return (
    <>
      <button
        ref={btn}
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => {
          if (btn.current) holdInPlace(btn.current);
          onToggle();
        }}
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
      {/* overflow-anchor: none — the browser's own scroll anchoring must not pick content inside the animating panel */}
      <div id={id} className="expander-panel [overflow-anchor:none]" data-open={open} inert={!open}>
        <div>{children}</div>
      </div>
    </>
  );
}
