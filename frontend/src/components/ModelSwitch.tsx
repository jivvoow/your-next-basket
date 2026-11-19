import type { RepeatModel } from '../data/types';
import { MODEL_INFO, REPEAT_MODELS } from '../lib/models';
import { InfoTip } from './ui/InfoTip';

interface Props {
  value: RepeatModel;
  onChange: (m: RepeatModel) => void;
  options?: RepeatModel[];
  label?: string;
}

/**
 * Model buttons: user-facing name + technical name (M1 / M3-B / M0, LightGBM) as a visible secondary line.
 * Each button explains itself on hover / keyboard focus (tooltip, also exposed as aria-describedby);
 * the ⓘ button lists all explanations for touch users.
 */
export function ModelSwitch({ value, onChange, options = REPEAT_MODELS, label = '추천 방식' }: Props) {
  return (
    <div className="flex w-full items-center gap-2 sm:w-auto">
      <div role="group" aria-label={label} className="flex min-w-0 flex-1 border border-sage sm:flex-none">
        {options.map((m, i) => {
          const on = m === value;
          const tip = `model-tip-${label.replace(/\s/g, '')}-${m}`;
          return (
            <div key={m} className={`group relative flex flex-1 sm:flex-none ${i ? 'border-l border-sage' : ''}`}>
              <button
                type="button"
                aria-pressed={on}
                aria-describedby={tip}
                onClick={() => !on && onChange(m)}
                className={`flex min-h-12 w-full flex-col items-start gap-0.5 px-2.5 py-1.5 text-left transition-colors duration-[var(--t-hover)] sm:px-4 ${
                  on ? 'bg-sage text-paper' : 'bg-transparent text-ink hover:bg-sage-wash'
                }`}
              >
                <span className="text-small font-medium sm:text-sm">{MODEL_INFO[m].name}</span>
                <small className={`font-mono text-tag tracking-[0.03em] ${on ? 'text-paper/80' : 'text-muted'}`}>{MODEL_INFO[m].code}</small>
              </button>
              <span
                role="tooltip"
                id={tip}
                className={`pointer-events-none absolute top-full z-30 mt-2 hidden w-[240px] border border-ink bg-raised px-3 py-2.5 text-left text-small leading-[1.55] text-ink-2 group-hover:block group-has-[:focus-visible]:block ${
                  i === options.length - 1 ? 'right-0' : 'left-0'
                }`}
              >
                <b className="block font-medium text-ink">
                  {MODEL_INFO[m].name} <span className="font-mono text-tag text-muted">{MODEL_INFO[m].code}</span>
                </b>
                {MODEL_INFO[m].short}
              </span>
            </div>
          );
        })}
      </div>
      <InfoTip label={`${label} 설명 보기`} align="right">
        {options.map((m) => (
          <span key={m}>
            <b className="font-medium text-ink">{MODEL_INFO[m].name}</b> <span className="font-mono text-tag text-muted">{MODEL_INFO[m].code}</span>
            <br />
            {MODEL_INFO[m].short}
          </span>
        ))}
      </InfoTip>
    </div>
  );
}
