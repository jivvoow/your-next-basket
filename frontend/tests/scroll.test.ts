import { afterEach, describe, expect, it, vi } from 'vitest';
import { scrollToSection } from '../src/lib/scroll';

afterEach(() => {
  vi.restoreAllMocks();
  document.body.innerHTML = '';
});

describe('scrollToSection', () => {
  it('jumps immediately and moves focus when the user prefers reduced motion', () => {
    document.body.innerHTML = '<section id="pick"><h2>x</h2></section>';
    vi.spyOn(window, 'matchMedia').mockImplementation((q: string) => ({ matches: q.includes('reduce'), media: q }) as unknown as MediaQueryList);
    const to = vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
    const raf = vi.spyOn(window, 'requestAnimationFrame');
    scrollToSection('pick');
    expect(to).toHaveBeenCalledTimes(1);
    expect(raf).not.toHaveBeenCalled();
    expect(document.activeElement?.id).toBe('pick');
  });

  it('animates over several frames otherwise, then focuses the section', () => {
    document.body.innerHTML = '<section id="pick"></section>';
    vi.spyOn(window, 'matchMedia').mockImplementation((q: string) => ({ matches: false, media: q }) as unknown as MediaQueryList);
    const to = vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
    let now = 0;
    vi.spyOn(performance, 'now').mockImplementation(() => now);
    const frames: FrameRequestCallback[] = [];
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => (frames.push(cb), frames.length));
    scrollToSection('pick', 800);
    for (const t of [100, 400, 800]) {
      now = t;
      frames.shift()!(t);
    }
    expect(to.mock.calls.length).toBe(3);
    expect(document.activeElement?.id).toBe('pick');
  });
});
