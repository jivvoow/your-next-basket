import { AnimatePresence, motion } from 'motion/react';
import type { Product, RepeatModel } from '../../data/types';
import { MOTION } from '../../design/motion';
import { MODEL_INFO } from '../../lib/models';
import { scrollToSection } from '../../lib/scroll';
import { PackageGraphic } from '../PackageGraphic';
import { buttonClass, ButtonLink } from '../ui/Button';
import { CustomerStepper } from './CustomerStepper';

interface Props {
  demoId: string;
  segmentLabel: string;
  model: RepeatModel;
  top3: Product[];
  index: number;
  count: number;
  onPrev: () => void;
  onNext: () => void;
}

const STEPS = ['고객 고르기', '구매 성향 보기', '맞춤 추천 확인'];

/** Intro + a customer card: who we are looking at, their top-3 next-basket candidates, and arrows to switch customer. */
export function HomeHero({ demoId, segmentLabel, model, top3, index, count, onPrev, onNext }: Props) {
  return (
    <section className="grid-12 items-end gap-y-8 pb-12 pt-12 md:pt-16" aria-labelledby="hero-title">
      <div className="col-span-12 flex flex-col gap-6 md:col-span-6">
        <p className="m-0 font-mono text-xs uppercase tracking-[0.14em] text-muted">Personalized grocery discovery</p>
        <h1 id="hero-title" className="m-0 text-balance font-display text-display">
          다음 장바구니에 담길 상품을, 지난 장보기에서 찾습니다.
        </h1>
        <p className="m-0 max-w-[44ch] text-base leading-[1.75] text-ink-2">
          고객을 고르면, 그 고객의 지난 장보기로 <b className="font-medium text-ink">다시 살 상품</b>과 <b className="font-medium text-ink">새로 발견할 상품</b>을 추천합니다. 모든 추천에는 고른 이유가 함께 나옵니다.
        </p>
        <ol className="m-0 flex list-none flex-wrap gap-x-5 gap-y-1 p-0 text-small text-ink-2" aria-label="이용 순서">
          {STEPS.map((s, i) => (
            <li key={s}>
              <span className="mr-1.5 font-mono text-tag text-sage-ink">{i + 1}</span>
              {s}
            </li>
          ))}
        </ol>
        <div className="mt-1 flex flex-wrap gap-3">
          <a
            href="#pick"
            className={buttonClass('solid')}
            onClick={(e) => {
              e.preventDefault();
              scrollToSection('pick');
            }}
          >
            추천 체험하기 <span aria-hidden="true">↓</span>
          </a>
          <ButtonLink to="/compare" variant="outline">
            어떻게 추천하나요
          </ButtonLink>
        </div>
      </div>
      <div className="col-span-12 md:col-span-6">
        <div className="relative aspect-[5/4] overflow-hidden bg-tile" data-testid="hero-customer">
          <div className="absolute inset-x-4 top-4 z-10 flex items-start justify-between gap-3">
            <span className="flex flex-col gap-0.5">
              <span className="meta">현재 보고 있는 고객</span>
              <span className="text-body font-medium text-ink">
                고객 {demoId} <span className="text-small font-normal text-ink-2">· {segmentLabel}</span>
              </span>
            </span>
            <CustomerStepper index={index} count={count} segmentLabel={segmentLabel} demoId={demoId} onPrev={onPrev} onNext={onNext} compact />
          </div>
          <AnimatePresence initial={false} mode="wait">
            <motion.div
              key={`${demoId}-${model}`}
              className="absolute inset-0"
              role="img"
              aria-label={`고객 ${demoId}의 다음 장바구니 후보 1–3위: ${top3.map((p) => p.name).join(', ')}`}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: MOTION.fade / 1000 / 1.5 }}
            >
              {top3[1] && <PackageGraphic product={top3[1]} className="absolute bottom-[11%] left-[6%] z-[2] w-[30%]" />}
              {top3[0] && <PackageGraphic product={top3[0]} className="absolute bottom-[9%] left-[31%] z-[3] w-[38%]" />}
              {top3[2] && <PackageGraphic product={top3[2]} className="absolute bottom-[11%] right-[6%] z-[2] w-[30%]" />}
            </motion.div>
          </AnimatePresence>
          <div className="absolute inset-x-4 bottom-3 z-10 flex justify-between gap-3">
            <span className="meta">
              이 고객의 다음 장바구니 후보 1–3위<span className="hidden sm:inline"> · {MODEL_INFO[model].name}</span>
            </span>
            <span className="meta hidden sm:inline">{top3.map((p) => p.name).join(' / ')}</span>
          </div>
        </div>
      </div>
    </section>
  );
}
