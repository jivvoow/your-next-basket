import { SectionIndex } from '../ui/SectionHeader';
import { TextLink } from '../ui/TextLink';

/** 03 — pointer to the comparison page. */
export function ExploreMore() {
  return (
    <section className="grid-12 items-baseline gap-y-3 border-t border-ink py-8" aria-label="더 알아보기">
      <SectionIndex number="03" label="더 알아보기" className="col-span-12 md:col-span-2" tight />
      <p className="col-span-12 m-0 text-sm text-ink-2 md:col-span-7">
        추천 방식별 정확도와 다양성, 그리고 장바구니에 직접 담아 보는 놀이터는 다음 화면에서 볼 수 있습니다. 첫 화면에는 결과와 이유만 둡니다.
      </p>
      <TextLink to="/compare" className="col-span-12 justify-self-start text-sm md:col-span-3 md:justify-self-end">
        추천 방식 비교 →
      </TextLink>
    </section>
  );
}
