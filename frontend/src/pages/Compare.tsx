import { useState } from 'react';
import { useSearchParams } from 'react-router';
import { RankColumn } from '../components/compare/RankColumn';
import { ModelSwitch } from '../components/ModelSwitch';
import { Expander } from '../components/ui/Expander';
import { PageHeader, PageLead, PageNote, PageSection } from '../components/ui/Page';
import { TextLink } from '../components/ui/TextLink';
import { Toggle } from '../components/ui/Toggle';
import { VerifiedGate } from '../components/VerifiedGate';
import type { AppData, CI, MetricKey, ModelKey, RepeatModel } from '../data/types';
import { ciVerdict, fmt3, fmtSigned, pct, sideBySide, type Verdict } from '../lib/compare';
import { customerLabel, MODEL_INFO, PAGE_NAMES, SEGMENTS } from '../lib/models';
import { moveAria, moveLabel } from '../lib/reasons';

export default function Compare() {
  return <VerifiedGate>{(data) => <CompareView data={data} />}</VerifiedGate>;
}

const TARGETS: RepeatModel[] = ['M3_B', 'M0'];

/** `short` sits under the column name for readers who do not know the metric; `help` is the one-line definition. */
const METRICS: { key: MetricKey; label: string; short: string; help: string }[] = [
  { key: 'ndcg@10', label: 'NDCG@10', short: '맞힌 상품이 얼마나 위에 있나', help: '실제로 산 상품이 추천 상위 10개 안에서 위쪽에 있을수록 높습니다 (주 지표)' },
  { key: 'recall@10', label: 'Recall@10', short: '실제로 산 상품을 얼마나 맞혔나', help: '실제 다음 장바구니 상품 중 추천 10개에 든 비율' },
  { key: 'recall_repeat@10', label: '재구매 Recall', short: '다시 산 상품을 얼마나 맞혔나', help: '다시 산 상품만 놓고 잰 Recall' },
  { key: 'recall_new@10', label: '신규 Recall', short: '처음 산 상품을 얼마나 맞혔나', help: '처음 산 상품만 놓고 잰 Recall' },
];

/** Roles and evaluation purpose (D-018, D-019, D-021). Text only — no numbers. */
const ROLES: { key: ModelKey; metricsKey: string; role: string; where: string; purpose: string }[] = [
  { key: 'M1', metricsKey: 'M1', role: '개인화 재구매 — 기본 방식', where: '추천 체험 · 다시 구매할 상품 (기본)', purpose: '단순한 개인화가 기준선보다 얼마나 나은가' },
  { key: 'M3_B', metricsKey: 'M3_B', role: '학습형 랭커 — 비교용', where: '추천 체험 · 방식 전환', purpose: '복잡한 모델이 기본 방식보다 추가 이득이 있는가' },
  { key: 'M0', metricsKey: 'M0', role: '인기순 — 기준선', where: '추천 체험 · 방식 전환, 추천 보충', purpose: '개인화 없이 얻는 성능의 바닥' },
  { key: 'M2_cosine', metricsKey: 'M2_cosine_discovery', role: '함께 구매 기반 신규 상품 발견', where: '추천 체험 · 함께 구매하는 상품, 장바구니로 추천받기', purpose: '사 본 적 없는 상품을 얼마나 찾아내는가 (신규 Recall)' },
];

const VERDICT_TEXT: Record<Verdict, string> = {
  higher: '앞이 더 높음 — 구간이 0을 포함하지 않음',
  lower: '앞이 더 낮음 — 구간이 0을 포함하지 않음',
  inconclusive: '구분할 수 없음 — 구간이 0을 포함',
};

/** one sentence for the paired NDCG@10 difference 구매 패턴 AI − 구매 습관 기반, chosen by the interval (no cherry-picking) */
const AI_VS_HABIT: Record<Verdict, string> = {
  higher: '합성 데이터에서는 구매 패턴 AI가 구매 습관 기반보다 높았어요.',
  lower: '합성 데이터에서는 구매 패턴 AI가 구매 습관 기반보다 낮았어요.',
  inconclusive: '합성 데이터에서는 구매 습관 기반과 구매 패턴 AI의 차이가 뚜렷하지 않았어요.',
};
const SUMMARY_BARS: { key: RepeatModel; metricsKey: string }[] = [
  { key: 'M1', metricsKey: 'M1' },
  { key: 'M3_B', metricsKey: 'M3_B' },
  { key: 'M0', metricsKey: 'M0' },
];
/** 0.324 -> 3 ("3개 중 1개꼴") */
const oneIn = (x: number) => Math.max(1, Math.round(1 / x));

const ciText = (c: CI) => `${fmt3(c.mean)} [${fmt3(c.lo)}–${fmt3(c.hi)}]`;
const pairLabel = (k: string) =>
  k
    .split(' - ')
    .map((m) => MODEL_INFO[m as ModelKey]?.name ?? m)
    .join(' − ');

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
  const [details, setDetails] = useState(false);
  const ov = (k: string, mk: MetricKey) => m.models[k]?.overall[mk];
  const bars = SUMMARY_BARS.flatMap((b) => {
    const ci = ov(b.metricsKey, 'ndcg@10');
    return ci ? [{ key: b.key, ci }] : [];
  });
  const maxNdcg = Math.max(...bars.map((b) => b.ci.mean), 1e-9);
  const nUsers = ov('M1', 'ndcg@10')?.n_users;
  const popVsHabit = m.paired['M1 - M0']?.['ndcg@10'];
  const beatsPopular = !!popVsHabit && ciVerdict(popVsHabit) === 'higher';
  const aiVsHabit = m.paired['M3_B - M1']?.['ndcg@10'];
  const recallM1 = ov('M1', 'recall@10');
  const recallM0 = ov('M0', 'recall@10');
  const discNew = ov('M2_cosine_discovery', 'recall_new@10');
  const popNew = ov('M0', 'recall_new@10');

  return (
    <div className="wrap pb-16">
      <PageHeader title={PAGE_NAMES.compare} titleId="compare-title">
        <PageLead>같은 고객에게 추천 방식마다 무엇을 추천하는지 비교해 보고, 합성 데이터로 평가한 결과도 확인해 보세요.</PageLead>
        <PageNote>{m.notes[0]} 실제 데이터 성능은 비공개로 따로 평가했으며 이 화면에는 공개하지 않습니다.</PageNote>
      </PageHeader>

      {/* 1. same customer side by side */}
      <PageSection number="01" label="나란히 보기" title="같은 고객, 다른 방식" id="sbs"
        intro={<>
          기본 방식(구매 습관 기반)과 다른 방식의 Top 10을 나란히 놓습니다. 표시는 기본 방식 대비 순위 변화입니다.
        </>}>
        <div className="mb-6 flex flex-wrap items-end gap-x-8 gap-y-4">
          <label className="flex flex-col gap-1.5 text-small text-ink-2">
            고객
            <select
              value={cid}
              onChange={(e) => update({ c: e.target.value })}
              className="min-h-11 min-w-[240px] border border-ink bg-paper px-3 text-body text-ink"
            >
              {SEGMENTS.map((g) => (
                <optgroup key={g.key} label={g.label}>
                  {data.customers
                    .filter((c) => c.segment === g.key)
                    .map((c) => (
                      <option key={c.demo_id} value={c.demo_id}>
                        {customerLabel(c.demo_id)} · 지난 주문 {c.n_past_orders}회
                      </option>
                    ))}
                </optgroup>
              ))}
            </select>
          </label>
          <div className="flex flex-col gap-1.5 text-small text-ink-2">
            <span id="target-label">비교할 방식</span>
            <ModelSwitch value={target} onChange={(mm) => update({ m: mm })} options={TARGETS} label="비교할 방식" />
          </div>
          <Toggle checked={answers} onChange={setAnswers} className="min-h-11 md:ml-auto">
            고객이 실제로 샀는지 확인하기
          </Toggle>
        </div>

        <p className="m-0 mb-4 text-small text-ink-2" aria-live="polite" data-testid="sbs-summary">
          {customerLabel(customer.demo_id)} ({segLabel(customer.segment)}) · 겹치는 상품 <b className="font-medium">{s.overlap}</b>/10 · 같은 순위{' '}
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
          <RankColumn
            caption={
              <>
                기준 · {MODEL_INFO.M1.name} ({MODEL_INFO.M1.code})
              </>
            }
            label={`${MODEL_INFO.M1.name} Top 10`}
            rows={s.base.map(({ item, otherRank }) => ({
              key: item.product_id,
              rank: item.rank,
              name: name(item.product_id),
              hit: answers && hits.has(item.product_id),
              note: otherRank === null ? `${MODEL_INFO[target].name}에 없음` : `→ ${otherRank}위`,
            }))}
          />
          <RankColumn
            caption={
              <>
                비교 · {MODEL_INFO[target].name} ({MODEL_INFO[target].code})
              </>
            }
            label={`${MODEL_INFO[target].name} Top 10`}
            rows={s.other.map(({ item, move }) => ({
              key: item.product_id,
              rank: item.rank,
              name: name(item.product_id),
              hit: answers && hits.has(item.product_id),
              noteClass: move.kind === 'up' || move.kind === 'new' ? 'text-sage-ink' : 'text-muted',
              note: (
                <>
                  <span aria-hidden="true">{move.kind === 'new' ? `${MODEL_INFO.M1.name}에 없음` : moveLabel(move)}</span>
                  <span className="sr-only">{moveAria(move)}</span>
                </>
              ),
            }))}
          />
        </div>
        {target === 'M3_B' && <p className="m-0 mt-4 text-note text-muted">{m.notes[1]}</p>}
        <p className="m-0 mt-4 text-small">
          <TextLink to="/">추천 체험에서 이유까지 보기 →</TextLink>
        </p>
      </PageSection>

      {/* 2. roles */}
      <PageSection number="02" label="역할" title="방식별 역할과 평가 목적" id="roles"
        intro={<>
          네 방식은 같은 문제를 푸는 경쟁 모델이 아닙니다. 재구매(M0·M1·M3-B)와 신규 발견(M2)은 평가 목적이 다릅니다.
        </>}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-ink text-caption text-muted">
                <th scope="col" className="py-2 pr-4 font-normal">방식</th>
                <th scope="col" className="py-2 pr-4 font-normal">역할</th>
                <th scope="col" className="py-2 pr-4 font-normal">쓰이는 곳</th>
                <th scope="col" className="py-2 font-normal">평가로 확인하는 것</th>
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
                  <td className="py-3 text-ink-2" data-model-version={data.manifest.models[r.key]?.model_version}>{r.purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </PageSection>

      {/* 3. metrics: plain summary first (D-031); the full tables stay, folded under "상세 지표 보기" */}
      <PageSection number="03" label="평가 결과" title={beatsPopular ? '개인화 추천은 인기순보다 더 정확했어요' : '합성 데이터 평가 결과'} id="perf"
        intro={<>합성 고객 {nUsers}명이 실제로 다음에 산 상품을 추천 상위 10개 안, 높은 순위에 넣었는지 비교했어요.</>}>
        <ul className="m-0 flex max-w-[680px] list-none flex-col gap-3 p-0" aria-label="추천 방식별 NDCG@10" data-testid="summary-bars">
          {bars.map((b) => (
            <li key={b.key} className="grid grid-cols-[104px_minmax(0,1fr)_44px] items-center gap-3 text-sm sm:grid-cols-[128px_minmax(0,1fr)_48px]"
              title={`95% 구간 ${fmt3(b.ci.lo)}–${fmt3(b.ci.hi)}`} data-testid={`bar-${b.key}`}>
              <span className={b.key === 'M0' ? 'text-ink-2' : 'font-medium text-ink'}>{MODEL_INFO[b.key].name}</span>
              <span className="block h-3" aria-hidden="true">
                <span className={`block h-full rounded-r-[4px] ${b.key === 'M0' ? 'bg-muted' : 'bg-sage'}`} style={{ width: `${(b.ci.mean / maxNdcg) * 100}%` }} />
              </span>
              <span className="text-right font-mono text-small text-ink">{fmt3(b.ci.mean)}</span>
            </li>
          ))}
        </ul>
        <p className="m-0 mt-2 text-xs text-muted">NDCG@10 · 맞힌 상품이 얼마나 위에 있나 · 0–1, 높을수록 좋음</p>
        <ul className="m-0 mt-5 flex max-w-text list-none flex-col gap-2 p-0 text-sm leading-prose text-ink-2" data-testid="summary-text">
          {recallM1 && recallM0 && (
            <li>
              구매 습관 기반은 고객이 실제로 다음에 담은 상품 <b className="font-medium text-ink">{oneIn(recallM1.mean)}개 중 1개꼴</b>을 추천 상위 10개 안에 넣었어요. 인기순은{' '}
              {oneIn(recallM0.mean)}개 중 1개꼴이었어요. <span className="text-xs text-muted">(Recall@10 {pct(recallM1.mean)} · {pct(recallM0.mean)})</span>
            </li>
          )}
          {aiVsHabit && <li>{AI_VS_HABIT[ciVerdict(aiVsHabit)]}</li>}
        </ul>

        {discNew && (
          <div className="mt-8 max-w-text border-t border-line pt-5" data-testid="summary-discovery">
            <h3 className="m-0 text-sm font-medium text-ink">새로운 상품 발견 · {MODEL_INFO.M2_cosine.name}</h3>
            <p className="m-0 mt-2 font-display text-subsection text-ink">{pct(discNew.mean)}</p>
            <p className="m-0 mt-2 text-sm leading-prose text-ink-2">
              아직 사 본 적 없는 상품을 추천 10개 안에서 맞힌 비율이에요(신규 Recall).
              {popNew && discNew.mean >= popNew.mean * 1.5 && <> 인기순({pct(popNew.mean)})의 약 {Math.round((discNew.mean / popNew.mean) * 10) / 10}배예요.</>}{' '}
              다만 후보를 찾는 단계에서 많이 놓쳐서 아직 개선할 여지가 커요.
            </p>
          </div>
        )}

        <Expander id="perf-details" open={details} onToggle={() => setDetails((v) => !v)} label="상세 지표 보기">
          <div className="pt-6">
            <h3 className="m-0 text-base font-medium text-ink">방식별 지표</h3>
            <p className="m-0 mb-4 mt-2 max-w-text text-sm leading-prose text-ink-2">{m.population} 기준, 고객별 평균과 고객 재표집(bootstrap) 95% 구간입니다.</p>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-left text-sm" data-testid="metrics-table">
              <caption className="sr-only">방식별 지표: 평균 [95% 구간]</caption>
              <thead>
                <tr className="border-b border-ink text-caption text-muted">
                  <th scope="col" className="py-2 pr-4 font-normal">방식</th>
                  {METRICS.map((x) => (
                    <th key={x.key} scope="col" className="py-2 pr-4 align-bottom font-normal" title={x.help}>
                      {x.label}
                      <span className="block text-xs text-muted">{x.short}</span>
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
                        <td key={x.key} className="py-3 pr-4 font-mono text-small" data-testid={`m-${r.metricsKey}-${x.key}`}>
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
            <li>@10은 추천 상위 10개만 놓고 쟀다는 뜻입니다. 값은 0–1이며 클수록 좋습니다.</li>
            <li>재구매·신규 Recall은 해당 상품이 있는 고객만 포함합니다(고객 수가 다름).</li>
          </ul>
            <h3 className="m-0 mt-10 text-base font-medium text-ink" id="paired">같은 고객끼리 비교한 차이</h3>
            <p className="m-0 mb-4 mt-2 max-w-text text-sm leading-prose text-ink-2">
              같은 고객에서 두 방식의 차이를 재표집한 95% 구간입니다. 구간이 0을 포함하면 차이가 있다고 말하지 않습니다.
            </p>
          <div className="flex flex-col gap-6">
            {Object.entries(m.paired).map(([k, per]) => (
              <div key={k} className="border-t border-line pt-4">
                <p className="m-0 mb-2 font-medium">{pairLabel(k)}</p>
                <dl className="m-0 grid grid-cols-1 gap-y-2 text-sm sm:grid-cols-[140px_minmax(0,1fr)]">
                  {(Object.entries(per) as [MetricKey, CI][]).map(([mk, ci]) => (
                    <div key={mk} className="contents">
                      <dt className="text-muted">{METRICS.find((x) => x.key === mk)?.label ?? mk}</dt>
                      <dd className="m-0" data-testid={`p-${k}-${mk}`}>
                        <span className="font-mono text-small">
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
          <p className="m-0 mt-6 max-w-text text-small leading-prose text-ink-2">
            {m.notes[1]} {m.notes[2]}
          </p>
          </div>
        </Expander>
      </PageSection>

      {/* 5. diversity */}
      <PageSection number="04" label="다양성" title="다양성과 인기 편향" id="div" last
        intro={<>
          정확도만으로는 보이지 않는 차이입니다. 카탈로그 커버리지는 평가 고객 전체에 추천된 서로 다른 상품의 비율, 인기 상위 1% 비중은 추천 중 가장 많이 팔린 1% 상품의 비율입니다.
        </>}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[480px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-ink text-caption text-muted">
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
                    <td className="py-3 pr-4 font-mono text-small">{pct(mm.catalog_coverage)}</td>
                    <td className="py-3 font-mono text-small">{pct(mm.share_top1pct_popular)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </PageSection>
    </div>
  );
}
