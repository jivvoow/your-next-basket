import { Link } from 'react-router';

/** Route skeleton for pages implemented in later phases (4-6 ~ 4-8). Shows no data. */
export function Placeholder({ index, title, phase, children }: { index: string; title: string; phase: string; children: React.ReactNode }) {
  return (
    <div className="wrap">
      <section className="grid-12 border-b border-line pb-16 pt-12 md:pt-16" aria-labelledby="page-title">
        <p className="meta col-span-12 m-0 mb-3 leading-[1.7] md:col-span-2">{index}</p>
        <div className="col-span-12 md:col-span-10">
          <h1 id="page-title" className="m-0 font-display text-[clamp(32px,3.8vw,52px)] font-medium leading-[1.15] tracking-[-0.03em]">
            {title}
          </h1>
          <div className="mt-6 max-w-[64ch] text-[15px] leading-[1.75] text-ink-2">{children}</div>
          <p className="meta mt-10 border-t border-line pt-4">준비 중 · {phase}에서 구현 예정</p>
          <Link to="/" className="mt-6 inline-block border-b border-sage text-sm text-sage-ink no-underline">
            ← 추천 체험으로 돌아가기
          </Link>
        </div>
      </section>
    </div>
  );
}
