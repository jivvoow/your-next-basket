import { LayoutGroup } from 'motion/react';
import { useCallback, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { CustomerPicker } from '../components/CustomerPicker';
import { DetailDrawer, type DrawerTarget } from '../components/DetailDrawer';
import { ModelSwitch } from '../components/ModelSwitch';
import { PackageGraphic } from '../components/PackageGraphic';
import { ProductCard, RankRow } from '../components/ProductCard';
import { VerifiedGate } from '../components/VerifiedGate';
import type { AppData, ModelKey, RecItem, RepeatModel, Segment } from '../data/types';
import { MODEL_INFO, SEGMENTS } from '../lib/models';
import { changeSummary, rankMove } from '../lib/reasons';

/** Gate: Home renders recommendations only from verified data (D-022/D-024). */
export default function Home() {
  return <VerifiedGate>{(data) => <HomeView data={data} />}</VerifiedGate>;
}

function Expander({ id, open, onToggle, label, children }: { id: string; open: boolean; onToggle: () => void; label: string; children: React.ReactNode }) {
  return (
    <>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={onToggle}
        className="mt-12 flex w-full items-center justify-between border-0 border-b border-t border-b-line border-t-ink bg-transparent py-4 text-left text-sm transition-colors hover:bg-tile"
      >
        <span>{open ? '접기' : label}</span>
        <span className="w-6 text-center font-mono text-base" aria-hidden="true">
          {open ? '−' : '+'}
        </span>
      </button>
      <div id={id} className="collapse" data-open={open} inert={!open}>
        <div>{children}</div>
      </div>
    </>
  );
}

export function HomeView({ data }: { data: AppData }) {
  const bySeg = useMemo(
    () => Object.fromEntries(SEGMENTS.map((s) => [s.key, data.customers.filter((c) => c.segment === s.key)])) as Record<Segment, AppData['customers']>,
    [data],
  );
  const firstSeg = SEGMENTS.find((s) => bySeg[s.key].length)!.key;
  const [segment, setSegment] = useState<Segment>(firstSeg);
  const [index, setIndex] = useState(0);
  const [model, setModel] = useState<RepeatModel>('M1');
  const [prevModel, setPrevModel] = useState<RepeatModel | null>(null);
  const [compare, setCompare] = useState(false);
  const [openTop, setOpenTop] = useState(false);
  const [openDisc, setOpenDisc] = useState(false);
  const [drawer, setDrawer] = useState<DrawerTarget | null>(null);

  const customer = bySeg[segment][index]!;
  const recs = data.recs[customer.demo_id]!;
  const list = recs.repeat[model];
  const prevList = prevModel ? recs.repeat[prevModel] : null;
  const prevRank = prevList ? new Map(prevList.map((r) => [r.product_id, r.rank])) : null;
  const hits = useMemo(() => new Set(customer.next_basket.map((x) => x.product_id)), [customer]);
  const disc = recs.discovery.M2_cosine;
  const P = (id: number) => data.products.get(id)!;

  const switchModel = (m: RepeatModel) => {
    setPrevModel(model);
    setModel(m);
  };
  const resetFor = (seg: Segment, i: number) => {
    setSegment(seg);
    setIndex(i);
    setPrevModel(null);
  };
  const open = (m: ModelKey) => (item: RecItem, el: HTMLElement) => setDrawer({ item, model: m, returnFocus: el });
  const closeDrawer = useCallback(() => setDrawer(null), []);

  const summary = prevList ? changeSummary(list, prevList) : null;
  const top3 = list.slice(0, 3).map((r) => P(r.product_id));
  const depts = new Set(disc.map((r) => P(r.product_id).department));

  return (
    <div className="wrap">
      {/* hero */}
      <section className="grid-12 items-end gap-y-8 pb-12 pt-12 md:pt-16" aria-labelledby="hero-title">
        <div className="col-span-12 flex flex-col gap-6 md:col-span-6">
          <p className="m-0 font-mono text-xs uppercase tracking-[0.14em] text-muted">Personalized grocery discovery</p>
          <h1 id="hero-title" className="m-0 text-balance font-display text-[clamp(36px,4.3vw,62px)] font-medium leading-[1.12] tracking-[-0.03em]">
            다음 장바구니에 담길 상품을, 지난 장보기에서 찾습니다.
          </h1>
          <p className="m-0 max-w-[44ch] text-base leading-[1.75] text-ink-2">
            자주 사는 상품은 다시 담기 좋은 순서로, 아직 사 보지 않은 상품은 함께 구매하는 패턴으로 제안합니다. 모든 추천에는 고른 이유가 함께 표시됩니다.
          </p>
          <div className="mt-2 flex flex-wrap gap-3">
            <a href="#repeat" className="inline-flex min-h-[46px] items-center gap-2.5 border border-ink bg-ink px-5 text-sm text-paper no-underline transition-colors hover:bg-ink-2">
              추천 체험하기 <span aria-hidden="true">↓</span>
            </a>
            <Link to="/compare" className="inline-flex min-h-[46px] items-center border border-ink px-5 text-sm no-underline transition-colors hover:bg-ink hover:text-paper">
              어떻게 추천하나요
            </Link>
          </div>
        </div>
        <div className="col-span-12 md:col-span-6" aria-hidden="true">
          <div className="relative aspect-[5/4] overflow-hidden bg-tile">
            <span className="absolute left-4 top-4 font-latin text-xl italic text-ink-2">No. {customer.demo_id}</span>
            {top3[1] && <PackageGraphic product={top3[1]} className="absolute bottom-[11%] left-[6%] z-[2] w-[30%]" />}
            {top3[0] && <PackageGraphic product={top3[0]} className="absolute bottom-[9%] left-[31%] z-[3] w-[38%]" />}
            {top3[2] && <PackageGraphic product={top3[2]} className="absolute bottom-[11%] right-[6%] z-[2] w-[30%]" />}
            <div className="absolute inset-x-4 bottom-3 flex justify-between gap-3">
              <span className="meta">{MODEL_INFO[model].name} · 1–3위</span>
              <span className="meta hidden sm:inline">{top3.map((p) => p.name).join(' / ')}</span>
            </div>
          </div>
        </div>
      </section>

      <CustomerPicker
        data={data}
        segment={segment}
        customer={customer}
        index={index}
        count={bySeg[segment].length}
        onSegment={(s) => resetFor(s, 0)}
        onNext={() => resetFor(segment, (index + 1) % bySeg[segment].length)}
      />

      {/* 01 repeat */}
      <section id="repeat" className="grid-12 scroll-mt-20 border-t border-ink pb-16 pt-12" aria-labelledby="repeat-title">
        <p className="meta col-span-12 m-0 mb-3 mt-1.5 leading-[1.7] md:col-span-2 md:mb-0">
          01
          <br />
          다시 구매
        </p>
        <div className="col-span-12 min-w-0 md:col-span-10">
          <div className="flex flex-wrap items-end justify-between gap-6">
            <h2 id="repeat-title" className="m-0 font-display text-[clamp(28px,3.1vw,40px)] font-medium leading-[1.18] tracking-[-0.025em]">
              다시 구매할 상품 <i className="font-latin font-normal text-sage">Top 10</i>
            </h2>
            <div className="flex w-full flex-col items-start gap-3 sm:w-auto md:items-end">
              <ModelSwitch value={model} onChange={switchModel} />
              <Link
                to={`/compare?c=${customer.demo_id}&m=${model === 'M1' ? 'M3_B' : model}`}
                className="border-b border-sage text-[13px] text-sage-ink no-underline"
              >
                기본 방식과 나란히 보기 →
              </Link>
              <label className="flex cursor-pointer select-none items-center gap-2.5 text-[13px] text-ink-2">
                <input type="checkbox" className="switch" checked={compare} onChange={(e) => setCompare(e.target.checked)} />
                실제 다음 장바구니와 비교
              </label>
            </div>
          </div>
          <p className="m-0 mt-4 max-w-[68ch] text-sm leading-[1.7] text-ink-2" data-testid="model-desc">
            {MODEL_INFO[model].desc}
          </p>
          <div className="mb-4 mt-6 flex min-h-[34px] flex-wrap items-end justify-between gap-x-6 gap-y-2 border-b border-line pb-3">
            <span className="text-[13px] text-ink-2" aria-live="polite" data-testid="change-summary">
              {summary && prevModel ? (
                <>
                  ‘{MODEL_INFO[prevModel].name}’ 대비 · 순위 변경 <b className="font-medium text-sage-ink">{summary.moved}</b> · 새로 들어옴{' '}
                  <b className="font-medium text-sage-ink">{summary.added}</b>
                  {summary.removed.length > 0 && ` · 빠짐: ${summary.removed.map((id) => P(id).name).join(', ')}`}
                </>
              ) : (
                '추천 방식을 바꾸면 무엇이 달라졌는지 여기에 표시됩니다.'
              )}
            </span>
            {compare && (
              <span className="text-[13px] text-sage-ink" data-testid="hit-summary">
                추천 10개 중 {list.filter((r) => hits.has(r.product_id)).length}개를 실제로 담았어요 (합성 정답 {hits.size}개)
              </span>
            )}
          </div>
          {model === 'M3_B' && <p className="m-0 mb-4 text-[12.5px] text-muted">{data.metricsNotes[1]}</p>}

          <LayoutGroup id={`repeat-${customer.demo_id}`} key={customer.demo_id}>
            <div className="grid grid-cols-2 gap-x-6 gap-y-8 md:grid-cols-3 lg:grid-cols-5 lg:gap-y-12 [&>*:first-child]:col-span-2 md:[&>*:first-child]:col-span-1">
              {list.slice(0, 5).map((r, i) => (
                <ProductCard
                  key={r.product_id}
                  lead={i === 0}
                  item={r}
                  product={P(r.product_id)}
                  section="repeat"
                  move={rankMove(r, prevRank)}
                  hit={compare && hits.has(r.product_id)}
                  isNew={!!prevRank && !prevRank.has(r.product_id)}
                  onOpen={open(model)}
                  reasonOk={!data.reasonIssues.has(r)}
                />
              ))}
            </div>
            <Expander id="repeat-rest" open={openTop} onToggle={() => setOpenTop((v) => !v)} label="Top 10 전체 보기 · 6–10위">
              {list.slice(5).map((r) => (
                <RankRow
                  key={r.product_id}
                  item={r}
                  product={P(r.product_id)}
                  section="repeat"
                  move={rankMove(r, prevRank)}
                  hit={compare && hits.has(r.product_id)}
                  isNew={!!prevRank && !prevRank.has(r.product_id)}
                  onOpen={open(model)}
                  reasonOk={!data.reasonIssues.has(r)}
                />
              ))}
            </Expander>
          </LayoutGroup>
          <p className="meta m-0 mt-6" data-testid="repeat-provenance">
            {list[0]?.provenance} · {list[0]?.model_version} ✓ manifest 확인 · {data.scoreNote}
          </p>
        </div>
      </section>

      {/* 02 discovery */}
      <section id="discover" className="grid-12 border-t border-ink pb-16 pt-12" aria-labelledby="disc-title">
        <div className="col-span-12 mb-8 flex flex-col gap-4 lg:col-span-3 lg:mb-0">
          <p className="meta m-0 mt-1.5 leading-[1.7]">
            02
            <br />
            새롭게 발견
          </p>
          <h2 id="disc-title" className="m-0 font-display text-[clamp(28px,3.1vw,40px)] font-medium leading-[1.18] tracking-[-0.025em]">
            {MODEL_INFO.M2_cosine.name}
          </h2>
          <p className="m-0 text-sm leading-[1.75] text-ink-2">{MODEL_INFO.M2_cosine.desc}</p>
          <p className="m-0 border-t border-line pt-3 text-[13px] text-ink-2">
            이 목록 · 카테고리 <b className="font-medium">{depts.size}</b>종 · 이미 산 상품 제외
          </p>
        </div>
        <div className="col-span-12 min-w-0 lg:col-span-9">
          <div className="grid grid-cols-2 gap-x-6 gap-y-8 lg:grid-cols-4 [&>*:first-child]:col-span-2 md:[&>*:first-child]:col-span-1">
            {disc.slice(0, 4).map((r, i) => (
              <ProductCard key={r.product_id} lead={i === 0} item={r} product={P(r.product_id)} section="discovery" move={{ kind: 'none' }} hit={false} isNew={false} onOpen={open('M2_cosine')} reasonOk={!data.reasonIssues.has(r)} />
            ))}
          </div>
          <Expander id="disc-rest" open={openDisc} onToggle={() => setOpenDisc((v) => !v)} label={`전체 보기 · 5–${disc.length}위`}>
            {disc.slice(4).map((r) => (
              <RankRow key={r.product_id} item={r} product={P(r.product_id)} section="discovery" move={{ kind: 'none' }} hit={false} isNew={false} onOpen={open('M2_cosine')} reasonOk={!data.reasonIssues.has(r)} />
            ))}
          </Expander>
          <p className="meta m-0 mt-6">
            {disc[0]?.provenance} · {disc[0]?.model_version} ✓ manifest 확인 · {MODEL_INFO.M2_cosine.code}
          </p>
        </div>
      </section>

      {/* 03 teaser */}
      <section className="grid-12 items-baseline gap-y-3 border-t border-ink py-8" aria-label="더 알아보기">
        <p className="meta col-span-12 m-0 md:col-span-2">
          03
          <br />더 알아보기
        </p>
        <p className="col-span-12 m-0 text-sm text-ink-2 md:col-span-7">
          추천 방식별 정확도와 다양성, 그리고 장바구니에 직접 담아 보는 놀이터는 다음 화면에서 볼 수 있습니다. 첫 화면에는 결과와 이유만 둡니다.
        </p>
        <Link to="/compare" className="col-span-12 justify-self-start border-b border-sage text-sm text-sage-ink no-underline md:col-span-3 md:justify-self-end">
          추천 방식 비교 →
        </Link>
      </section>

      <DetailDrawer target={drawer} products={data.products} compare={compare} hits={hits} issues={drawer ? data.reasonIssues.get(drawer.item) : undefined} onClose={closeDrawer} />
    </div>
  );
}
