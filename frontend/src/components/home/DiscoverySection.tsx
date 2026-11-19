import type { AppData, Customer, CustomerRecs, RecItem } from '../../data/types';
import { AnimatePresence, m } from 'motion/react';
import { MOTION } from '../../design/motion';
import { subjectParticle } from '../../lib/korean';
import { customerLabel, MODEL_INFO } from '../../lib/models';
import { ProductCard, RankRow } from '../ProductCard';
import { ProvenanceNote } from '../ProvenanceNote';
import { Expander } from '../ui/Expander';
import { SectionIndex } from '../ui/SectionHeader';

interface Props {
  data: AppData;
  recs: CustomerRecs;
  customer: Customer;
  open: boolean;
  onToggleOpen: () => void;
  onOpenItem: (item: RecItem, el: HTMLElement) => void;
}

/** 02 — new products bought together (M2). Same layout as 01: index column, title + Top N, one context line, meta bar, 5 cards + rows 6–10. */
export function DiscoverySection({ data, recs, customer, open, onToggleOpen, onOpenItem }: Props) {
  const disc = recs.discovery.M2_cosine;
  const P = (id: number) => data.products.get(id)!;
  const depts = new Set(disc.map((r) => P(r.product_id).department));
  const itemProps = (r: RecItem) => ({
    item: r,
    product: P(r.product_id),
    section: 'discovery' as const,
    move: { kind: 'none' as const },
    hit: false,
    isNew: false,
    onOpen: onOpenItem,
    reasonOk: !data.reasonIssues.has(r),
  });

  const who = customerLabel(customer.demo_id);
  return (
    <section id="discover" className="grid-12 border-t border-ink pb-16 pt-12" aria-labelledby="disc-title">
      <SectionIndex number="03" label="새롭게 발견" className="col-span-12 mb-3 mt-1.5 md:col-span-2 md:mb-0" />
      <div className="col-span-12 min-w-0 md:col-span-10">
        <div>
          <h2 id="disc-title" className="m-0 font-display text-section">
            <span className="text-sage-ink">{who}</span>의 새로운 발견
          </h2>
          <p className="m-0 mt-1.5 text-body text-ink-2">
            {MODEL_INFO.M2_cosine.name} <i className="font-latin text-sage">Top {disc.length}</i>
          </p>
        </div>
        <p className="m-0 mt-4 max-w-text text-sm leading-prose text-ink-2" data-testid="disc-desc">
          {who}
          {subjectParticle(who)} 아직 사 본 적 없는 상품 중, 자주 사는 상품과 함께 담기는 상품을 골랐어요.
        </p>
        <div className="mb-4 mt-6 flex min-h-[34px] flex-wrap items-end justify-between gap-x-6 gap-y-2 border-b border-line pb-3">
          <span className="text-small text-ink-2">
            이 목록 · 카테고리 <b className="font-medium text-sage-ink">{depts.size}</b>종 · 이미 산 상품 제외
          </span>
        </div>

        <AnimatePresence initial={false} mode="wait">
          <m.div key={customer.demo_id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: MOTION.fade / 1000 }}>
            <div className="grid grid-cols-2 gap-x-6 gap-y-8 md:grid-cols-3 lg:grid-cols-5 lg:gap-y-12 [&>*:first-child]:col-span-2 md:[&>*:first-child]:col-span-1">
              {disc.slice(0, 5).map((r, i) => (
                <ProductCard key={r.product_id} lead={i === 0} {...itemProps(r)} />
              ))}
            </div>
            <Expander id="disc-rest" open={open} onToggle={onToggleOpen} label={`Top ${disc.length} 전체 보기 · 6–${disc.length}위`}>
              {disc.slice(5).map((r) => (
                <RankRow key={r.product_id} {...itemProps(r)} />
              ))}
            </Expander>
          </m.div>
        </AnimatePresence>
        <ProvenanceNote provenance={disc[0]?.provenance} version={disc[0]?.model_version} testId="disc-provenance" className="mt-6" />
      </div>
    </section>
  );
}
