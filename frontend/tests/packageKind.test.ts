import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { packageKind } from '../src/lib/packageKind';

const products = JSON.parse(readFileSync('public/data/products.json', 'utf-8')).products as { name: string; icon: string }[];
const kindOf = (name: string) => packageKind(products.find((p) => p.name === name)!);

describe('package drawing matches the product (not just the department)', () => {
  it.each([
    ['버터', 'butter'],
    ['유기농 계란', 'eggs'],
    ['키친타월', 'towel'],
    ['제로 캡슐 커피', 'smallBox'],
    ['땅콩버터', 'jar'],
    ['우유', 'carton'],
    ['바나나', 'banana'],
    ['딸기', 'punnet'],
    ['당근', 'carrot'],
    ['냉동 감자튀김', 'fries'],
    ['감자칩', 'chipBag'],
    ['사과 주스', 'carton'],
    ['참치캔', 'can'],
    ['참치회', 'tray'],
    ['샴푸', 'pump'],
    ['고양이 사료', 'petBag'],
  ])('%s → %s', (name, kind) => {
    expect(kindOf(name)).toBe(kind);
  });

  it('every product in the catalog gets a specific drawing (no department fallback)', () => {
    expect(products.filter((p) => packageKind(p).startsWith('icon:')).map((p) => p.name)).toEqual([]);
  });
});
