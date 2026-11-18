import type { ReactNode } from 'react';

/**
 * Switch + label shown as a clickable control: bordered box, hover state and a visible on/off word.
 * The input keeps role checkbox and the label text as its accessible name (the on/off word is aria-hidden).
 */
export function Toggle({ checked, onChange, className = '', children }: { checked: boolean; onChange: (v: boolean) => void; className?: string; children: ReactNode }) {
  return (
    <label
      className={`flex min-h-11 cursor-pointer select-none items-center gap-2.5 border px-3 text-small transition-colors duration-[var(--t-hover)] ${
        checked ? 'border-sage bg-sage-wash text-ink' : 'border-line text-ink-2 hover:border-ink hover:text-ink'
      }${className ? ` ${className}` : ''}`}
    >
      <input type="checkbox" className="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {children}
      <span className={`font-mono text-tag ${checked ? 'text-sage-ink' : 'text-muted'}`} aria-hidden="true">
        {checked ? '켜짐' : '꺼짐'}
      </span>
    </label>
  );
}
