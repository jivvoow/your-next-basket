import type { ReactNode } from 'react';

export interface RankColumnRow {
  key: number;
  rank: number;
  name: string;
  hit: boolean;
  /** right-hand note: rank in the other list, or the rank change */
  note: ReactNode;
  noteClass?: string;
}

/** One Top-10 list of the /compare side-by-side view. */
export function RankColumn({ caption, label, rows }: { caption: ReactNode; label: string; rows: RankColumnRow[] }) {
  return (
    <div>
      <p className="meta m-0 mb-2">{caption}</p>
      <ol className="m-0 list-none border-t border-ink p-0" aria-label={label}>
        {rows.map((r) => (
          <li key={r.key} className="grid grid-cols-[28px_minmax(0,1fr)_auto] items-baseline gap-x-3 border-b border-line py-2.5 text-sm">
            <span className="font-latin text-lg leading-none">{r.rank}</span>
            <span className="min-w-0">
              {r.name}
              {r.hit && <span className="ml-1.5 text-xs text-sage-ink">✓ 실제로 담음</span>}
            </span>
            <span className={`text-xs ${r.noteClass ?? 'text-muted'}`}>{r.note}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
