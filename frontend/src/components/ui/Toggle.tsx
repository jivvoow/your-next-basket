import type { ReactNode } from 'react';

/** Square switch + label (used for "실제 다음 장바구니와 비교"). */
export function Toggle({ checked, onChange, className = '', children }: { checked: boolean; onChange: (v: boolean) => void; className?: string; children: ReactNode }) {
  return (
    <label className={`flex cursor-pointer select-none items-center gap-2.5 text-small text-ink-2${className ? ` ${className}` : ''}`}>
      <input type="checkbox" className="switch" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {children}
    </label>
  );
}
