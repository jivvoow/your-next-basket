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
        <h1 className="font-display text-[clamp(28px,3.4vw,40px)] font-medium leading-tight tracking-[-0.02em]">
          추천 데이터를 확인할 수 없어 화면을 표시하지 않습니다.
        </h1>
        <p className="mt-5 text-[15px] leading-[1.75] text-ink-2">
          받은 데이터가 빌드 때 기록된 manifest와 일치하지 않습니다. 검증되지 않은 추천은 하나도 보여주지 않습니다.
          새로고침으로 해결되지 않는다면 배포된 데이터 파일이 바뀌었거나 손상된 것입니다.
        </p>
        <p className="meta mt-6 border-l-2 border-line pl-3 text-ink-2">{message}</p>
      </div>
    </div>
  );
}

export function LoadErrorScreen({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="wrap py-20" role="alert">
      <div className="max-w-[680px] border-t border-ink pt-8">
        <p className="meta mb-3">불러오기 오류</p>
        <h1 className="font-display text-[clamp(28px,3.4vw,40px)] font-medium leading-tight tracking-[-0.02em]">
          데이터를 불러오지 못했습니다.
        </h1>
        <p className="mt-5 text-[15px] leading-[1.75] text-ink-2">네트워크 상태를 확인한 뒤 다시 시도해 주세요.</p>
        <p className="meta mt-4">{message}</p>
        <button
          type="button"
          onClick={onRetry}
          className="mt-8 inline-flex min-h-[46px] items-center border border-ink bg-ink px-5 text-sm text-paper transition-colors hover:bg-ink-2"
        >
          다시 시도
        </button>
      </div>
    </div>
  );
}
