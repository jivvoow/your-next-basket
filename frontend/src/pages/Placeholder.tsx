import { TextLink } from '../components/ui/TextLink';

/** Route skeleton for pages implemented in later phases (4-6 ~ 4-8). Shows no data. */
export function Placeholder({ index, title, phase, children }: { index: string; title: string; phase?: string; children: React.ReactNode }) {
  return (
    <div className="wrap">
      <section className="grid-12 border-b border-line pb-16 pt-12 md:pt-16" aria-labelledby="page-title">
        <p className="meta col-span-12 m-0 mb-3 leading-[1.7] md:col-span-2">{index}</p>
        <div className="col-span-12 md:col-span-10">
          <h1 id="page-title" className="m-0 font-display text-page">
            {title}
          </h1>
          <div className="mt-6 max-w-[64ch] text-body leading-[1.75] text-ink-2">{children}</div>
          {phase && <p className="meta mt-10 border-t border-line pt-4">준비 중 · {phase}에서 구현 예정</p>}
          <TextLink to="/" className="mt-6 inline-block text-sm">
            ← 추천 체험으로 돌아가기
          </TextLink>
        </div>
      </section>
    </div>
  );
}
