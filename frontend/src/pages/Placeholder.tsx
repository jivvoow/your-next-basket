import { PageHeader } from '../components/ui/Page';
import { TextLink } from '../components/ui/TextLink';

/** Simple message page (404). Shows no data. */
export function Placeholder({ index, title, phase, children }: { index: string; title: string; phase?: string; children: React.ReactNode }) {
  return (
    <div className="wrap">
      <div className="pb-16">
        <PageHeader index={index} title={title}>
          <div className="mt-6 max-w-text text-body leading-prose text-ink-2">{children}</div>
          {phase && <p className="meta mt-10 border-t border-line pt-4">준비 중 · {phase}에서 구현 예정</p>}
          <TextLink to="/" className="mt-6 inline-block text-sm">
            ← 추천 체험으로 돌아가기
          </TextLink>
        </PageHeader>
      </div>
    </div>
  );
}
