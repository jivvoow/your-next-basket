import type { AppData, Customer, Segment } from '../data/types';
import { SEGMENTS } from '../lib/models';
import { CustomerStepper } from './home/CustomerStepper';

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

const pct = (x: number) => `${Math.round(x * 100)}%`;

/**
 * Step 1 + 2 of the home flow: choose a customer type, then read that customer's profile.
 * Every number comes from customers.json as exported (no invented traits).
 */
export function CustomerPicker({ data, segment, customer, index, count, onSegment, onPrev, onNext }: Props) {
  const seg = SEGMENTS.find((s) => s.key === segment)!;
  const cats = customer.top_categories.map((c) => ({ name: data.categories.get(c.department_id) ?? String(c.department_id), share: c.share }));
  const frequent = customer.frequent_items.slice(0, 5).map((f) => ({ name: data.products.get(f.product_id)?.name ?? String(f.product_id), count: f.count }));
  return (
    <section id="pick" aria-labelledby="pick-title" className="scroll-mt-20 border-t border-ink pt-8 outline-none">
      <p className="meta m-0 mb-2">1 · 고객 고르기</p>
      <h2 id="pick-title" className="m-0 font-display text-subsection">
        어떤 고객의 추천을 볼까요?
      </h2>
      <p className="m-0 mt-2 max-w-[68ch] text-sm text-ink-2">
        고객 유형을 고르면, 아래 추천이 <b className="font-medium text-ink">그 고객의 지난 구매 이력</b>에 맞춰 바뀝니다.
      </p>

      <div role="group" aria-label="고객 유형" className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {SEGMENTS.map((s, i) => {
          const on = segment === s.key;
          return (
            <button
              key={s.key}
              type="button"
              aria-pressed={on}
              onClick={() => onSegment(s.key)}
              className={`group flex min-h-[104px] cursor-pointer flex-col items-start gap-1 border px-3 py-3 text-left transition-[background-color,border-color,transform] duration-[var(--t-hover)] motion-safe:hover:-translate-y-px sm:px-4 sm:py-3.5 ${
                on ? 'border-ink bg-raised text-ink shadow-[inset_0_0_0_1px_var(--ink)]' : 'border-line bg-transparent text-ink-2 hover:border-ink hover:bg-tile hover:text-ink'
              }`}
            >
              <span className="flex w-full items-center justify-between gap-2">
                <span className="meta">유형 0{i + 1}</span>
                <span
                  aria-hidden="true"
                  className={`flex size-[18px] items-center justify-center border text-caption leading-none ${
                    on ? 'border-sage bg-sage text-paper' : 'border-muted bg-paper text-transparent group-hover:border-ink'
                  }`}
                >
                  ✓
                </span>
              </span>
              <b className="text-body font-medium">{s.label}</b>
              <span className="text-small text-muted">{s.desc}</span>
              <span className={`mt-auto text-tag ${on ? 'text-sage-ink' : 'text-muted'}`} aria-hidden="true">
                {on ? '선택됨' : '눌러서 선택'}
              </span>
            </button>
          );
        })}
      </div>

      <div className="mt-8 border-t border-line pb-10 pt-6" aria-live="polite">
        <p className="meta m-0 mb-2">2 · 고객 프로필</p>
        <div className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
          <div data-testid="profile-title">
            <p className="m-0 font-display text-stat-label">
              고객 {customer.demo_id}
              <span className="ml-2 border border-ink px-2 py-0.5 align-middle font-sans text-small font-normal">{seg.label}</span>
            </p>
            <p className="m-0 mt-1.5 text-small text-muted">{seg.desc} · 합성 데이터로 만든 가상 고객이에요</p>
          </div>
          <CustomerStepper index={index} count={count} segmentLabel={seg.label} demoId={customer.demo_id} onPrev={onPrev} onNext={onNext} />
        </div>

        <dl className="m-0 grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="profile-stats">
          <Stat label="지금까지 주문" value={String(customer.n_past_orders)} unit="회" />
          <Stat label="주문 주기" prefix="보통" value={String(customer.median_interval_days)} unit="일마다" />
          <Stat label="한 번에 평균" value={String(Math.round(customer.mean_basket_size))} unit="개 구매" />
          <Stat label="재구매 비중" value={pct(customer.repeat_share_history)} unit="" hint="지난 장바구니 중 전에 산 적 있는 상품" />
        </dl>

        <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
          <div className="border border-line bg-raised px-4 py-3.5">
            <p className="meta m-0 mb-2">자주 담는 카테고리</p>
            <p className="m-0 text-body">
              {cats.map((c, i) => (
                <span key={c.name}>
                  {i > 0 && <span className="text-muted"> · </span>}
                  {c.name} <span className="text-small text-muted">{pct(c.share)}</span>
                </span>
              ))}
            </p>
          </div>
          <div className="border border-line bg-raised px-4 py-3.5">
            <p className="meta m-0 mb-2">자주 산 상품 (구매 횟수)</p>
            <p className="m-0 text-body" data-testid="profile-frequent">
              {frequent.map((f, i) => (
                <span key={f.name}>
                  {i > 0 && <span className="text-muted"> · </span>}
                  {f.name} <span className="text-small text-muted">{f.count}회</span>
                </span>
              ))}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

function Stat({ label, value, unit, prefix, hint }: { label: string; value: string; unit: string; prefix?: string; hint?: string }) {
  return (
    <div className="flex flex-col gap-1.5 border border-line bg-raised px-4 py-3.5">
      <dt className="meta">{label}</dt>
      <dd className="m-0 font-display text-stat">
        {prefix && <small className="mr-1 font-sans text-small font-normal text-ink-2">{prefix}</small>}
        {value}
        {unit && <small className="ml-0.5 font-sans text-small font-normal text-ink-2">{unit}</small>}
      </dd>
      {hint && <dd className="m-0 text-caption text-muted">{hint}</dd>}
    </div>
  );
}
