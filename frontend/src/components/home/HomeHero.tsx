import type { MouseEvent } from 'react';
import type { Product } from '../../data/types';
import { scrollToSection } from '../../lib/scroll';
import { PackageGraphic } from '../PackageGraphic';
import { buttonClass, ButtonLink } from '../ui/Button';

/** Static service intro. The still life shows example products from the catalog (the most bought ones), not a customer's list. */
export function HomeHero({ products }: { products: Product[] }) {
  const go = (e: MouseEvent) => {
    e.preventDefault();
    scrollToSection('pick');
  };
  return (
    <section className="grid-12 items-end gap-y-8 pb-12 pt-12 md:pt-16" aria-labelledby="hero-title">
      <div className="col-span-12 flex flex-col gap-6 md:col-span-6">
        <p className="m-0 font-mono text-xs uppercase tracking-[0.14em] text-muted">Personalized grocery discovery</p>
        <h1 id="hero-title" className="m-0 text-balance font-display text-display">
          다음 장바구니에 담길 상품을 찾아보세요.
        </h1>
        <p className="m-0 max-w-[44ch] text-base leading-[1.75] text-ink-2">
          고객을 고르면, 그 고객의 지난 장보기로 다시 살 상품과 새로 발견할 상품을 추천해요. 모든 추천에는 고른 이유가 함께 나옵니다.
        </p>
        <div className="mt-2 flex flex-wrap gap-3">
          <a href="#pick" className={buttonClass('solid')} onClick={go}>
            추천 체험하기 <span aria-hidden="true">↓</span>
          </a>
          <ButtonLink to="/compare" variant="outline">
            어떻게 추천하나요
          </ButtonLink>
        </div>
      </div>
      <div className="col-span-12 md:col-span-6" aria-hidden="true">
        <div className="relative aspect-[5/4] overflow-hidden bg-tile">
          {products[1] && <PackageGraphic product={products[1]} className="absolute bottom-[11%] left-[6%] z-[2] w-[30%]" />}
          {products[0] && <PackageGraphic product={products[0]} className="absolute bottom-[9%] left-[31%] z-[3] w-[38%]" />}
          {products[2] && <PackageGraphic product={products[2]} className="absolute bottom-[11%] right-[6%] z-[2] w-[30%]" />}
        </div>
      </div>
    </section>
  );
}
