import type { ReactNode } from 'react';
import { SectionHeader } from '../components/ui/SectionHeader';
import { TextLink } from '../components/ui/TextLink';
import { useDataState } from '../data/DataContext';
import { MODEL_INFO, PAGE_NAMES } from '../lib/models';

// /about — wireframe §6 (D-022). Explanatory page: static text + the verified manifest's versions when loaded.
// D-004: real-data results are described qualitatively only; numbers on this site come from synthetic data.

const RULES: [string, string, string][] = [
  ['상품 인기도 차이', '카테고리 안 순위에 Zipf 가중치', '인기 상품 기반 — 많이 팔리는 상품이 실제로 존재'],
  ['고객별 단골 상품', '선호 카테고리의 인기 상품 중 3 + 포아송(5)개', '구매 습관 기반 — 반복 구매 대상'],
  ['고객별 재구매 성향', '베타(4, 3)에서 고객마다 하나', '구매 습관 기반 · 구매 패턴 AI — 고객마다 다른 재구매 비중'],
  ['재구매 상품 선택', '과거 구매 수를 주문마다 0.85배 감쇠 + 단골 보너스', '구매 습관 기반 — 자주·최근에 산 상품일수록 다시 선택'],
  ['함께 사는 묶음', '사람이 정한 18개 묶음(예: 스파게티면·토마토 소스·파마산 치즈·마늘)', '함께 구매하는 상품 — 새 상품 발견'],
  ['주문 주기·요일·시간', '고객별 주기(5–30일) + 잡음, 선호 요일·시간대', '구매 패턴 AI의 맥락 신호'],
  ['장바구니 크기', '고객별 평균(중앙값 9, 2–35) + 잡음', '고객 유형 구분'],
];

const PROVENANCE: [string, string, string][] = [
  ['LIVE', '서버가 요청 시점에 실제 모델 코드로 계산', '구매 습관 기반 · 인기 상품 기반 · 함께 구매하는 상품 (서버 연결 시)'],
  ['PRECOMPUTED', '같은 모델로 미리 계산해 둔 결과 (버전 표시)', '구매 패턴 AI, 그리고 서버가 없거나 응답이 검증되지 않을 때의 모든 목록'],
  ['BROWSER', '브라우저에서 함께 구매 이웃 표로 계산', PAGE_NAMES.playground],
];

function Section({ index, title, id, intro, children }: { index: string; title: string; id: string; intro?: ReactNode; children?: ReactNode }) {
  return (
    <section aria-labelledby={id} className="border-b border-ink py-10">
      <SectionHeader index={index} title={title} id={id}>
        {intro}
      </SectionHeader>
      {children}
    </section>
  );
}

const ul = 'm-0 flex max-w-[72ch] list-none flex-col gap-2 p-0 text-sm leading-[1.7] text-ink-2';
const li = 'border-l-2 border-line pl-3';

function Table({ head, rows, min = 560 }: { head: string[]; rows: ReactNode[][]; min?: number }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-sm" style={{ minWidth: min }}>
        <thead>
          <tr className="border-b border-ink text-caption text-muted">
            {head.map((h) => (
              <th key={h} scope="col" className="py-2 pr-4 font-normal">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-line align-top">
              {r.map((c, j) =>
                j === 0 ? (
                  <th key={j} scope="row" className="py-3 pr-4 font-medium">
                    {c}
                  </th>
                ) : (
                  <td key={j} className="py-3 pr-4 text-ink-2">
                    {c}
                  </td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function About() {
  const { state } = useDataState();
  const d = state.status === 'ready' ? state.data : null;
  return (
    <div className="wrap pb-16">
      <header className="border-b border-line pb-8 pt-12 md:pt-16">
        <p className="meta m-0 mb-3">{PAGE_NAMES.about}</p>
        <h1 id="page-title" className="m-0 font-display text-page">
          {PAGE_NAMES.about}
        </h1>
        <p className="m-0 mt-4 max-w-[68ch] text-body leading-[1.75] text-ink-2">
          이 사이트의 데이터가 무엇인지, 추천을 어떻게 만들고 어떻게 평가했는지, 그리고 결과를 어디까지 믿을 수 있는지 설명합니다.
        </p>
        <p className="m-0 mt-3 max-w-[68ch] border-l-2 border-sage pl-3 text-small text-ink-2" role="note">
          화면의 고객·상품·주문과 수치는 모두 합성 데이터에서 나온 것이며, 실제 추천 성능이 아닙니다.
        </p>
      </header>

      <Section index="01" title="왜 합성 데이터인가" id="why">
        <ul className={ul}>
          <li className={li}>추천 방법은 공개된 장보기 주문 데이터(Instacart, Kaggle)로 실험했습니다. 다만 원본 데이터의 재배포·공개 범위를 확인하지 못해, 원본과 그로부터 계산한 통계·모델·성능 수치는 공개하지 않습니다.</li>
          <li className={li}>그래서 공개 화면은 사람이 정한 규칙과 고정된 시드로 만든 가상 데이터(synthetic-v1)만 씁니다. 실제 쇼핑 데이터나 그 분포를 쓰지 않았습니다.</li>
          <li className={li}>합성 데이터에도 실제 실험과 같은 분할·학습·평가 코드를 그대로 실행합니다. 같은 코드, 다른 데이터입니다.</li>
        </ul>
      </Section>

      <Section
        index="02"
        title="합성 데이터는 어떻게 만들었나"
        id="synthetic"
        intro="상품 400개(카테고리 14개), 가상 고객 2,000명, 고객당 주문 4–30회. 각 규칙은 특정 추천 방식이 잡아낼 신호를 의도적으로 넣은 것입니다."
      >
        <Table head={['규칙', '만드는 방법', '드러내려는 것']} rows={RULES.map((r) => [...r])} min={640} />
        <p className="m-0 mt-4 max-w-[72ch] text-small text-muted">상품명은 일반 명칭과 수식어(예: 유기농 우유, 대용량 그래놀라)이며 실제 브랜드는 없습니다. 상품 그림은 직접 그린 표현이며 실제 외형이 아닙니다.</p>
      </Section>

      <Section index="03" title="추천은 어떻게 만드나" id="structure" intro="다시 살 상품과 새로 발견할 상품은 서로 다른 문제라, 섹션과 방식을 나눴습니다.">
        <Table
          head={['섹션', '방식', '하는 일']}
          rows={[
            ['다시 구매', `${MODEL_INFO.M1.name} (기본)`, '지난 주문에서 자주·최근에 산 상품일수록 위에 놓습니다 (최근성 가중 구매 빈도).'],
            ['', MODEL_INFO.M3_B.name, '구매 습관에 재구매율·함께 구매·주문 주기 같은 신호를 더해 LightGBM 랭킹 모델이 순서를 다시 매깁니다.'],
            ['', MODEL_INFO.M0.name, '모두에게 같은 인기 순위. 개인화의 효과를 재는 기준선입니다.'],
            ['새롭게 발견', MODEL_INFO.M2_cosine.name, '아직 사 본 적 없는 상품 중, 자주 사는 상품과 함께 담기는 상품 (코사인 유사도 + 최근성).'],
            [PAGE_NAMES.playground, '함께 구매 이웃 표', '담은 상품과 함께 담기는 상품을 브라우저에서 바로 계산합니다.'],
          ]}
          min={640}
        />
        <h3 className="m-0 mb-3 mt-8 text-body font-medium">출처 표시의 의미</h3>
        <Table head={['표시', '뜻', '쓰이는 곳']} rows={PROVENANCE.map(([a, b, c]) => [<span key="p" className="font-mono text-tag">{a}</span>, b, c])} />
        <ul className={`${ul} mt-4`}>
          <li className={li}>추천 이유는 점수 계산에 실제로 쓰인 값으로만 만듭니다. 화면은 이유 문장을 계산값과 다시 대조하고, 맞지 않으면 이유를 숨깁니다.</li>
          <li className={li}>점수는 순서를 정하기 위한 추천 점수이며 구매 확률이 아닙니다.</li>
          <li className={li}>모든 데이터 파일은 빌드 때 기록한 지문(SHA-256)과 대조한 뒤에만 화면에 나옵니다. 하나라도 다르면 추천을 하나도 보여주지 않습니다.</li>
        </ul>
      </Section>

      <Section index="04" title="어떻게 평가했나" id="evaluation">
        <ul className={ul}>
          <li className={li}><b className="font-medium text-ink">고객 단위 분할:</b> 고객을 학습 80% · 검증 10% · 테스트 10%로 고정 분할합니다. 평가 고객은 학습에 쓰이지 않습니다.</li>
          <li className={li}><b className="font-medium text-ink">정답:</b> 각 고객의 마지막 주문. 그 이전 주문만 사용하며, 정답이 새어 들어가지 않았는지 자동 검사합니다.</li>
          <li className={li}><b className="font-medium text-ink">지표:</b> 주 지표 NDCG@10, 함께 Recall@10과 다시 산 상품·새 상품별 Recall. 다양성과 인기 쏠림도 같이 봅니다.</li>
          <li className={li}><b className="font-medium text-ink">불확실성:</b> 고객을 1,000번 재표집한 95% 구간. 두 방식은 같은 고객끼리 짝지어 차이를 비교합니다.</li>
          <li className={li}><b className="font-medium text-ink">테스트 데이터:</b> 설정을 모두 고정한 뒤 단 한 번만 사용했고, 결과를 본 뒤 모델·기준을 바꾸지 않았습니다.</li>
        </ul>
      </Section>

      <Section index="05" title="결과를 어떻게 읽나" id="results">
        <ul className={ul}>
          <li className={li}>
            {d?.metricsNotes[1] ?? '합성 데이터의 생성 규칙상 구매 습관 기반과 구매 패턴 AI의 차이가 뚜렷하게 나타나지 않았습니다.'} 원인은 (a) 재구매 생성 규칙이 구매 습관 기반의 점수식과 같은 형태라는 점, (b) 평가 고객 수가 적어 구간이 넓다는 점입니다.
          </li>
          <li className={li}>실제 데이터 실험에서는 구매 패턴 AI가 구매 습관 기반보다 작지만 통계적으로 확인된 차이로 앞섰습니다. 그러나 서버 비용과 운영 복잡도가 커서, 기본 추천은 구매 습관 기반으로 두고 구매 패턴 AI는 비교용으로 보여줍니다 (수치는 비공개).</li>
          <li className={li}>원칙: 복잡한 모델은 작은 개선만으로 채택하지 않습니다. 정확도, 다양성, 설명 가능성, 비용을 함께 봅니다.</li>
        </ul>
        <TextLink to="/compare" className="mt-5 inline-block text-sm">
          합성 데이터 평가 수치 보기 ({PAGE_NAMES.compare}) →
        </TextLink>
      </Section>

      <Section index="06" title="한계와 다음 연구" id="limits">
        <ul className={ul}>
          <li className={li}>합성 데이터에는 계절, 품절, 가격, 프로모션 같은 실제 행동의 복잡함이 없습니다. 이 데이터에서의 순위는 현실 성능을 뜻하지 않습니다.</li>
          <li className={li}>데모 고객은 유형별 6명, 모두 24명입니다.</li>
          <li className={li}>새 상품 추천은 후보를 찾는 단계에서 많이 놓칩니다. 후보 생성 개선, 거의 맞힌 재구매 상품, 발견 섹션의 인기 쏠림, 이력이 짧은 고객의 방식 선택을 후속 연구로 남겨 두었습니다.</li>
          <li className={li}>상품별 재구매 주기를 넣은 다음 버전의 합성 데이터(synthetic-v2)로, 구매 패턴 AI가 추가 신호를 활용하는지 따로 실험할 계획입니다.</li>
          <li className={li}>행렬 분해·딥러닝 계열 모델은 이번 범위에 포함하지 않았습니다.</li>
        </ul>
      </Section>

      <Section index="07" title="기술 구성" id="stack">
        <Table
          head={['부분', '사용한 것']}
          rows={[
            ['데이터·모델', 'Python · pandas · SciPy(희소 행렬) · LightGBM(LambdaRank, TreeSHAP 이유)'],
            ['서버', 'FastAPI — 구매 습관 기반 · 인기 상품 기반 · 함께 구매하는 상품을 요청마다 계산'],
            ['화면', 'React · TypeScript · Vite · Tailwind CSS · Motion · React Router'],
            ['검증', 'pytest · Vitest · Playwright, 데이터 지문(SHA-256)·모델 버전·이유 정합성 검사'],
          ]}
          min={480}
        />
        <p className="m-0 mt-4 text-small text-muted">소스 저장소는 현재 비공개입니다.</p>
        {d && (
          <p className="meta m-0 mt-6" data-testid="about-versions">
            {d.manifest.dataset_version} · manifest {d.manifest.created_at.slice(0, 10)} · {Object.values(d.manifest.models).map((m) => m.model_version).join(' · ')}
          </p>
        )}
      </Section>
    </div>
  );
}
