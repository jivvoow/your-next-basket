import { AnimatePresence, m } from 'motion/react';
import { useEffect, useRef } from 'react';
import { PANEL_TRANSITION, SCRIM_TRANSITION } from '../design/motion';
import type { ModelKey, Product, RecItem } from '../data/types';
import { FEATURE_LABEL, MODEL_INFO } from '../lib/models';
import { PackageGraphic } from './PackageGraphic';
import { PROVENANCE_TEXT } from './ProvenanceNote';

export interface DrawerTarget {
  item: RecItem;
  model: ModelKey;
  returnFocus: HTMLElement | null;
}

interface Props {
  target: DrawerTarget | null;
  products: Map<number, Product>;
  compare: boolean;
  hits: Set<number>;
  /** consistency problems of this record (4-7); when present, no reason or detail is shown */
  issues?: string[];
  onClose: () => void;
}

function DetailRows({ item, model, products }: { item: RecItem; model: ModelKey; products: Map<number, Product> }) {
  const d = item.reason_detail;
  const rows: [string, string][] = [];
  if (model === 'M1' && d.n_orders !== undefined) {
    rows.push(['지난 주문', `${d.n_orders}번 중 ${d.freq}번 구매`]);
    rows.push(['마지막 구매', d.orders_since_last === 1 ? '직전 주문' : `${d.orders_since_last}번 전 주문`]);
    rows.push(['최근 가중치', `λ ${d.lambda}`]);
  }
  if (model === 'M0' && d.pop_rank !== undefined) {
    rows.push(['전체 순위', `${d.pop_rank}위`]);
    rows.push(['포함된 주문', `${(d.pop_count ?? 0).toLocaleString('ko-KR')}건 (학습 고객)`]);
  }
  if (model === 'M2_cosine' && d.because_of !== undefined) {
    rows.push(['기여 상품', products.get(d.because_of)?.name ?? String(d.because_of)]);
    rows.push(['기여 비중', `${Math.round((d.because_share ?? 0) * 100)}%`]);
  }
  if (!rows.length) return null;
  return (
    <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-detail">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted">{k}</dt>
          <dd className="m-0">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function Contributions({ item }: { item: RecItem }) {
  const cs = item.reason_detail.top_contributions;
  if (!cs?.length) return null;
  const max = Math.max(...cs.map((c) => c.value));
  return (
    <div className="flex flex-col gap-3 text-small">
      <span className="meta">점수를 높인 요인 · {item.reason_detail.method}</span>
      {cs.map((c) => (
        <div key={c.feature}>
          <div className="flex justify-between gap-3">
            <span>
              {FEATURE_LABEL[c.feature] ?? c.feature} <span className="meta">{c.feature}</span>
            </span>
            <span className="meta">+{c.value.toFixed(2)}</span>
          </div>
          <div className="mt-1.5 h-1 bg-line" aria-hidden="true">
            <span className="block h-1 bg-sage" style={{ width: `${Math.round((c.value / max) * 100)}%` }} />
          </div>
        </div>
      ))}
      <span className="text-xs text-muted">점수를 높인 요인만 표시합니다. 막대는 이 상품 안에서의 상대 크기입니다.</span>
    </div>
  );
}

export function DetailDrawer({ target, products, compare, hits, issues, onClose }: Props) {
  const panel = useRef<HTMLDivElement>(null);
  const closeBtn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!target) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    closeBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
      if (e.key === 'Tab' && panel.current) {
        // keep focus inside the dialog
        const f = panel.current.querySelectorAll<HTMLElement>('button, [href], [tabindex]:not([tabindex="-1"])');
        const first = f[0];
        const last = f[f.length - 1];
        if (!first || !last) return;
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener('keydown', onKey);
    const back = target.returnFocus;
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = prevOverflow;
      back?.focus({ preventScroll: true });
    };
  }, [target, onClose]);

  const item = target?.item;
  const product = item ? products.get(item.product_id) : undefined;
  return (
    <AnimatePresence>
      {target && item && product && (
        <>
          <m.div
            key="scrim"
            className="fixed inset-0 z-40 bg-[rgba(31,30,28,0.28)]"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={SCRIM_TRANSITION}
            onClick={onClose}
          />
          <m.div
            key="panel"
            ref={panel}
            role="dialog"
            aria-modal="true"
            aria-labelledby="detail-title"
            className="fixed inset-x-0 bottom-0 z-[41] flex max-h-[88vh] flex-col gap-4 overflow-auto border-t border-ink bg-raised px-5 pb-12 pt-5 md:inset-y-0 md:left-auto md:right-0 md:max-h-none md:w-[min(460px,100%)] md:border-l md:border-t-0 md:px-8"
            initial={{ opacity: 0.9, x: 0, y: 40 }}
            animate={{ opacity: 1, x: 0, y: 0 }}
            exit={{ opacity: 0, y: 24 }}
            transition={PANEL_TRANSITION}
          >
            <button
              ref={closeBtn}
              type="button"
              onClick={onClose}
              aria-label="닫기"
              className="size-11 self-end border border-line bg-transparent text-lg transition-colors hover:border-ink"
            >
              ×
            </button>
            <div className={`relative aspect-[4/3] shrink-0 ${target.model === 'M2_cosine' ? 'bg-tile-sage' : 'bg-tile'}`}>
              <PackageGraphic product={product} className="absolute left-[22%] top-[6%] h-[94%] w-[56%]" />
            </div>
            <div>
              <p className="meta m-0 mb-1.5">
                {MODEL_INFO[target.model].name} · {item.rank}위
              </p>
              <h2 id="detail-title" className="m-0 font-display text-panel">
                {product.name}
              </h2>
              <p className="m-0 mt-1 text-small text-muted">
                {product.department} · {product.aisle}
              </p>
            </div>
            {compare && (
              <p className={`m-0 text-small ${hits.has(product.product_id) ? 'text-sage-ink' : 'text-muted'}`}>
                {hits.has(product.product_id) ? '✓ 실제 다음 장바구니에 있었어요 (합성 정답)' : '실제 다음 장바구니에는 없었어요 (합성 정답)'}
              </p>
            )}
            {issues?.length ? (
              <p className="m-0 border-l-2 border-line bg-paper px-4 py-3 text-sm leading-prose text-ink-2" role="note" data-testid="detail-reason-hidden">
                추천 이유가 계산 결과와 일치하는지 확인하지 못해 이유와 근거 값을 표시하지 않습니다. 추천 순위는 그대로입니다.
              </p>
            ) : (
              <>
                <div>
                  <p className="meta m-0 mb-2">추천 이유 (원문)</p>
                  <p className="m-0 border-l-2 border-sage bg-paper px-4 py-3 text-sm leading-prose" data-testid="detail-reason">
                    {item.reason}
                  </p>
                </div>
                <DetailRows item={item} model={target.model} products={products} />
                <Contributions item={item} />
              </>
            )}
            <hr className="my-1 border-0 border-t border-line" />
            <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-detail">
              <dt className="text-muted">추천 점수</dt>
              <dd className="m-0">
                {item.score.toFixed(2)} <span className="text-muted">(구매 확률 아님)</span>
              </dd>
              <dd className="col-span-2 m-0 text-xs text-muted" data-testid="score-note">
                추천 점수는 이 방식 안에서 순서를 정하기 위한 값입니다. 방식마다 척도가 달라 서로 비교할 수 없고, 이 상품을 살 확률을 뜻하지 않습니다.
              </dd>
              <dt className="text-muted">출처</dt>
              <dd className="m-0">
                {PROVENANCE_TEXT[item.provenance]} <span className="meta">({item.provenance})</span>
              </dd>
              <dt className="text-muted">모델 버전</dt>
              <dd className="meta m-0 text-ink" data-testid="detail-version">
                {item.model_version} ✓
              </dd>
            </dl>
          </m.div>
        </>
      )}
    </AnimatePresence>
  );
}
