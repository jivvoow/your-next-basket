import type { ReactNode } from 'react';

/**
 * Switch + label shown as a clickable control: bordered box, hover state, sage background when on.
 * The input keeps role checkbox and the label text as its accessible name.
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
    </label>
  );
}
