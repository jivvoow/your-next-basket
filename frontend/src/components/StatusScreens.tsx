import { Button } from './ui/Button';

// Three distinct states (D-024 ②): loading, verification failed (blocking), load error (retry).
// None of them renders any recommendation.

export function LoadingScreen() {
  return (
    <div className="wrap py-16" role="status" aria-live="polite">
      <p className="meta mb-6">데이터를 불러오고 무결성을 확인하는 중입니다…</p>
      <div className="grid grid-cols-2 gap-6 md:grid-cols-5" aria-hidden="true">
        {Array.from({ length: 5 }, (_, i) => (
          <div key={i} className="flex flex-col gap-3">
            <div className="aspect-[4/5] bg-tile" />
            <div className="h-3 w-3/4 bg-line" />
            <div className="h-3 w-1/2 bg-line" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function VerificationFailedScreen({ message }: { message: string }) {
  return (
    <div className="wrap py-20" role="alert">
      <div className="max-w-[680px] border-t border-ink pt-8">
        <p className="meta mb-3">데이터 검증 실패 · 표시 중단</p>
        <h1 className="font-display text-status">
          추천 데이터를 확인할 수 없어 화면을 표시하지 않습니다.
        </h1>
        <p className="mt-5 text-body leading-prose text-ink-2">
          받은 데이터가 미리 기록해 둔 내용과 일치하지 않습니다. 검증되지 않은 추천은 하나도 보여주지 않습니다.
          새로고침으로 해결되지 않는다면 배포된 데이터 파일이 바뀌었거나 손상된 것입니다.
        </p>
        {/* technical detail stays out of the visible text (owner, 2026-11-19); kept for debugging */}
        <span hidden data-testid="status-detail" data-detail={message} />
      </div>
    </div>
  );
}

export function LoadErrorScreen({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="wrap py-20" role="alert">
      <div className="max-w-[680px] border-t border-ink pt-8">
        <p className="meta mb-3">불러오기 오류</p>
        <h1 className="font-display text-status">
          데이터를 불러오지 못했습니다.
        </h1>
        <p className="mt-5 text-body leading-prose text-ink-2">네트워크 상태를 확인한 뒤 다시 시도해 주세요.</p>
        <span hidden data-testid="status-detail" data-detail={message} />
        <Button onClick={onRetry} className="mt-8">
          다시 시도
        </Button>
      </div>
    </div>
  );
}
