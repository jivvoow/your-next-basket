import { AnimatePresence, m } from 'motion/react';
import type { MouseEvent } from 'react';
import type { Product } from '../../data/types';
import { MOTION } from '../../design/motion';
import { scrollToSection } from '../../lib/scroll';
import { PackageGraphic } from '../PackageGraphic';
import { buttonClass, ButtonLink } from '../ui/Button';

interface Props {
  customerName: string; // "고객 1"
  segmentLabel: string;
  modelName: string;
  personalized: boolean; // false for the popularity baseline
  nOrders: number;
  top3: Product[]; // the live Top 3 of the list shown below (same records)
}

/**
 * Service intro + a live preview of the selected customer's Top 3.
 * Display only: the customer and model are chosen further down; this panel follows them.
 */
export function HomeHero({ customerName, segmentLabel, modelName, personalized, nOrders, top3 }: Props) {
  const go = (e: MouseEvent) => {
    e.preventDefault();
    scrollToSection('pick');
  };
  const key = `${customerName}-${modelName}`;
  const s = MOTION.enter / 1000;
  return (
    <section className="grid-12 items-end gap-y-8 pb-12 pt-12 md:pt-16" aria-labelledby="hero-title">
      <div className="col-span-12 flex flex-col gap-6 md:col-span-6">
        <p className="m-0 font-mono text-xs uppercase tracking-[0.14em] text-muted">Personalized grocery discovery</p>
        <h1 id="hero-title" className="m-0 text-balance font-display text-display">
          다음 장바구니에 담길 상품을 찾아보세요.
        </h1>
        <p className="m-0 text-base leading-prose text-ink-2">
          고객을 고르면, 그 고객의 지난 장보기로 다시 살 상품과 새로 발견할 상품을 추천해요.{' '}
          {/* desktop: sentence break so the second sentence starts the second line (owner request) */}
          <br className="hidden md:inline" />
          모든 추천에는 고른 이유가 함께 나옵니다.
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

      <figure className="col-span-12 m-0 md:col-span-6" data-testid="hero-preview" aria-live="polite">
        <div className="flex flex-col bg-tile sm:aspect-[5/4] px-5 py-5 sm:px-7 sm:py-6">
          <p className="m-0 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-small">
            <span>
              <b className="font-medium text-sage-ink">{customerName}</b> <span className="text-ink-2">· {segmentLabel}</span>
            </span>
            <span className="text-muted">{modelName}</span>
          </p>

          <div className="relative mt-4 min-h-[200px] flex-1 sm:mt-0 sm:min-h-0">
            <AnimatePresence initial={false} mode="wait">
              <m.ol key={key} className="absolute inset-0 m-0 grid list-none grid-cols-3 items-end gap-2 p-0 pb-1" aria-label={`${customerName}의 다음 장바구니 추천 1–3위`}>
                {top3.map((p, i) => (
                  <m.li
                    key={p.product_id}
                    className="flex min-w-0 flex-col items-center gap-1"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0, transition: { duration: s, delay: i * 0.07, ease: MOTION.ease } }}
                    exit={{ opacity: 0, y: -6, transition: { duration: s * 0.6 } }}
                  >
                    <PackageGraphic product={p} className={`max-w-none ${i === 0 ? 'w-[128%]' : 'w-[112%]'}`} />
                    <span className="font-mono text-small text-ink">{i + 1}위</span>
                  </m.li>
                ))}
              </m.ol>
            </AnimatePresence>
          </div>

          <figcaption className="mt-3 border-t border-line pt-3 text-small text-ink-2">
            {personalized ? `${customerName}의 지난 주문 ${nOrders}회 구매 이력으로 고른 다음 장바구니 Top 3` : '개인화 없이 모두에게 같은 인기 상품 Top 3 (기준선)'}
          </figcaption>
        </div>
      </figure>
    </section>
  );
}
