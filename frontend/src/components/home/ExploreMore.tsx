import { SectionIndex } from '../ui/SectionHeader';
import { PAGE_NAMES } from '../../lib/models';
import { TextLink } from '../ui/TextLink';

/** 04 — pointer to the comparison page. */
export function ExploreMore() {
  return (
    <section className="grid-12 items-start gap-y-3 border-t border-ink py-8" aria-label="더 알아보기">
      <SectionIndex number="04" label="더 알아보기" className="col-span-12 md:col-span-2" />
      <p className="col-span-12 m-0 text-sm leading-prose text-ink-2 md:col-span-7">
        상품을 직접 담으면 함께 살 만한 상품을 추천받는 ‘{PAGE_NAMES.playground}’와, 추천 방식별 정확도·다양성 비교는 다음 화면에서 볼 수 있습니다.
      </p>
      <TextLink to="/compare" className="col-span-12 justify-self-start text-sm md:col-span-3 md:justify-self-end">
        추천 방식 비교 →
      </TextLink>
    </section>
  );
}
