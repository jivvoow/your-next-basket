import type { AppData, Customer, RecItem } from '../../data/types';
import { AnimatePresence, motion } from 'motion/react';
import { MOTION } from '../../design/motion';
import { subjectParticle } from '../../lib/korean';
import { customerLabel, MODEL_INFO } from '../../lib/models';
import { ProductCard, RankRow } from '../ProductCard';
import { Expander } from '../ui/Expander';
import { SectionIndex } from '../ui/SectionHeader';

interface Props {
  data: AppData;
  customer: Customer;
  open: boolean;
  onToggleOpen: () => void;
  onOpenItem: (item: RecItem, el: HTMLElement) => void;
}

/** 02 — new products bought together (M2): 4 cards + rows 5–10. */
export function DiscoverySection({ data, customer, open, onToggleOpen, onOpenItem }: Props) {
  const disc = data.recs[customer.demo_id]!.discovery.M2_cosine;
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

  return (
    <section id="discover" className="grid-12 border-t border-ink pb-16 pt-12" aria-labelledby="disc-title">
      <div className="col-span-12 mb-8 flex flex-col gap-4 lg:col-span-3 lg:mb-0">
        <SectionIndex number="02" label="새롭게 발견" className="mt-1.5" />
        <h2 id="disc-title" className="m-0 font-display text-section">
          {MODEL_INFO.M2_cosine.name}
        </h2>
        <p className="m-0 text-sm leading-[1.75] text-ink-2" data-testid="disc-desc">
          {customerLabel(customer.demo_id)}
          {subjectParticle(customerLabel(customer.demo_id))} 아직 사 본 적 없는 상품 중, 자주 사는 상품과 함께 담기는 상품을 골랐습니다.
        </p>
        <p className="m-0 border-t border-line pt-3 text-small text-ink-2">
          이 목록 · 카테고리 <b className="font-medium">{depts.size}</b>종 · 이미 산 상품 제외
        </p>
      </div>
      <AnimatePresence initial={false} mode="wait">
      <motion.div key={customer.demo_id} className="col-span-12 min-w-0 lg:col-span-9" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: MOTION.fade / 1000 }}>
        <div className="grid grid-cols-2 gap-x-6 gap-y-8 lg:grid-cols-4 [&>*:first-child]:col-span-2 md:[&>*:first-child]:col-span-1">
          {disc.slice(0, 4).map((r, i) => (
            <ProductCard key={r.product_id} lead={i === 0} {...itemProps(r)} />
          ))}
        </div>
        <Expander id="disc-rest" open={open} onToggle={onToggleOpen} label={`전체 보기 · 5–${disc.length}위`}>
          {disc.slice(4).map((r) => (
            <RankRow key={r.product_id} {...itemProps(r)} />
          ))}
        </Expander>
        <p className="meta m-0 mt-6">
          {disc[0]?.provenance} · {disc[0]?.model_version} ✓ manifest 확인 · {MODEL_INFO.M2_cosine.code}
        </p>
      </motion.div>
      </AnimatePresence>
    </section>
  );
}
