// Motion tokens — the single source for animation timing (CSS and Motion share these values).
// CSS reads them as --t-hover / --t-fade / --t-move / --t-graphic / --ease, which
// applyMotionTokens() writes onto <html> at start-up (src/main.tsx).
// Durations are in milliseconds.

export const MOTION = {
  hover: 220, // background/colour changes on hover, toggles
  fade: 320, // scrim + detail panel
  move: 420, // rank re-ordering, expanders
  enter: 360, // newly added product fades in
  enterDelay: 160,
  graphic: 480, // package graphic lift on card hover
  ease: [0.2, 0.7, 0.2, 1] as const,
};

const s = (ms: number) => ms / 1000;

/** Motion (motion/react) transition for cards and rows when the model changes. */
export const LAYOUT_TRANSITION = {
  layout: { duration: s(MOTION.move), ease: MOTION.ease },
  opacity: { duration: s(MOTION.enter), delay: s(MOTION.enterDelay), ease: 'easeOut' as const },
  y: { duration: s(MOTION.enter), delay: s(MOTION.enterDelay), ease: 'easeOut' as const },
};

/** Scrim and detail panel. */
export const PANEL_TRANSITION = { duration: s(MOTION.fade), ease: MOTION.ease };
export const SCRIM_TRANSITION = { duration: s(MOTION.fade) };

export function applyMotionTokens(root: HTMLElement = document.documentElement): void {
  root.style.setProperty('--t-hover', `${MOTION.hover}ms`);
  root.style.setProperty('--t-fade', `${MOTION.fade}ms`);
  root.style.setProperty('--t-move', `${MOTION.move}ms`);
  root.style.setProperty('--t-graphic', `${MOTION.graphic}ms`);
  root.style.setProperty('--ease', `cubic-bezier(${MOTION.ease.join(', ')})`);
}
