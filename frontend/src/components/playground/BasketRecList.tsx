import { ProvenanceNote } from '../ProvenanceNote';
import type { AppData } from '../../data/types';
import { contributionsFor, type BasketRec } from '../../lib/basketRecs';
import { withParticle } from '../../lib/korean';
import { PackageGraphic } from '../PackageGraphic';

interface Props {
  data: AppData;
  basket: number[];
  recs: BasketRec[];
  onAdd: (id: number) => void;
  full: boolean;
}

export const FALLBACK_REASON = '연관 상품이 부족해 많이 구매된 상품으로 채움';

/** Reason sentence built only from the computed values (contributor = largest similarity). */
export function basketReason(r: BasketRec, name: (id: number) => string): string {
  if (r.source !== 'item_cf' || r.because_of === null) return FALLBACK_REASON;
  const x = name(r.because_of);
  return `‘${x}’${withParticle(x)} 함께 구매되는 경향이 가장 큼`;
}

/** Ranked list with reason, per-basket-item contribution bars and an add button. */
export function BasketRecList({ data, basket, recs, onAdd, full }: Props) {
  const name = (id: number) => data.products.get(id)!.name;
  const related = recs.filter((r) => r.source === 'item_cf').length;
  const top = recs.find((r) => r.source === 'item_cf')?.score ?? 0;
  return (
    <section aria-labelledby="pg-recs" className="min-w-0">
      <h2 id="pg-recs" className="mb-1 m-0 flex items-baseline gap-2.5 font-display text-subsection">
        <span className="font-latin text-sage" aria-hidden="true">3</span>
        함께 담으면 좋은 상품
      </h2>
      <ProvenanceNote provenance="BROWSER" version={data.manifest.models.M2_cosine?.model_version} testId="pg-provenance" className="mb-4" />
      <p className="sr-only" aria-live="polite" data-testid="pg-summary">
        {basket.length ? `장바구니 ${basket.length}개 기준 추천 ${recs.length}개, 연관 ${related}개, 보충 ${recs.length - related}개` : '장바구니가 비어 있음'}
      </p>

      {basket.length === 0 ? (
        <p className="m-0 border-t border-line pt-3 text-sm leading-prose text-muted" data-testid="recs-empty">
          장바구니에 상품을 담으면 함께 담으면 좋은 상품이 여기에 나타납니다.
        </p>
      ) : (
        <>
          {related === 0 && (
            <p className="m-0 mb-3 border-l-2 border-line pl-3 text-small leading-prose text-ink-2" role="note" data-testid="recs-no-related">
              담은 상품과 함께 구매된 상품을 찾지 못해, 많이 팔린 상품으로 채웠습니다.
            </p>
          )}
          <ol className="m-0 list-none border-t border-ink p-0" aria-label="함께 담으면 좋은 상품">
            {recs.map((r) => {
              const p = data.products.get(r.product_id)!;
              const parts = r.source === 'item_cf' ? contributionsFor(r.product_id, basket, data.neighbors) : [];
              return (
                <li key={r.product_id} className="flex flex-col gap-2 border-b border-line py-3" data-testid="pg-rec">
                  <div className="grid grid-cols-[28px_48px_minmax(0,1fr)_auto] items-center gap-x-3">
                    <span className="font-latin text-2xl leading-none" aria-hidden="true">
                      {r.rank}
                    </span>
                    <span className="relative block size-12 bg-tile-sage">
                      <PackageGraphic product={p} className="absolute inset-1 size-10" />
                    </span>
                    <span className="min-w-0">
                      <span className="block text-body font-medium">
                        <span className="sr-only">{r.rank}위 </span>
                        {p.name}
                      </span>
                      <span className={`block text-small ${r.source === 'item_cf' ? 'text-sage-ink' : 'text-muted'}`} data-testid="pg-reason">
                        {basketReason(r, name)}
                      </span>
                    </span>
                    <button
                      type="button"
                      disabled={full}
                      onClick={() => onAdd(r.product_id)}
                      aria-label={`${p.name} 장바구니에 담기`}
                      className="min-h-11 border-0 border-b border-sage bg-transparent px-1 text-small text-sage-ink disabled:border-line disabled:text-muted"
                    >
                      + 담기
                    </button>
                  </div>
                  {parts.length > 0 && (
                    <div className="flex flex-col gap-1 pl-[100px]" data-testid="pg-contrib">
                      {parts.map((c) => (
                        <div key={c.from} className="grid grid-cols-[minmax(0,110px)_minmax(0,1fr)_44px] items-center gap-x-2.5 text-caption text-ink-2">
                          <span className="truncate">{name(c.from)}</span>
                          <span className="h-1 bg-line" aria-hidden="true">
                            <span className="block h-1 bg-sage" style={{ width: `${Math.round((c.sim / top) * 100)}%` }} />
                          </span>
                          <span className="text-right font-mono text-tag text-muted">{c.sim.toFixed(3)}</span>
                        </div>
                      ))}
                      <span className="text-caption text-muted">유사도 합계 {r.score.toFixed(3)}</span>
                    </div>
                  )}
                </li>
              );
            })}
          </ol>
          <p className="m-0 mt-3 text-caption text-muted">
            막대는 담은 상품과의 코사인 유사도이며, 합계가 순위를 정합니다(구매 확률 아님). 연관 상품이 10개보다 적으면 많이 팔린 상품으로 채웁니다.
          </p>
        </>
      )}
    </section>
  );
}
