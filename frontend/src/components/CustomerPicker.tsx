import type { AppData, Customer, Segment } from '../data/types';
import { SEGMENTS } from '../lib/models';

interface Props {
  data: AppData;
  segment: Segment;
  customer: Customer;
  index: number;
  count: number;
  onSegment: (s: Segment) => void;
  onNext: () => void;
}

export function CustomerPicker({ data, segment, customer, index, count, onSegment, onNext }: Props) {
  const cats = customer.top_categories.map((c) => data.categories.get(c.department_id) ?? String(c.department_id)).join(' · ');
  return (
    <section aria-label="고객 선택" className="border-t border-ink">
      <div className="grid grid-cols-2 gap-x-6 md:grid-cols-4">
        {SEGMENTS.map((s, i) => (
          <button
            key={s.key}
            type="button"
            aria-pressed={segment === s.key}
            onClick={() => onSegment(s.key)}
            className={`-mt-px flex min-h-16 flex-col items-start gap-0.5 border-0 border-t-2 bg-transparent py-4 text-left transition-colors ${
              segment === s.key ? 'border-ink text-ink' : 'border-transparent text-muted hover:text-ink'
            }`}
          >
            <span className="meta">0{i + 1}</span>
            <b className="text-[15px] font-medium">{s.label}</b>
          </button>
        ))}
      </div>
      <div className="grid-12 items-end gap-y-4 border-t border-line pb-8 pt-6" aria-live="polite">
        <Stat label="지난 주문" value={customer.n_past_orders} unit="회" />
        <Stat label="주문 간격 (중앙값)" value={customer.median_interval_days} unit="일" />
        <Stat label="평균 장바구니" value={customer.mean_basket_size.toFixed(1)} unit="개" />
        <div className="col-span-12 flex flex-col gap-1.5 lg:col-span-4">
          <span className="meta">자주 담는 카테고리</span>
          <span className="font-display text-xl font-medium leading-tight tracking-[-0.02em]">{cats}</span>
        </div>
        <button
          type="button"
          onClick={onNext}
          className="col-span-12 justify-self-start whitespace-nowrap border-0 border-b border-muted bg-transparent px-0 py-1.5 text-[13px] text-ink-2 transition-colors hover:border-ink hover:text-ink lg:col-span-2 lg:justify-self-end"
        >
          같은 유형의 다른 고객 ({index + 1}/{count}) →<span className="sr-only">, 현재 고객 {customer.demo_id}</span>
        </button>
      </div>
    </section>
  );
}

function Stat({ label, value, unit }: { label: string; value: string | number; unit: string }) {
  return (
    <div className="col-span-6 flex flex-col gap-1.5 sm:col-span-4 lg:col-span-2">
      <span className="meta">{label}</span>
      <span className="font-display text-[26px] font-medium leading-tight tracking-[-0.02em]">
        {value}
        <small className="ml-0.5 font-sans text-[13px] font-normal text-ink-2">{unit}</small>
      </span>
    </div>
  );
}
