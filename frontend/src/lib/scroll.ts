import { MOTION } from '../design/motion';

const HEADER_OFFSET = 80; // sticky header height + a little air

/**
 * Smooth, slightly slower scroll to an element (ease-in-out), then move keyboard focus there.
 * With prefers-reduced-motion the jump is immediate.
 */
export function scrollToSection(id: string, durationMs: number = MOTION.move * 2): void {
  const el = document.getElementById(id);
  if (!el) return;
  const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const target = Math.max(0, el.getBoundingClientRect().top + window.scrollY - HEADER_OFFSET);
  const focus = () => {
    if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1');
    el.focus({ preventScroll: true });
  };
  if (reduce || typeof requestAnimationFrame !== 'function') {
    window.scrollTo(0, target);
    focus();
    return;
  }
  const start = window.scrollY;
  const dist = target - start;
  const t0 = performance.now();
  const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
  const step = (now: number) => {
    const t = Math.min(1, (now - t0) / durationMs);
    window.scrollTo(0, start + dist * ease(t));
    if (t < 1) requestAnimationFrame(step);
    else focus();
  };
  requestAnimationFrame(step);
}
