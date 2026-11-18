import type { RepeatModel } from '../data/types';
import { MODEL_INFO, REPEAT_MODELS } from '../lib/models';

interface Props {
  value: RepeatModel;
  onChange: (m: RepeatModel) => void;
  options?: RepeatModel[];
  label?: string;
}

export function ModelSwitch({ value, onChange, options = REPEAT_MODELS, label = '추천 방식' }: Props) {
  return (
    <div role="group" aria-label={label} className="flex w-full border border-ink sm:w-auto">
      {options.map((m, i) => {
        const on = m === value;
        return (
          <button
            key={m}
            type="button"
            aria-pressed={on}
            onClick={() => !on && onChange(m)}
            className={`flex min-h-12 flex-1 flex-col items-start gap-px px-2.5 py-1.5 text-left transition-colors duration-[var(--t-hover)] sm:flex-none sm:px-4 ${
              i ? 'border-l border-ink' : ''
            } ${on ? 'bg-ink text-paper' : 'bg-transparent hover:bg-tile'}`}
          >
            <span className="text-[13px] sm:text-sm">{MODEL_INFO[m].name}</span>
            <small className="font-mono text-[10px] tracking-[0.04em] opacity-70">{MODEL_INFO[m].code}</small>
          </button>
        );
      })}
    </div>
  );
}
