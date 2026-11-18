import type { Product, RepeatModel } from '../../data/types';
import { MODEL_INFO } from '../../lib/models';
import { PackageGraphic } from '../PackageGraphic';
import { ButtonAnchor, ButtonLink } from '../ui/Button';

/** Intro copy + still life of the current customer's top 3 for the selected model. */
export function HomeHero({ demoId, model, top3 }: { demoId: string; model: RepeatModel; top3: Product[] }) {
  return (
    <section className="grid-12 items-end gap-y-8 pb-12 pt-12 md:pt-16" aria-labelledby="hero-title">
      <div className="col-span-12 flex flex-col gap-6 md:col-span-6">
        <p className="m-0 font-mono text-xs uppercase tracking-[0.14em] text-muted">Personalized grocery discovery</p>
        <h1 id="hero-title" className="m-0 text-balance font-display text-display">
          다음 장바구니에 담길 상품을, 지난 장보기에서 찾습니다.
        </h1>
        <p className="m-0 max-w-[44ch] text-base leading-[1.75] text-ink-2">
          자주 사는 상품은 다시 담기 좋은 순서로, 아직 사 보지 않은 상품은 함께 구매하는 패턴으로 제안합니다. 모든 추천에는 고른 이유가 함께 표시됩니다.
        </p>
        <div className="mt-2 flex flex-wrap gap-3">
          <ButtonAnchor href="#repeat">
            추천 체험하기 <span aria-hidden="true">↓</span>
          </ButtonAnchor>
          <ButtonLink to="/compare" variant="outline">
            어떻게 추천하나요
          </ButtonLink>
        </div>
      </div>
      <div className="col-span-12 md:col-span-6" role="img" aria-label={`가상 고객 ${demoId}의 다음 장바구니 후보 1–3위: ${top3.map((p) => p.name).join(', ')}`}>
        <div className="relative aspect-[5/4] overflow-hidden bg-tile">
          <span className="absolute left-4 top-4 flex flex-col gap-0.5">
            <span className="meta">현재 보고 있는 고객</span>
            <span className="text-body font-medium text-ink">가상 고객 {demoId}</span>
          </span>
          {top3[1] && <PackageGraphic product={top3[1]} className="absolute bottom-[11%] left-[6%] z-[2] w-[30%]" />}
          {top3[0] && <PackageGraphic product={top3[0]} className="absolute bottom-[9%] left-[31%] z-[3] w-[38%]" />}
          {top3[2] && <PackageGraphic product={top3[2]} className="absolute bottom-[11%] right-[6%] z-[2] w-[30%]" />}
          <div className="absolute inset-x-4 bottom-3 flex justify-between gap-3">
            <span className="meta">
              다음 장바구니 후보 1–3위<span className="hidden sm:inline"> · {MODEL_INFO[model].name}</span>
            </span>
            <span className="meta hidden sm:inline">{top3.map((p) => p.name).join(' / ')}</span>
          </div>
        </div>
      </div>
    </section>
  );
}
