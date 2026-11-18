import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router';
import { BasketPanel } from '../components/playground/BasketPanel';
import { BasketRecList } from '../components/playground/BasketRecList';
import { ProductSearch } from '../components/playground/ProductSearch';
import { VerifiedGate } from '../components/VerifiedGate';
import type { AppData } from '../data/types';
import { basketItemInfluence, recommendForBasket } from '../lib/basketRecs';
import { PAGE_NAMES } from '../lib/models';
import { MAX_BASKET, parseBasketParam } from '../lib/playground';

export default function Playground() {
  return <VerifiedGate>{(data) => <PlaygroundView data={data} />}</VerifiedGate>;
}

const PAGE = 10;

/** Basket lives in the URL (?b=238,261) so a basket can be shared or reloaded. */
export function PlaygroundView({ data }: { data: AppData }) {
  const [params, setParams] = useSearchParams();
  const basket = parseBasketParam(params.get('b'), data.products);
  const key = basket.join(',');
  const [query, setQuery] = useState('');
  const [department, setDepartment] = useState<number | null>(null);
  const [limit, setLimit] = useState(PAGE);

  const setBasket = (ids: number[]) => setParams(ids.length ? { b: ids.join(',') } : {}, { replace: true, preventScrollReset: true });
  const full = basket.length >= MAX_BASKET;
  const add = (id: number) => !full && !basket.includes(id) && setBasket([...basket, id]);

  // `key` (the basket as a string) is the dependency: `basket` is a new array on every render
  const recs = useMemo(() => (basket.length ? recommendForBasket(basket, data.neighbors, data.popularity, 10) : []), [key, data]);
  const influence = useMemo(() => basketItemInfluence(basket, recs, data.neighbors), [recs]);

  return (
    <div className="wrap pb-16">
      <header className="border-b border-line pb-8 pt-12 md:pt-16">
        <p className="meta m-0 mb-3">{PAGE_NAMES.playground}</p>
        <h1 className="m-0 font-display text-page">{PAGE_NAMES.playground}</h1>
        <p className="m-0 mt-4 max-w-[68ch] text-body leading-[1.75] text-ink-2">
          상품을 장바구니에 담으면, 함께 살 만한 상품을 바로 추천해 드려요. 담은 상품들과 함께 구매되는 경향이 큰 상품을 브라우저에서 계산합니다.
        </p>
        <p className="m-0 mt-3 max-w-[68ch] border-l-2 border-sage pl-3 text-small text-ink-2" role="note">
          브라우저에서 바로 계산하기 위해, 합성 데이터로 학습한 코사인 유사도 표에서 상품마다 가까운 상품 20개만 사용합니다. 추천 체험의 ‘함께 구매하는 상품’은 미리 계산한 결과로 더 넓은 후보(100개)와 고객의 구매 이력을 함께 쓰므로 결과가 다를 수 있습니다.
        </p>
      </header>

      <div className="grid grid-cols-1 gap-y-12 pt-10 lg:grid-cols-12 lg:gap-x-6">
        <div className="lg:col-span-4">
          <ProductSearch
            data={data}
            query={query}
            onQuery={(q) => {
              setQuery(q);
              setLimit(PAGE);
            }}
            department={department}
            onDepartment={(d) => {
              setDepartment(d);
              setLimit(PAGE);
            }}
            limit={limit}
            step={PAGE}
            onMore={() => setLimit((n) => n + PAGE)}
            inBasket={new Set(basket)}
            full={full}
            onAdd={add}
          />
        </div>
        <div className="lg:col-span-3 lg:border-l lg:border-line lg:pl-6">
          <BasketPanel
            data={data}
            basket={basket}
            influence={influence}
            hasRecs={recs.length > 0}
            full={full}
            onRemove={(id) => setBasket(basket.filter((x) => x !== id))}
            onClear={() => setBasket([])}
            onPreset={setBasket}
          />
        </div>
        <div className="lg:col-span-5 lg:border-l lg:border-ink lg:pl-6">
          <BasketRecList data={data} basket={basket} recs={recs} onAdd={add} full={full} />
        </div>
      </div>
    </div>
  );
}
