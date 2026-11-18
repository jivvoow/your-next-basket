import type { Product } from '../data/types';

/** Example baskets (D-022 ④). Defined by catalog names; every name must exist (tested). */
export const PRESETS: { key: string; label: string; names: string[] }[] = [
  { key: 'pasta', label: '파스타 재료', names: ['스파게티면', '토마토 파스타소스'] },
  { key: 'breakfast', label: '아침 식사', names: ['식빵', '계란'] },
  { key: 'cleaning', label: '주방 청소', names: ['주방세제'] },
];

export function resolvePreset(names: string[], products: Map<number, Product>): number[] {
  const byName = new Map([...products.values()].map((p) => [p.name, p.product_id]));
  return names.map((n) => byName.get(n)).filter((x): x is number => x !== undefined);
}

const norm = (s: string) => s.replace(/\s+/g, '').toLowerCase();

/** Name / aisle / department contains the query (spaces ignored), optional department filter,
 *  most popular first (popularity_rank ascending, then product_id). */
export function searchProducts(products: Map<number, Product>, query: string, departmentId: number | null): Product[] {
  const q = norm(query);
  return [...products.values()]
    .filter((p) => departmentId === null || p.department_id === departmentId)
    .filter((p) => !q || norm(p.name).includes(q) || norm(p.aisle).includes(q) || norm(p.department).includes(q))
    .sort((a, b) => a.popularity_rank - b.popularity_rank || a.product_id - b.product_id);
}

/** Basket <-> URL (?b=238,261): keeps order of addition, drops unknown ids and duplicates. */
export function parseBasketParam(value: string | null, products: Map<number, Product>): number[] {
  if (!value) return [];
  const out: number[] = [];
  for (const part of value.split(',')) {
    const id = Number(part);
    if (out.length < MAX_BASKET && Number.isInteger(id) && products.has(id) && !out.includes(id)) out.push(id);
  }
  return out;
}

export const MAX_BASKET = 30;
