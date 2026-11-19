import { useId } from 'react';
import type { AppData } from '../../data/types';
import { searchProducts } from '../../lib/playground';

interface Props {
  data: AppData;
  query: string;
  onQuery: (q: string) => void;
  department: number | null;
  onDepartment: (d: number | null) => void;
  limit: number;
  /** how many more results “더 보기” reveals */
  step: number;
  onMore: () => void;
  inBasket: Set<number>;
  full: boolean;
  onAdd: (id: number) => void;
}

/** Search box + category filter + result list (most popular first). */
export function ProductSearch({ data, query, onQuery, department, onDepartment, limit, step, onMore, inBasket, full, onAdd }: Props) {
  const qid = useId();
  const did = useId();
  const results = searchProducts(data.products, query, department);
  const shown = results.slice(0, limit);
  return (
    <section aria-labelledby="pg-search" className="min-w-0">
      <h2 id="pg-search" className="mb-4 m-0 flex items-baseline gap-2.5 font-display text-subsection">
        <span className="font-latin text-sage" aria-hidden="true">1</span>
        상품 찾기
      </h2>
      <label htmlFor={qid} className="sr-only">
        상품 이름이나 카테고리로 찾기
      </label>
      <input
        id={qid}
        type="search"
        value={query}
        onChange={(e) => onQuery(e.target.value)}
        placeholder="예: 우유, 파스타, 과일"
        className="w-full border-0 border-b border-ink bg-transparent px-0 py-2.5 text-base text-ink"
      />
      <label htmlFor={did} className="mt-4 flex flex-col gap-1.5 text-small text-ink-2">
        카테고리
        <select
          id={did}
          value={department ?? ''}
          onChange={(e) => onDepartment(e.target.value ? Number(e.target.value) : null)}
          className="min-h-11 border border-ink bg-paper px-3 text-body text-ink"
        >
          <option value="">전체 카테고리</option>
          {[...data.categories.entries()].map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <p className="meta m-0 mb-1 mt-4" aria-live="polite" data-testid="search-count">
        {results.length ? `${results.length}개 중 ${shown.length}개 · 많이 팔린 순` : '검색 결과 없음'}
      </p>
      {results.length === 0 ? (
        <p className="m-0 border-t border-line pt-3 text-sm leading-prose text-ink-2" data-testid="search-empty">
          {query ? `‘${query}’에 맞는 상품이 없어요.` : '이 카테고리에 상품이 없어요.'} 다른 이름이나 카테고리로 찾아보세요.
        </p>
      ) : (
        <ul className="m-0 list-none border-t border-ink p-0" aria-label="검색 결과">
          {shown.map((p) => {
            const added = inBasket.has(p.product_id);
            return (
              <li key={p.product_id}>
                <button
                  type="button"
                  disabled={added || full}
                  onClick={() => onAdd(p.product_id)}
                  aria-label={added ? `${p.name} (담김)` : `${p.name} 담기`}
                  className="flex min-h-11 w-full items-center justify-between gap-3 border-0 border-b border-line bg-transparent px-1 py-2.5 text-left transition-colors hover:bg-tile disabled:cursor-default disabled:hover:bg-transparent"
                >
                  <span className="min-w-0">
                    <span className="block text-body">{p.name}</span>
                    <span className="block text-caption text-muted">
                      {p.department} · {p.aisle}
                    </span>
                  </span>
                  <span className={`shrink-0 text-small ${added ? 'text-muted' : 'text-sage-ink'}`} aria-hidden="true">
                    {added ? '담김' : '+ 담기'}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {results.length > shown.length && (
        <button type="button" onClick={onMore} className="mt-3 border-0 border-b border-muted bg-transparent px-0 py-1.5 text-small text-ink-2 hover:border-ink hover:text-ink">
          더 보기 ({Math.min(step, results.length - shown.length)}개)
        </button>
      )}
    </section>
  );
}
