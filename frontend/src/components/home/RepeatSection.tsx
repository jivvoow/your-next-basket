import { AnimatePresence, LayoutGroup, motion } from 'motion/react';
import type { AppData, Customer, RecItem, RepeatModel } from '../../data/types';
import { MOTION } from '../../design/motion';
import { objectParticle } from '../../lib/korean';
import { MODEL_INFO, SEGMENTS } from '../../lib/models';
import { changeSummary, rankMove } from '../../lib/reasons';
import { ModelSwitch } from '../ModelSwitch';
import { ProductCard, RankRow } from '../ProductCard';
import { Expander } from '../ui/Expander';
import { SectionIndex } from '../ui/SectionHeader';
import { TextLink } from '../ui/TextLink';
import { Toggle } from '../ui/Toggle';

interface Props {
  data: AppData;
  customer: Customer;
  model: RepeatModel;
  prevModel: RepeatModel | null;
  onModel: (m: RepeatModel) => void;
  compare: boolean;
  onCompare: (v: boolean) => void;
  hits: Set<number>;
  open: boolean;
  onToggleOpen: () => void;
  onOpenItem: (item: RecItem, el: HTMLElement) => void;
}

/** 01 — repeat purchases: model switch, change summary, top 5 cards + rows 6–10. */
export function RepeatSection({ data, customer, model, prevModel, onModel, compare, onCompare, hits, open, onToggleOpen, onOpenItem }: Props) {
  const recs = data.recs[customer.demo_id]!.repeat;
  const list = recs[model];
  const prevList = prevModel ? recs[prevModel] : null;
  const prevRank = prevList ? new Map(prevList.map((r) => [r.product_id, r.rank])) : null;
  const summary = prevList ? changeSummary(list, prevList) : null;
  const P = (id: number) => data.products.get(id)!;
  const itemProps = (r: RecItem) => ({
    item: r,
    product: P(r.product_id),
    section: 'repeat' as const,
    move: rankMove(r, prevRank),
    hit: compare && hits.has(r.product_id),
    isNew: !!prevRank && !prevRank.has(r.product_id),
    onOpen: onOpenItem,
    reasonOk: !data.reasonIssues.has(r),
  });

  const who = `고객 ${customer.demo_id}`;
  const segLabel = SEGMENTS.find((s) => s.key === customer.segment)?.label ?? customer.segment;
  return (
    <section id="repeat" className="grid-12 scroll-mt-20 border-t border-ink pb-16 pt-12" aria-labelledby="repeat-title">
      <SectionIndex number="3 · 맞춤 추천" label="다시 구매" className="col-span-12 mb-3 mt-1.5 md:col-span-2 md:mb-0" />
      <div className="col-span-12 min-w-0 md:col-span-10">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div>
            <h2 id="repeat-title" className="m-0 font-display text-section" data-testid="repeat-title">
              {who}
              {objectParticle(who)} 위한 다음 장바구니 추천
            </h2>
            <p className="m-0 mt-1.5 text-body text-ink-2">
              다시 구매할 상품 <i className="font-latin text-sage">Top 10</i>
            </p>
          </div>
          <div className="flex w-full flex-col items-start gap-3 sm:w-auto md:items-end">
            <ModelSwitch value={model} onChange={onModel} />
            <TextLink to={`/compare?c=${customer.demo_id}&m=${model === 'M1' ? 'M3_B' : model}`} className="text-small">
              기본 추천과 비교하기 →
            </TextLink>
            <Toggle checked={compare} onChange={onCompare}>
              실제 다음 장바구니와 비교
            </Toggle>
          </div>
        </div>
        <p className="m-0 mt-5 max-w-[72ch] border-l-2 border-sage bg-raised px-4 py-3 text-sm leading-[1.7] text-ink-2" aria-live="polite" data-testid="repeat-context">
          <b className="font-medium text-ink">{who}</b> · {segLabel} · 지난 주문 {customer.n_past_orders}회 · 재구매 비중 {Math.round(customer.repeat_share_history * 100)}%
          <br />
          {model === 'M0'
            ? '인기 상품 기반은 개인화 없이 모든 고객에게 같은 목록을 보여주는 기준선이에요.'
            : `이 고객의 지난 주문 ${customer.n_past_orders}회 구매 이력으로 순위를 매겼어요. 위에서 고객을 바꾸면 순위·추천 이유·발견 상품이 함께 바뀝니다.`}
        </p>
        <p className="m-0 mt-4 max-w-[68ch] text-sm leading-[1.7] text-ink-2" data-testid="model-desc">
          {MODEL_INFO[model].desc}
        </p>
        <div className="mb-4 mt-6 flex min-h-[34px] flex-wrap items-end justify-between gap-x-6 gap-y-2 border-b border-line pb-3">
          <span className="text-small text-ink-2" aria-live="polite" data-testid="change-summary">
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
            <span className="text-small text-sage-ink" data-testid="hit-summary">
              추천 10개 중 {list.filter((r) => hits.has(r.product_id)).length}개를 실제로 담았어요 (합성 정답 {hits.size}개)
            </span>
          )}
        </div>
        {model === 'M3_B' && <p className="m-0 mb-4 text-note text-muted">{data.metricsNotes[1]}</p>}

        <AnimatePresence initial={false} mode="wait">
        <motion.div key={customer.demo_id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: MOTION.fade / 1000 }}>
        <LayoutGroup id={`repeat-${customer.demo_id}`}>
          <div className="grid grid-cols-2 gap-x-6 gap-y-8 md:grid-cols-3 lg:grid-cols-5 lg:gap-y-12 [&>*:first-child]:col-span-2 md:[&>*:first-child]:col-span-1">
            {list.slice(0, 5).map((r, i) => (
              <ProductCard key={r.product_id} lead={i === 0} {...itemProps(r)} />
            ))}
          </div>
          <Expander id="repeat-rest" open={open} onToggle={onToggleOpen} label="Top 10 전체 보기 · 6–10위">
            {list.slice(5).map((r) => (
              <RankRow key={r.product_id} {...itemProps(r)} />
            ))}
          </Expander>
        </LayoutGroup>
        </motion.div>
        </AnimatePresence>
        <p className="meta m-0 mt-6" data-testid="repeat-provenance">
          {list[0]?.provenance} · {list[0]?.model_version} ✓ manifest 확인 · {data.scoreNote}
        </p>
      </div>
    </section>
  );
}
