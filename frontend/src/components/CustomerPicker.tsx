import type { AppData, Customer, Segment } from '../data/types';
import { customerLabel, SEGMENTS } from '../lib/models';
import { CustomerStepper } from './home/CustomerStepper';
import { SectionIndex } from './ui/SectionHeader';

interface Props {
  data: AppData;
  segment: Segment;
  customer: Customer;
  index: number;
  count: number;
  onSegment: (s: Segment) => void;
  onPrev: () => void;
  onNext: () => void;
}

/** All customer controls in one place: type cards, then the selected customer in one line with prev / next. */
export function CustomerPicker({ data, segment, customer, index, count, onSegment, onPrev, onNext }: Props) {
  const seg = SEGMENTS.find((s) => s.key === segment)!;
  const name = customerLabel(customer.demo_id);
  const frequent = customer.frequent_items.slice(0, 3).map((f) => data.products.get(f.product_id)?.name ?? String(f.product_id));
  return (
    <section id="pick" aria-labelledby="pick-title" className="grid-12 scroll-mt-20 border-t border-ink pb-10 pt-8 outline-none">
      <SectionIndex number="01" label="고객 선택" className="col-span-12 mb-3 md:col-span-2 md:mb-0 md:mt-1" />
      <div className="col-span-12 min-w-0 md:col-span-10">
      <h2 id="pick-title" className="m-0 font-display text-subsection">
        어떤 고객의 추천을 볼까요?
      </h2>
      <p className="m-0 mt-2 max-w-text text-sm leading-prose text-ink-2">고객을 고르면 아래 추천이 그 고객의 지난 구매 이력에 맞춰 바뀝니다.</p>

      <div role="group" aria-label="고객 유형" className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {SEGMENTS.map((s) => {
          const on = segment === s.key;
          return (
            <button
              key={s.key}
              type="button"
              aria-pressed={on}
              onClick={() => onSegment(s.key)}
              className={`group flex min-h-[88px] cursor-pointer flex-col items-start gap-1 border px-3 py-3 text-left transition-[background-color,border-color,transform] duration-[var(--t-hover)] motion-safe:hover:-translate-y-px sm:px-4 sm:py-3.5 ${
                on ? 'border-ink bg-raised text-ink shadow-[inset_0_0_0_1px_var(--ink)]' : 'border-line bg-transparent text-ink-2 hover:border-ink hover:bg-tile hover:text-ink'
              }`}
            >
              <span className="flex w-full items-start justify-between gap-2">
                <b className="text-body font-medium">{s.label}</b>
                <span
                  aria-hidden="true"
                  className={`mt-0.5 flex size-[18px] shrink-0 items-center justify-center border text-caption leading-none ${
                    on ? 'border-sage bg-sage text-paper' : 'border-muted bg-paper text-transparent group-hover:border-ink'
                  }`}
                >
                  ✓
                </span>
              </span>
              <span className="text-small text-muted">{s.desc}</span>
            </button>
          );
        })}
      </div>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-l-2 border-sage pl-4" aria-live="polite">
        <div data-testid="profile-title">
          <p className="m-0 text-body">
            <b className="font-medium text-ink">{name}</b>
            <span className="text-ink-2">
              {' '}
              · {seg.label} · 주문 {customer.n_past_orders}회 · 평균 주문 간격 {customer.median_interval_days}일
            </span>
          </p>
          <p className="m-0 mt-1 text-small text-muted" data-testid="profile-frequent">
            자주 산 상품: {frequent.join(', ')}
          </p>
        </div>
        <CustomerStepper index={index} count={count} segmentLabel={seg.label} customerName={name} onPrev={onPrev} onNext={onNext} />
      </div>
      </div>
    </section>
  );
}
