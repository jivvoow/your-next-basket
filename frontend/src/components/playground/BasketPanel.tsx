import type { AppData } from '../../data/types';
import { PRESETS, resolvePreset } from '../../lib/playground';

interface Props {
  data: AppData;
  basket: number[];
  influence: Map<number, { contributes: number; leads: number; simSum: number }>;
  hasRecs: boolean;
  full: boolean;
  onRemove: (id: number) => void;
  onClear: () => void;
  onPreset: (ids: number[]) => void;
}

/** Current basket, per-item contribution to the list, example baskets. */
export function BasketPanel({ data, basket, influence, hasRecs, full, onRemove, onClear, onPreset }: Props) {
  return (
    <section aria-labelledby="pg-basket" className="min-w-0">
      <div className="mb-4 flex items-baseline justify-between gap-3">
        <h2 id="pg-basket" className="m-0 flex items-baseline gap-2.5 font-display text-column">
          <span className="font-latin text-sage" aria-hidden="true">2</span>
          <span>
            내 장바구니
            {basket.length > 0 && <span className="ml-2 font-sans text-small font-normal text-muted">{basket.length}개 담음</span>}
          </span>
        </h2>
        {basket.length > 0 && (
          <button type="button" onClick={onClear} className="min-h-8 border-0 border-b border-muted bg-transparent px-0 text-caption text-muted hover:border-ink hover:text-ink">
            비우기
          </button>
        )}
      </div>

      <div className="mb-5 flex flex-col gap-2">
        <span className="text-caption text-muted">예시 장바구니로 시작</span>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((p) => (
            <button
              key={p.key}
              type="button"
              onClick={() => onPreset(resolvePreset(p.names, data.products))}
              className="min-h-11 border border-ink bg-transparent px-3.5 text-small transition-colors hover:bg-ink hover:text-paper"
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {basket.length === 0 ? (
        <p className="m-0 border-t border-line pt-3 text-sm leading-prose text-ink-2" data-testid="basket-empty">
          비어 있어요. 상품을 찾아 담거나 예시 장바구니로 시작해 보세요.
        </p>
      ) : (
        <ul className="m-0 list-none border-t border-ink p-0" aria-label="장바구니 상품">
          {basket.map((id) => {
            const p = data.products.get(id)!;
            const inf = influence.get(id);
            return (
              <li key={id} className="flex items-center justify-between gap-3 border-b border-line py-2.5">
                <span className="min-w-0">
                  <span className="block text-body">{p.name}</span>
                  <span className="block text-caption text-muted" data-testid={`influence-${id}`}>
                    {hasRecs && inf && inf.contributes > 0
                      ? `추천 ${inf.contributes}개에 기여 · 가장 큰 근거 ${inf.leads}개`
                      : '이 상품과 함께 구매된 상품이 추천 목록에 없음'}
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => onRemove(id)}
                  aria-label={`${p.name} 빼기`}
                  className="size-11 shrink-0 border-0 bg-transparent text-lg text-muted hover:text-ink"
                >
                  ×
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {full && <p className="m-0 mt-3 text-caption text-muted">장바구니에는 최대 30개까지 담을 수 있어요.</p>}
    </section>
  );
}
