import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { ModelSwitch } from '../components/ModelSwitch';
import { VerifiedGate } from '../components/VerifiedGate';
import type { AppData, CI, MetricKey, ModelKey, RepeatModel } from '../data/types';
import { ciVerdict, fmt3, fmtSigned, pct, sideBySide, type Verdict } from '../lib/compare';
import { MODEL_INFO, SEGMENTS } from '../lib/models';
import { moveAria, moveLabel } from '../lib/reasons';

export default function Compare() {
  return <VerifiedGate>{(data) => <CompareView data={data} />}</VerifiedGate>;
}

const TARGETS: RepeatModel[] = ['M3_B', 'M0'];

const METRICS: { key: MetricKey; label: string; help: string }[] = [
  { key: 'ndcg@10', label: 'NDCG@10', help: '정답 상품이 위쪽에 있을수록 높음 (주 지표)' },
  { key: 'recall@10', label: 'Recall@10', help: '실제 다음 장바구니 중 10개 추천에 든 비율' },
  { key: 'recall_repeat@10', label: '재구매 Recall', help: '다시 산 상품만 기준' },
  { key: 'recall_new@10', label: '신규 Recall', help: '처음 산 상품만 기준' },
];

/** Roles and evaluation purpose (D-018, D-019, D-021). Text only — no numbers. */
const ROLES: { key: ModelKey; metricsKey: string; role: string; where: string; purpose: string }[] = [
  { key: 'M1', metricsKey: 'M1', role: '개인화 재구매 — 기본 방식', where: '추천 체험 · 다시 구매할 상품 (기본)', purpose: '단순한 개인화가 기준선보다 얼마나 나은가' },
  { key: 'M3_B', metricsKey: 'M3_B', role: '학습형 랭커 — 비교용', where: '추천 체험 · 방식 전환', purpose: '복잡한 모델이 기본 방식보다 추가 이득이 있는가' },
  { key: 'M0', metricsKey: 'M0', role: '인기순 — 기준선', where: '추천 체험 · 방식 전환, 추천 보충', purpose: '개인화 없이 얻는 성능의 바닥' },
  { key: 'M2_cosine', metricsKey: 'M2_cosine_discovery', role: '함께 구매 기반 신규 상품 발견', where: '추천 체험 · 함께 구매하는 상품, 장바구니 놀이터', purpose: '사 본 적 없는 상품을 얼마나 찾아내는가 (신규 Recall)' },
];

const VERDICT_TEXT: Record<Verdict, string> = {
  higher: '앞이 더 높음 — 구간이 0을 포함하지 않음',
  lower: '앞이 더 낮음 — 구간이 0을 포함하지 않음',
  inconclusive: '구분할 수 없음 — 구간이 0을 포함',
};

const ciText = (c: CI) => `${fmt3(c.mean)} [${fmt3(c.lo)}–${fmt3(c.hi)}]`;
const pairLabel = (k: string) =>
  k
    .split(' - ')
    .map((m) => MODEL_INFO[m as ModelKey]?.name ?? m)
    .join(' − ');

function SectionHead({ index, title, id, children }: { index: string; title: string; id: string; children?: React.ReactNode }) {
  return (
    <div className="mb-6">
      <p className="meta m-0 mb-2">{index}</p>
      <h2 id={id} className="m-0 font-display text-[clamp(24px,2.6vw,32px)] font-medium leading-tight tracking-[-0.02em]">
        {title}
      </h2>
      {children && <div className="mt-3 max-w-[68ch] text-sm leading-[1.7] text-ink-2">{children}</div>}
    </div>
  );
}

export function CompareView({ data }: { data: AppData }) {
  const [params, setParams] = useSearchParams();
  const ids = data.customers.map((c) => c.demo_id);
  const cid = ids.includes(params.get('c') ?? '') ? params.get('c')! : ids[0]!;
  const target: RepeatModel = TARGETS.includes(params.get('m') as RepeatModel) ? (params.get('m') as RepeatModel) : 'M3_B';
  const [answers, setAnswers] = useState(false);

  const update = (next: { c?: string; m?: RepeatModel }) =>
    setParams({ c: next.c ?? cid, m: next.m ?? target }, { replace: true, preventScrollReset: true });

  const customer = data.customers.find((c) => c.demo_id === cid)!;
  const recs = data.recs[cid]!.repeat;
  const s = sideBySide(recs.M1, recs[target]);
  const hits = new Set(customer.next_basket.map((x) => x.product_id));
  const name = (id: number) => data.products.get(id)!.name;
  const hitCount = (items: { product_id: number }[]) => items.filter((r) => hits.has(r.product_id)).length;
  const segLabel = (seg: string) => SEGMENTS.find((x) => x.key === seg)?.label ?? seg;
  const m = data.metrics;

  return (
    <div className="wrap pb-16">
      <header className="border-b border-line pb-8 pt-12 md:pt-16">
        <p className="meta m-0 mb-3">추천 방식 비교</p>
        <h1 className="m-0 font-display text-[clamp(32px,3.8vw,52px)] font-medium leading-[1.15] tracking-[-0.03em]">추천 방식 비교</h1>
        <p className="m-0 mt-4 max-w-[68ch] text-[15px] leading-[1.75] text-ink-2">
          같은 고객에게 방식마다 무엇을 추천하는지 나란히 보고, 합성 데이터 평가 결과를 확인합니다.
        </p>
        <p className="m-0 mt-3 max-w-[68ch] border-l-2 border-sage pl-3 text-[13px] text-ink-2" role="note">
          {m.notes[0]} 실제 데이터 성능은 공개하지 않으며, 프로젝트의 최종 평가는 아직 진행 전입니다.
        </p>
      </header>

      {/* 1. same customer side by side */}
      <section aria-labelledby="sbs" className="border-b border-ink py-10">
        <SectionHead index="01" title="같은 고객, 다른 방식" id="sbs">
          기본 방식(구매 습관 기반)과 다른 방식의 Top 10을 나란히 놓습니다. 표시는 기본 방식 대비 순위 변화입니다.
        </SectionHead>
        <div className="mb-6 flex flex-wrap items-end gap-x-8 gap-y-4">
          <label className="flex flex-col gap-1.5 text-[13px] text-ink-2">
            고객
            <select
              value={cid}
              onChange={(e) => update({ c: e.target.value })}
              className="min-h-11 min-w-[240px] border border-ink bg-paper px-3 text-[15px] text-ink"
            >
              {SEGMENTS.map((g) => (
                <optgroup key={g.key} label={g.label}>
                  {data.customers
                    .filter((c) => c.segment === g.key)
                    .map((c) => (
                      <option key={c.demo_id} value={c.demo_id}>
                        {c.demo_id} · 지난 주문 {c.n_past_orders}회
                      </option>
                    ))}
                </optgroup>
              ))}
            </select>
          </label>
          <div className="flex flex-col gap-1.5 text-[13px] text-ink-2">
            <span id="target-label">비교할 방식</span>
            <ModelSwitch value={target} onChange={(mm) => update({ m: mm })} options={TARGETS} label="비교할 방식" />
          </div>
          <label className="flex min-h-11 cursor-pointer select-none items-center gap-2.5 text-[13px] text-ink-2">
            <input type="checkbox" className="switch" checked={answers} onChange={(e) => setAnswers(e.target.checked)} />
            실제 다음 장바구니와 비교
          </label>
        </div>

        <p className="m-0 mb-4 text-[13px] text-ink-2" aria-live="polite" data-testid="sbs-summary">
          {customer.demo_id} ({segLabel(customer.segment)}) · 겹치는 상품 <b className="font-medium">{s.overlap}</b>/10 · 같은 순위{' '}
          <b className="font-medium">{s.sameRank}</b> · 순위 다름 <b className="font-medium">{s.rankChanged}</b> · {MODEL_INFO[target].name}에만 있음{' '}
          <b className="font-medium">{s.onlyOther}</b>
          {answers && (
            <span data-testid="sbs-hits">
              {' '}
              · 실제로 담은 상품: {MODEL_INFO.M1.name} {hitCount(recs.M1)}개, {MODEL_INFO[target].name} {hitCount(recs[target])}개 (합성 정답 {hits.size}개)
            </span>
          )}
        </p>

        <div className="grid grid-cols-1 gap-8 md:grid-cols-2">
          {/* base column */}
          <div>
            <p className="meta m-0 mb-2">
              기준 · {MODEL_INFO.M1.name} ({MODEL_INFO.M1.code}) · {recs.M1[0]?.model_version}
            </p>
            <ol className="m-0 list-none border-t border-ink p-0" aria-label={`${MODEL_INFO.M1.name} Top 10`}>
              {s.base.map(({ item, otherRank }) => (
                <li key={item.product_id} className="grid grid-cols-[28px_minmax(0,1fr)_auto] items-baseline gap-x-3 border-b border-line py-2.5 text-sm">
                  <span className="font-latin text-lg leading-none">{item.rank}</span>
                  <span className="min-w-0">
                    {name(item.product_id)}
                    {answers && hits.has(item.product_id) && <span className="ml-1.5 text-xs text-sage-ink">✓ 실제로 담음</span>}
                  </span>
                  <span className="text-xs text-muted">{otherRank === null ? `${MODEL_INFO[target].name}에 없음` : `→ ${otherRank}위`}</span>
                </li>
              ))}
            </ol>
          </div>
          {/* target column */}
          <div>
            <p className="meta m-0 mb-2">
              비교 · {MODEL_INFO[target].name} ({MODEL_INFO[target].code}) · {recs[target][0]?.model_version}
            </p>
            <ol className="m-0 list-none border-t border-ink p-0" aria-label={`${MODEL_INFO[target].name} Top 10`}>
              {s.other.map(({ item, move }) => (
                <li key={item.product_id} className="grid grid-cols-[28px_minmax(0,1fr)_auto] items-baseline gap-x-3 border-b border-line py-2.5 text-sm">
                  <span className="font-latin text-lg leading-none">{item.rank}</span>
                  <span className="min-w-0">
                    {name(item.product_id)}
                    {answers && hits.has(item.product_id) && <span className="ml-1.5 text-xs text-sage-ink">✓ 실제로 담음</span>}
                  </span>
                  <span className={`text-xs ${move.kind === 'up' || move.kind === 'new' ? 'text-sage-ink' : 'text-muted'}`}>
                    <span aria-hidden="true">{move.kind === 'new' ? `${MODEL_INFO.M1.name}에 없음` : moveLabel(move)}</span>
                    <span className="sr-only">{moveAria(move)}</span>
                  </span>
                </li>
              ))}
            </ol>
          </div>
        </div>
        {target === 'M3_B' && <p className="m-0 mt-4 text-[12.5px] text-muted">{m.notes[1]}</p>}
        <p className="m-0 mt-4 text-[13px]">
          <Link to="/" className="border-b border-sage text-sage-ink no-underline">
            추천 체험에서 이유까지 보기 →
          </Link>
        </p>
      </section>

      {/* 2. roles */}
      <section aria-labelledby="roles" className="border-b border-ink py-10">
        <SectionHead index="02" title="방식별 역할과 평가 목적" id="roles">
          네 방식은 같은 문제를 푸는 경쟁 모델이 아닙니다. 재구매(M0·M1·M3-B)와 신규 발견(M2)은 평가 목적이 다릅니다.
        </SectionHead>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-ink text-[12px] text-muted">
                <th scope="col" className="py-2 pr-4 font-normal">방식</th>
                <th scope="col" className="py-2 pr-4 font-normal">역할</th>
                <th scope="col" className="py-2 pr-4 font-normal">쓰이는 곳</th>
                <th scope="col" className="py-2 pr-4 font-normal">평가로 확인하는 것</th>
                <th scope="col" className="py-2 font-normal">출처 · 버전</th>
              </tr>
            </thead>
            <tbody>
              {ROLES.map((r) => (
                <tr key={r.key} className="border-b border-line align-top">
                  <th scope="row" className="py-3 pr-4 font-medium">
                    {MODEL_INFO[r.key].name}
                    <span className="meta block">{MODEL_INFO[r.key].code}</span>
                  </th>
                  <td className="py-3 pr-4">{r.role}</td>
                  <td className="py-3 pr-4 text-ink-2">{r.where}</td>
                  <td className="py-3 pr-4 text-ink-2">{r.purpose}</td>
                  <td className="meta py-3">
                    PRECOMPUTED
                    <br />
                    {data.manifest.models[r.key]?.model_version}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 3. metrics */}
      <section aria-labelledby="perf" className="border-b border-ink py-10">
        <SectionHead index="03" title="합성 데이터 평가 결과" id="perf">
          {m.population} 기준, 고객별 평균과 고객 재표집(bootstrap) 95% 구간입니다. 값은 <code className="meta">metrics.json</code>을 그대로 표시합니다.
        </SectionHead>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse text-left text-sm" data-testid="metrics-table">
            <caption className="sr-only">방식별 지표: 평균 [95% 구간]</caption>
            <thead>
              <tr className="border-b border-ink text-[12px] text-muted">
                <th scope="col" className="py-2 pr-4 font-normal">방식</th>
                {METRICS.map((x) => (
                  <th key={x.key} scope="col" className="py-2 pr-4 font-normal" title={x.help}>
                    {x.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ROLES.map((r) => {
                const mm = m.models[r.metricsKey];
                if (!mm) return null;
                return (
                  <tr key={r.key} className={`border-b border-line ${r.key === 'M2_cosine' ? 'bg-tile-sage' : ''}`}>
                    <th scope="row" className="py-3 pr-4 font-medium">
                      {MODEL_INFO[r.key].name}
                      {r.key === 'M2_cosine' && <span className="block text-xs font-normal text-muted">발견 전용 — 신규 Recall로 평가</span>}
                    </th>
                    {METRICS.map((x) => (
                      <td key={x.key} className="py-3 pr-4 font-mono text-[13px]" data-testid={`m-${r.metricsKey}-${x.key}`}>
                        {ciText(mm.overall[x.key])}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <ul className="m-0 mt-3 list-none p-0 text-xs text-muted">
          {METRICS.map((x) => (
            <li key={x.key}>
              {x.label}: {x.help}
            </li>
          ))}
          <li>재구매·신규 Recall은 해당 상품이 있는 고객만 포함합니다(고객 수가 다름).</li>
        </ul>
      </section>

      {/* 4. paired */}
      <section aria-labelledby="paired" className="border-b border-ink py-10">
        <SectionHead index="04" title="같은 고객끼리 비교한 차이" id="paired">
          같은 고객에서 두 방식의 차이를 재표집한 95% 구간입니다. 구간이 0을 포함하면 차이가 있다고 말하지 않습니다.
        </SectionHead>
        <div className="flex flex-col gap-6">
          {Object.entries(m.paired).map(([k, per]) => (
            <div key={k} className="border-t border-line pt-4">
              <p className="m-0 mb-2 font-medium">{pairLabel(k)}</p>
              <dl className="m-0 grid grid-cols-1 gap-y-2 text-sm sm:grid-cols-[140px_minmax(0,1fr)]">
                {(Object.entries(per) as [MetricKey, CI][]).map(([mk, ci]) => (
                  <div key={mk} className="contents">
                    <dt className="text-muted">{METRICS.find((x) => x.key === mk)?.label ?? mk}</dt>
                    <dd className="m-0" data-testid={`p-${k}-${mk}`}>
                      <span className="font-mono text-[13px]">
                        {fmtSigned(ci.mean)} [{fmtSigned(ci.lo)} ~ {fmtSigned(ci.hi)}]
                      </span>{' '}
                      <span className={ciVerdict(ci) === 'inconclusive' ? 'text-muted' : 'text-sage-ink'}>· {VERDICT_TEXT[ciVerdict(ci)]}</span>
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>
        <p className="m-0 mt-6 max-w-[68ch] text-[13px] text-ink-2">
          {m.notes[1]} {m.notes[2]}
        </p>
      </section>

      {/* 5. diversity */}
      <section aria-labelledby="div" className="py-10">
        <SectionHead index="05" title="다양성과 인기 편향" id="div">
          정확도만으로는 보이지 않는 차이입니다. 카탈로그 커버리지는 평가 고객 전체에 추천된 서로 다른 상품의 비율, 인기 상위 1% 비중은 추천 중 가장 많이 팔린 1% 상품의 비율입니다.
        </SectionHead>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[480px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-ink text-[12px] text-muted">
                <th scope="col" className="py-2 pr-4 font-normal">방식</th>
                <th scope="col" className="py-2 pr-4 font-normal">카탈로그 커버리지</th>
                <th scope="col" className="py-2 font-normal">인기 상위 1% 비중</th>
              </tr>
            </thead>
            <tbody>
              {ROLES.map((r) => {
                const mm = m.models[r.metricsKey];
                if (!mm) return null;
                return (
                  <tr key={r.key} className="border-b border-line">
                    <th scope="row" className="py-3 pr-4 font-medium">
                      {MODEL_INFO[r.key].name}
                    </th>
                    <td className="py-3 pr-4 font-mono text-[13px]">{pct(mm.catalog_coverage)}</td>
                    <td className="py-3 font-mono text-[13px]">{pct(mm.share_top1pct_popular)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
