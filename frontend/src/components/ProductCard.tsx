import { motion } from 'motion/react';
import type { Product, RecItem } from '../data/types';
import { SOURCE_TAG } from '../lib/models';
import { moveAria, moveLabel, shortReason, type Move } from '../lib/reasons';
import { PackageGraphic } from './PackageGraphic';

export const LAYOUT_TRANSITION = {
  layout: { duration: 0.42, ease: [0.2, 0.7, 0.2, 1] as const },
  opacity: { duration: 0.36, delay: 0.16, ease: 'easeOut' as const },
  y: { duration: 0.36, delay: 0.16, ease: 'easeOut' as const },
};

interface Props {
  item: RecItem;
  product: Product;
  section: 'repeat' | 'discovery';
  move: Move;
  hit: boolean;
  isNew: boolean;
  onOpen: (item: RecItem, el: HTMLElement) => void;
  /** first card spans both columns on narrow screens -> wider 4:3 tile there */
  lead?: boolean;
  /** false when the reason failed the consistency check (4-7): the reason is not shown */
  reasonOk?: boolean;
}

export const REASON_HIDDEN = '추천 이유를 검증하지 못해 표시하지 않습니다';

const tagClass = { sage: 'text-sage-ink border-b border-current', muted: 'text-muted border-b border-current', dashed: 'text-muted border-b border-dashed border-current' };

function MoveText({ move }: { move: Move }) {
  if (move.kind === 'none') return null;
  const tone = move.kind === 'up' || move.kind === 'new' ? 'text-sage-ink' : 'text-muted';
  return (
    <span className={`min-h-[18px] text-xs ${tone}`}>
      <span aria-hidden="true">{moveLabel(move)}</span>
      <span className="sr-only">{moveAria(move)}</span>
    </span>
  );
}

/** Featured card (ranks 1–5 repeat, 1–4 discovery): image-first, Swiss-aligned text block. */
export function ProductCard({ item, product, section, move, hit, isNew, onOpen, lead = false, reasonOk = true }: Props) {
  const tag = section === 'discovery' ? { label: '처음 만나는 상품', tone: 'sage' as const } : SOURCE_TAG[item.source];
  const disc = section === 'discovery';
  return (
    <motion.button
      type="button"
      layout="position"
      layoutId={`${section}-${item.product_id}`}
      initial={isNew ? { opacity: 0, y: 12 } : false}
      animate={{ opacity: 1, y: 0 }}
      transition={LAYOUT_TRANSITION}
      onClick={(e) => onOpen(item, e.currentTarget)}
      className="group flex min-w-0 flex-col gap-3 border-0 bg-transparent p-0 text-left"
      aria-label={`${item.rank}위 ${product.name}, 이유 자세히 보기`}
    >
      <span
        className={`relative block w-full overflow-hidden transition-colors duration-[var(--t-hover)] ${
          disc ? `${lead ? 'aspect-[4/3] md:aspect-square' : 'aspect-square'} bg-tile-sage group-hover:bg-tile-sage-hover` : `${lead ? 'aspect-[4/3] md:aspect-[4/5]' : 'aspect-[4/5]'} bg-tile group-hover:bg-tile-hover`
        } ${hit ? 'outline outline-[1.5px] -outline-offset-[1.5px] outline-sage' : ''}`}
      >
        <PackageGraphic product={product} className="tile-graphic absolute left-[4%] top-[6%] h-[94%] w-[92%]" />
        <span className="absolute left-3.5 top-2.5 font-latin text-[28px] leading-none" aria-hidden="true">
          {item.rank}
        </span>
        <span className={`absolute right-3.5 top-3.5 text-[11px] leading-tight tracking-[0.02em] ${tagClass[tag.tone]}`}>{tag.label}</span>
        {hit && <span className="absolute inset-x-0 bottom-0 bg-sage px-3.5 py-2 text-xs text-paper">✓ 실제로 담았어요</span>}
      </span>
      <span className="grid gap-[3px]">
        <span className="text-[15px] font-medium leading-snug group-hover:underline group-hover:decoration-1 group-hover:underline-offset-4">{product.name}</span>
        <span className="text-xs text-muted">
          {product.department} · {product.aisle}
        </span>
        <span className="reason-clamp mt-2 border-t border-line pt-2.5 text-[13px] leading-[1.55] text-ink-2">{reasonOk ? shortReason(item.reason) : REASON_HIDDEN}</span>
        {section === 'repeat' && <MoveText move={move} />}
      </span>
    </motion.button>
  );
}

/** List row (ranks 6–10 repeat, 5–10 discovery). */
export function RankRow({ item, product, section, move, hit, isNew, onOpen, reasonOk = true }: Props) {
  const disc = section === 'discovery';
  return (
    <motion.button
      type="button"
      layout="position"
      layoutId={`${section}-${item.product_id}`}
      initial={isNew ? { opacity: 0, y: 12 } : false}
      animate={{ opacity: 1, y: 0 }}
      transition={LAYOUT_TRANSITION}
      onClick={(e) => onOpen(item, e.currentTarget)}
      aria-label={`${item.rank}위 ${product.name}, 이유 자세히 보기`}
      className={`grid w-full items-center gap-x-4 border-0 border-b border-line bg-transparent py-3 text-left transition-colors hover:bg-tile md:gap-x-6 ${
        disc
          ? 'grid-cols-[36px_56px_minmax(0,1fr)] md:grid-cols-[44px_64px_minmax(0,1fr)_minmax(0,1.6fr)]'
          : 'grid-cols-[36px_56px_minmax(0,1fr)_72px] md:grid-cols-[44px_64px_minmax(0,1fr)_minmax(0,1.5fr)_110px]'
      }`}
    >
      <span className="pl-1 font-latin text-2xl leading-none" aria-hidden="true">
        {item.rank}
      </span>
      <span className={`relative block size-14 md:size-16 ${disc ? 'bg-tile-sage' : 'bg-tile'} ${hit ? 'outline outline-[1.5px] -outline-offset-[1.5px] outline-sage' : ''}`}>
        <PackageGraphic product={product} className="absolute inset-1 size-12 md:size-14" />
      </span>
      <span className="flex min-w-0 flex-col">
        <span className="text-[15px] font-medium">
          {product.name}
          {hit && <span className="ml-1.5 text-xs font-normal text-sage-ink">✓ 실제로 담았어요</span>}
        </span>
        <span className="text-xs text-muted">
          {product.department} · {product.aisle}
        </span>
      </span>
      <span className="hidden text-[13px] text-ink-2 md:block">{reasonOk ? shortReason(item.reason) : REASON_HIDDEN}</span>
      {!disc && (
        <span className="pr-1 text-right">
          <MoveText move={move} />
        </span>
      )}
    </motion.button>
  );
}
