import type { Product } from '../data/types';

/**
 * Which drawing a product gets. Chosen from the product name (most specific rule first),
 * so eggs look like eggs and a kitchen towel looks like a roll — not just a department silhouette.
 * Falls back to the department icon for names no rule covers.
 */
export type PackageKind =
  // containers (printed label)
  | 'carton' | 'bottle' | 'tallBottle' | 'squeeze' | 'jar' | 'cup' | 'cereal' | 'smallBox' | 'coffeeBag' | 'chipBag'
  | 'grainBag' | 'noodleBox' | 'ramen' | 'pouch' | 'can' | 'rectCan' | 'tofu' | 'pizza' | 'frozenBag' | 'chocoBar'
  | 'pump' | 'jug' | 'towel' | 'tissue' | 'diaper' | 'wipes' | 'petBag' | 'shaker' | 'butter' | 'eggs' | 'punnet'
  // loose items (hanging tag)
  | 'orbs' | 'banana' | 'grapes' | 'carrot' | 'leek' | 'garlic' | 'broccoli' | 'mushroom' | 'gourd' | 'leafy' | 'lettuce'
  | 'wedge' | 'slices' | 'loaf' | 'baguette' | 'croissant' | 'bagel' | 'muffin' | 'donut' | 'cookie' | 'cake'
  | 'popsicle' | 'fries' | 'tray' | 'bacon' | 'ham' | 'fish' | 'riceTray' | 'banchan' | 'energyBar' | 'sponge'
  | 'toothpaste' | 'toothbrush'
  // department fallbacks (the original silhouettes)
  | `icon:${string}`;

const RULES: [RegExp, PackageKind][] = [
  // spreads before butter / dairy
  [/땅콩버터|잼|꿀|누텔라/, 'jar'],
  [/메이플 시럽/, 'tallBottle'],
  [/계란/, 'eggs'],
  [/버터/, 'butter'],
  [/파마산/, 'wedge'],
  [/모차렐라/, 'orbs'],
  [/슬라이스 치즈/, 'slices'],
  [/요거트/, 'cup'],
  [/우유|두유|생크림|주스/, 'carton'],
  [/원두 커피/, 'coffeeBag'],
  [/캡슐 커피|녹차|크래커|지퍼백/, 'smallBox'],
  [/생수|사이다|콜라|이온음료|탄산수|콤부차/, 'bottle'],
  [/그래놀라|뮤즐리|오트밀|시리얼|콘플레이크/, 'cereal'],
  // bakery
  [/바게트/, 'baguette'],
  [/크루아상/, 'croissant'],
  [/베이글/, 'bagel'],
  [/식빵/, 'loaf'],
  [/모닝빵|스콘/, 'orbs'],
  [/머핀/, 'muffin'],
  [/도넛/, 'donut'],
  [/쿠키/, 'cookie'],
  [/케이크/, 'cake'],
  // frozen
  [/아이스바/, 'popsicle'],
  [/아이스크림|셔벗/, 'cup'],
  [/피자/, 'pizza'],
  [/감자튀김/, 'fries'],
  [/만두|볶음밥|치킨너겟|냉동 망고|베리믹스/, 'frozenBag'],
  // snacks (before produce: 감자칩, 쌀과자)
  [/감자칩|나초|쌀과자|팝콘|프레첼/, 'chipBag'],
  [/초콜릿/, 'chocoBar'],
  [/에너지바/, 'energyBar'],
  [/믹스 너트|아몬드|건크랜베리|유아 과자|강아지 간식|즉석 카레/, 'pouch'],
  // canned / ready meals (before 참치회, 토마토)
  [/참치캔|옥수수캔|병아리콩캔|토마토캔/, 'can'],
  [/스팸/, 'rectCan'],
  [/즉석밥/, 'riceTray'],
  [/두부/, 'tofu'],
  [/반찬/, 'banchan'],
  [/김치|파스타소스|고추장|카레 분말|이유식/, 'jar'],
  [/컵수프/, 'cup'],
  // sauces & pantry
  [/간장|올리브유|굴소스|드레싱/, 'tallBottle'],
  [/케첩|마요네즈/, 'squeeze'],
  [/소금/, 'shaker'],
  [/설탕|밀가루|백미|현미|귀리|잡곡/, 'grainBag'],
  [/라면/, 'ramen'],
  [/스파게티면|펜네|소면|우동면|쌀국수면/, 'noodleBox'],
  // produce
  [/바나나/, 'banana'],
  [/포도/, 'grapes'],
  [/딸기|블루베리|방울토마토/, 'punnet'],
  [/사과|복숭아|오렌지|레몬|키위|아보카도|감자|양파|생강/, 'orbs'],
  [/당근/, 'carrot'],
  [/대파/, 'leek'],
  [/마늘/, 'garlic'],
  [/브로콜리/, 'broccoli'],
  [/버섯/, 'mushroom'],
  [/오이|애호박/, 'gourd'],
  [/시금치/, 'leafy'],
  [/양상추/, 'lettuce'],
  // meat & fish
  [/고등어/, 'fish'],
  [/베이컨/, 'bacon'],
  [/햄/, 'ham'],
  [/연어|참치회|새우|오징어|소고기|돼지고기|닭가슴살/, 'tray'],
  // household & baby / pet
  [/주방세제|샴푸|바디워시|로션/, 'pump'],
  [/세탁세제|섬유유연제/, 'jug'],
  [/키친타월/, 'towel'],
  [/화장지/, 'tissue'],
  [/수세미/, 'sponge'],
  [/치약/, 'toothpaste'],
  [/칫솔/, 'toothbrush'],
  [/물티슈/, 'wipes'],
  [/기저귀|배변패드/, 'diaper'],
  [/사료|고양이 모래/, 'petBag'],
];

export function packageKind(p: Pick<Product, 'name' | 'icon'>): PackageKind {
  for (const [re, kind] of RULES) if (re.test(p.name)) return kind;
  return `icon:${p.icon}`;
}

/** Natural colours for loose produce / foods (muted to sit on the beige tiles). [main, shade] */
const FOOD: [RegExp, [string, string]][] = [
  [/사과/, ['#B65A4B', '#9C4A3D']],
  [/복숭아/, ['#E4AA8E', '#D39277']],
  [/오렌지/, ['#D98E4C', '#C47A3B']],
  [/레몬/, ['#E1C766', '#CBB052']],
  [/키위/, ['#8F7A57', '#796646']],
  [/아보카도/, ['#56633F', '#45512F']],
  [/감자/, ['#BFA078', '#A88A63']],
  [/양파/, ['#C99868', '#B3825A']],
  [/생강/, ['#CFAE7E', '#B99868']],
  [/모차렐라/, ['#F4EFE4', '#E2DACB']],
  [/모닝빵|스콘/, ['#D7AE78', '#C39862']],
  [/딸기/, ['#C0544A', '#A8443B']],
  [/블루베리/, ['#4F5A7C', '#3F4966']],
  [/방울토마토/, ['#C65E4A', '#AE4D3B']],
  [/연어/, ['#E39270', '#CF7D5C']],
  [/참치회/, ['#B44A4C', '#9C3B3D']],
  [/새우/, ['#E59A78', '#D08262']],
  [/오징어/, ['#EBDCCF', '#D8C6B6']],
  [/소고기/, ['#A65A4E', '#8E4A40']],
  [/돼지고기/, ['#D49A8A', '#C08474']],
  [/닭가슴살/, ['#E6BFA9', '#D3A98F']],
  [/오이/, ['#56703F', '#465D33']],
  [/애호박/, ['#A9BC7C', '#93A668']],
];
export function foodColors(name: string): [string, string] | null {
  for (const [re, c] of FOOD) if (re.test(name)) return c;
  return null;
}
