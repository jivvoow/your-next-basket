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

/** "어떤 고객의 추천을 볼까요?" — four selectable customer types + the selected customer's profile. */
export function CustomerPicker({ data, segment, customer, index, count, onSegment, onNext }: Props) {
  const cats = customer.top_categories.map((c) => data.categories.get(c.department_id) ?? String(c.department_id)).join(' · ');
  const segLabel = SEGMENTS.find((s) => s.key === segment)?.label ?? segment;
  return (
    <section aria-labelledby="pick-title" className="border-t border-ink pt-8">
      <h2 id="pick-title" className="m-0 font-display text-subsection">
        어떤 고객의 추천을 볼까요?
      </h2>
      <p className="m-0 mt-2 text-sm text-ink-2">서로 다른 구매 습관을 가진 가상 고객 예시를 볼 수 있어요.</p>

      <div role="group" aria-label="고객 유형" className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {SEGMENTS.map((s, i) => {
          const on = segment === s.key;
          return (
            <button
              key={s.key}
              type="button"
              aria-pressed={on}
              onClick={() => onSegment(s.key)}
              className={`flex min-h-[92px] cursor-pointer flex-col items-start gap-1 px-3 py-3 sm:px-4 sm:py-3.5 text-left transition-colors duration-[var(--t-hover)] ${
                on ? 'border border-ink bg-raised text-ink shadow-[inset_0_0_0_1px_var(--ink)]' : 'border border-line bg-transparent text-ink-2 hover:border-ink-2 hover:bg-tile hover:text-ink'
              }`}
            >
              <span className="flex w-full items-center justify-between gap-2">
                <span className="meta">0{i + 1}</span>
                <span className={`text-tag ${on ? 'text-sage-ink' : 'text-muted'}`} aria-hidden="true">
                  {on ? '✓ 선택됨' : '선택'}
                </span>
              </span>
              <b className="text-body font-medium">{s.label}</b>
              <span className="text-small text-muted">{s.desc}</span>
            </button>
          );
        })}
      </div>

      <div className="mt-8 border-t border-line pb-8 pt-6" aria-live="polite">
        <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
          <p className="m-0 text-body" data-testid="profile-title">
            <span className="meta mr-2">고객 프로필</span>
            <b className="font-medium">가상 고객 {customer.demo_id}</b>
            <span className="text-ink-2"> · {segLabel}</span>
          </p>
          <button
            type="button"
            onClick={onNext}
            className="whitespace-nowrap border-0 border-b border-muted bg-transparent px-0 py-1.5 text-small text-ink-2 transition-colors hover:border-ink hover:text-ink"
          >
            같은 유형의 다른 고객 보기 ({index + 1}/{count}) →<span className="sr-only">, 현재 고객 {customer.demo_id}</span>
          </button>
        </div>
        <div className="grid-12 items-end gap-y-4">
          <Stat label="지금까지 주문" value={customer.n_past_orders} unit="회" />
          <Stat label="주문 주기" prefix="보통" value={customer.median_interval_days} unit="일마다" />
          <Stat label="한 번에 평균" value={Math.round(customer.mean_basket_size)} unit="개 구매" />
          <div className="col-span-12 flex flex-col gap-1.5 lg:col-span-6">
            <span className="meta">자주 담는 카테고리</span>
            <span className="font-display text-stat-label">{cats}</span>
          </div>
        </div>
      </div>
    </section>
  );
}

function Stat({ label, value, unit, prefix }: { label: string; value: string | number; unit: string; prefix?: string }) {
  return (
    <div className="col-span-6 flex flex-col gap-1.5 sm:col-span-4 lg:col-span-2">
      <span className="meta">{label}</span>
      <span className="font-display text-stat">
        {prefix && <small className="mr-1 font-sans text-small font-normal text-ink-2">{prefix}</small>}
        {value}
        <small className="ml-0.5 font-sans text-small font-normal text-ink-2">{unit}</small>
      </span>
    </div>
  );
}
