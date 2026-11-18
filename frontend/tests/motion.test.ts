import { describe, expect, it } from 'vitest';
import { applyMotionTokens, LAYOUT_TRANSITION, MOTION, PANEL_TRANSITION, SCRIM_TRANSITION } from '../src/design/motion';

describe('motion tokens — one source for CSS and Motion', () => {
  it('keeps the timings of the approved design (ms)', () => {
    expect(MOTION).toMatchObject({ hover: 220, fade: 320, move: 420, enter: 360, enterDelay: 160, graphic: 480 });
    expect(MOTION.ease).toEqual([0.2, 0.7, 0.2, 1]);
  });

  it('derives the Motion transitions from the tokens', () => {
    expect(LAYOUT_TRANSITION.layout.duration).toBe(0.42);
    expect(LAYOUT_TRANSITION.opacity).toMatchObject({ duration: 0.36, delay: 0.16 });
    expect(PANEL_TRANSITION).toEqual({ duration: 0.32, ease: MOTION.ease });
    expect(SCRIM_TRANSITION).toEqual({ duration: 0.32 });
  });

  it('writes the CSS variables used by index.css', () => {
    const el = document.createElement('div');
    applyMotionTokens(el);
    expect(el.style.getPropertyValue('--t-hover')).toBe('220ms');
    expect(el.style.getPropertyValue('--t-fade')).toBe('320ms');
    expect(el.style.getPropertyValue('--t-move')).toBe('420ms');
    expect(el.style.getPropertyValue('--t-graphic')).toBe('480ms');
    expect(el.style.getPropertyValue('--ease')).toBe('cubic-bezier(0.2, 0.7, 0.2, 1)');
  });
});
