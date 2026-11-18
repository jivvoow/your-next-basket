// Minimal package still-life (docs/design-system.md §7): a drawing chosen per product (lib/packageKind)
// + a printed label or hanging tag with the product name. Representation only — not the real product's appearance.
import type { ReactNode } from 'react';
import type { Product } from '../data/types';
import { foodColors, packageKind, type PackageKind } from '../lib/packageKind';

type Tone = { body: string; side: string; cap: string; label: string; text: string };
const TONE: Record<'ink' | 'paper' | 'oat' | 'sage' | 'clay', Tone> = {
  ink: { body: '#2B2A27', side: '#1C1B19', cap: '#1C1B19', label: '#F3EEE4', text: '#1F1E1C' },
  paper: { body: '#FBF9F5', side: '#E3DCCF', cap: '#2B2A27', label: '#2B2A27', text: '#F3EEE4' },
  oat: { body: '#E0D3BE', side: '#CDBEA6', cap: '#2B2A27', label: '#FBF9F5', text: '#1F1E1C' },
  sage: { body: '#A9BBA6', side: '#93A790', cap: '#2B2A27', label: '#FBF9F5', text: '#1F1E1C' },
  clay: { body: '#D3BBA8', side: '#BFA38E', cap: '#2B2A27', label: '#FBF9F5', text: '#1F1E1C' },
};
const ICON_TONES: Record<string, [keyof typeof TONE, keyof typeof TONE]> = {
  beverage: ['ink', 'sage'], dairy: ['paper', 'oat'], household: ['paper', 'sage'], frozen: ['paper', 'ink'],
  breakfast: ['oat', 'clay'], bakery: ['oat', 'clay'], grain: ['oat', 'paper'], baby_pet: ['sage', 'oat'],
  snack: ['clay', 'ink'], canned: ['ink', 'clay'], sauce: ['clay', 'ink'], meat: ['paper', 'oat'],
  fruit: ['sage', 'clay'], vegetable: ['sage', 'oat'],
};
const HL = 'url(#ynb-hl)';
const ORB = 'url(#ynb-orb)';

type Box = { x: number; y: number; w: number; h: number };
type Shape = { body: ReactNode; L: Box; tag?: boolean };

/** Shared gradients/filters — mounted once by the layout. */
export function SvgDefs() {
  return (
    <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="ynb-hl" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor="#fff" stopOpacity=".30" />
          <stop offset=".28" stopColor="#fff" stopOpacity=".07" />
          <stop offset=".62" stopColor="#000" stopOpacity="0" />
          <stop offset="1" stopColor="#000" stopOpacity=".12" />
        </linearGradient>
        <radialGradient id="ynb-orb" cx=".34" cy=".3" r=".85">
          <stop offset="0" stopColor="#fff" stopOpacity=".42" />
          <stop offset=".55" stopColor="#fff" stopOpacity="0" />
          <stop offset="1" stopColor="#000" stopOpacity=".16" />
        </radialGradient>
        <filter id="ynb-soft" x="-50%" y="-200%" width="200%" height="500%">
          <feGaussianBlur stdDeviation="7" />
        </filter>
      </defs>
    </svg>
  );
}

export function labelLines(name: string): string[] {
  const out: string[] = [];
  let cur = '';
  for (const w of name.split(' ')) {
    if (!cur) cur = w;
    else if ((cur + ' ' + w).length <= 7) cur += ' ' + w;
    else {
      out.push(cur);
      cur = w;
    }
  }
  if (cur) out.push(cur);
  if (out.length > 2) return [out[0]!, out.slice(1).join(' ').slice(0, 7) + '…'];
  return out.map((l) => (l.length > 8 ? l.slice(0, 7) + '…' : l));
}

const TAG: Box = { x: 146, y: 110, w: 74, h: 46 };
const WHITE = '#FBF9F5';
const orb = (cx: number, cy: number, r: number, f: string) => (
  <>
    <circle cx={cx} cy={cy} r={r} fill={f} />
    <circle cx={cx} cy={cy} r={r} fill={ORB} />
  </>
);
/** Front + top + side of a box; front at (x, y, w, h). */
const box = (x: number, y: number, w: number, h: number, B: string, S: string, d = 20) => (
  <>
    <path d={`M${x + w} ${y} L${x + w + d} ${y - 12} V${y + h - 12} L${x + w} ${y + h} Z`} fill={S} />
    <path d={`M${x} ${y} L${x + d} ${y - 12} H${x + w + d} L${x + w} ${y} Z`} fill={S} />
    <rect x={x} y={y} width={w} height={h} fill={B} />
    <rect x={x} y={y} width={w} height={h} fill={HL} />
  </>
);
const tagged = (body: ReactNode): Shape => ({ body, L: TAG, tag: true });
const STRAW = [78, 104, 130, 156, 91, 117, 143];

function kindShape(kind: PackageKind, t: Tone, name: string): Shape {
  const { body: B, side: S, cap: C } = t;
  const [F, FS] = foodColors(name) ?? ['#D3BBA8', '#BFA38E'];
  switch (kind) {
    case 'carton':
      return iconShape('dairy', t);
    case 'bottle':
      return iconShape('beverage', t);
    case 'cereal':
      return iconShape('breakfast', t);
    case 'chipBag':
    case 'frozenBag':
      return iconShape('snack', t);
    case 'grainBag': {
      // tied sack (rice, flour, sugar)
      const d = 'M72 124 Q60 200 62 260 Q62 268 70 268 H170 Q178 268 178 260 Q180 200 168 124 Z';
      return { body: <><path d="M86 126 L94 92 Q120 84 146 92 L154 126 Z" fill={S} /><path d={d} fill={B} /><path d={d} fill={HL} /><rect x="90" y="112" width="60" height="9" rx="4" fill={C} /></>, L: { x: 80, y: 156, w: 80, h: 86 } };
    }
    case 'can':
      return iconShape('canned', t);
    case 'diaper':
      return iconShape('baby_pet', t);
    case 'pump':
      return iconShape('household', t);
    case 'tallBottle': {
      const d = 'M92 140 Q92 120 108 112 V64 H132 V112 Q148 120 148 140 V262 Q148 268 142 268 H98 Q92 268 92 262 Z';
      return { body: <><path d={d} fill={B} /><rect x="105" y="48" width="30" height="18" rx="2" fill={C} /><path d={d} fill={HL} /></>, L: { x: 92, y: 160, w: 56, h: 72 } };
    }
    case 'squeeze':
      return { body: <><rect x="84" y="112" width="72" height="156" rx="24" fill={B} /><rect x="84" y="112" width="72" height="156" rx="24" fill={HL} /><path d="M100 116 L110 86 H130 L140 116 Z" fill={C} /><rect x="116" y="72" width="8" height="16" fill={C} /></>, L: { x: 88, y: 152, w: 64, h: 76 } };
    case 'jar':
      return { body: <><rect x="78" y="126" width="84" height="142" rx="10" fill={B} /><rect x="78" y="126" width="84" height="142" rx="10" fill={HL} /><rect x="82" y="104" width="76" height="26" rx="3" fill={C} /><path d="M82 112 H158 M82 120 H158" stroke="#fff" strokeOpacity=".14" /></>, L: { x: 84, y: 156, w: 72, h: 78 } };
    case 'cup':
      return { body: <><path d="M70 150 H170 L160 268 H80 Z" fill={B} /><path d="M70 150 H170 L160 268 H80 Z" fill={HL} /><rect x="64" y="138" width="112" height="14" rx="3" fill={S} /></>, L: { x: 84, y: 170, w: 72, h: 70 } };
    case 'smallBox':
      return { body: box(62, 132, 116, 136, B, S), L: { x: 72, y: 160, w: 96, h: 82 } };
    case 'noodleBox':
      return { body: <>{box(88, 66, 64, 202, B, S, 16)}<rect x="98" y="232" width="44" height="24" rx="2" fill="#E7D9B4" /><path d="M102 236 V252 M108 236 V252 M114 236 V252 M120 236 V252 M126 236 V252 M132 236 V252 M138 236 V252" stroke="#CDB98C" /></>, L: { x: 92, y: 120, w: 56, h: 90 } };
    case 'pizza':
      return { body: box(40, 222, 150, 46, B, S, 28), L: { x: 70, y: 228, w: 90, h: 34 } };
    case 'coffeeBag':
      return { body: <><path d="M78 98 H162 L160 268 H80 Z" fill={B} /><path d="M78 98 H162 L160 268 H80 Z" fill={HL} /><path d="M78 98 L86 80 H154 L162 98 Z" fill={S} /><circle cx="120" cy="118" r="5" fill={S} /></>, L: { x: 86, y: 146, w: 68, h: 82 } };
    case 'ramen': {
      const crimp = 'M52 150 ' + 'l6 -8 l6 8 '.repeat(11) + 'l4 0 V160 H52 Z';
      return { body: <><path d="M52 150 H188 L184 268 H56 Z" fill={B} /><path d="M52 150 H188 L184 268 H56 Z" fill={HL} /><path d={crimp} fill={S} /></>, L: { x: 76, y: 176, w: 88, h: 74 } };
    }
    case 'pouch': {
      const d = 'M78 112 H162 V256 Q162 268 150 268 H90 Q78 268 78 256 Z';
      return { body: <><path d={d} fill={B} /><path d={d} fill={HL} /><path d="M78 112 H162 V120 H78 Z" fill={S} /><path d="M78 128 H162" stroke={S} strokeWidth="3" /></>, L: { x: 86, y: 144, w: 68, h: 84 } };
    }
    case 'rectCan':
      return { body: <><rect x="64" y="168" width="112" height="100" rx="10" fill={B} /><rect x="64" y="168" width="112" height="100" rx="10" fill={HL} /><rect x="64" y="168" width="112" height="12" rx="5" fill={S} /><circle cx="168" cy="162" r="7" fill="none" stroke={S} strokeWidth="2" /></>, L: { x: 74, y: 188, w: 92, h: 66 } };
    case 'tofu':
      return { body: <><rect x="58" y="196" width="124" height="72" rx="6" fill="#E9ECE6" /><rect x="68" y="206" width="104" height="56" rx="3" fill="#F7F2E7" /><rect x="58" y="190" width="124" height="10" rx="3" fill={S} /></>, L: { x: 84, y: 212, w: 72, h: 44 } };
    case 'chocoBar':
      return { body: <><rect x="82" y="96" width="76" height="172" fill={B} /><rect x="82" y="96" width="76" height="172" fill={HL} /><path d="M82 96 H158 V122 L82 132 Z" fill="#CFC9BD" /></>, L: { x: 88, y: 150, w: 64, h: 82 } };
    case 'jug': {
      const d = 'M70 118 H150 Q170 118 170 140 V262 Q170 268 164 268 H76 Q70 268 70 262 Z';
      return { body: <><path d="M150 132 Q190 134 188 172 Q186 200 162 202" fill="none" stroke={S} strokeWidth="12" /><path d={d} fill={B} /><path d={d} fill={HL} /><rect x="84" y="98" width="34" height="22" rx="2" fill={C} /></>, L: { x: 78, y: 156, w: 80, h: 82 } };
    }
    case 'towel':
      return {
        body: <>{[62, 122].map((x) => <g key={x}><rect x={x} y="96" width="56" height="172" rx="4" fill={WHITE} /><rect x={x} y="96" width="56" height="172" rx="4" fill={HL} /><ellipse cx={x + 28} cy="96" rx="28" ry="7" fill="#ECE6DB" /><ellipse cx={x + 28} cy="96" rx="9" ry="3" fill="#C9BBA4" /></g>)}</>,
        L: { x: 72, y: 156, w: 96, h: 64 },
      };
    case 'tissue':
      return {
        body: <>{[0, 1].map((r) => [60, 102, 144].map((x) => <g key={`${r}-${x}`}><rect x={x} y={170 + r * 50} width="38" height="48" rx="4" fill={WHITE} /><ellipse cx={x + 19} cy={170 + r * 50} rx="19" ry="5" fill="#ECE6DB" /><ellipse cx={x + 19} cy={170 + r * 50} rx="6" ry="2" fill="#C9BBA4" /></g>))}<rect x="58" y="166" width="126" height="102" fill={HL} /></>,
        L: { x: 74, y: 196, w: 94, h: 46 },
      };
    case 'wipes':
      return { body: <><rect x="50" y="168" width="140" height="100" rx="22" fill={B} /><rect x="50" y="168" width="140" height="100" rx="22" fill={HL} /><rect x="92" y="176" width="56" height="20" rx="8" fill={C} /></>, L: { x: 74, y: 202, w: 92, h: 54 } };
    case 'petBag':
      return { body: <><path d="M54 92 H186 L182 268 H58 Z" fill={B} /><path d="M54 92 H186 L182 268 H58 Z" fill={HL} /><rect x="54" y="92" width="132" height="18" fill={S} /></>, L: { x: 72, y: 138, w: 96, h: 96 } };
    case 'shaker':
      return { body: <><rect x="90" y="142" width="60" height="126" rx="10" fill={B} /><rect x="90" y="142" width="60" height="126" rx="10" fill={HL} /><path d="M90 152 Q90 120 120 120 Q150 120 150 152 Z" fill={C} /></>, L: { x: 94, y: 176, w: 52, h: 66 } };
    case 'butter':
      return { body: box(54, 186, 132, 82, '#F3E3AE', '#E2CD8E', 22), L: { x: 66, y: 198, w: 108, h: 58 } };
    case 'eggs':
      return {
        body: <>{[74, 102, 130, 158].map((x) => <g key={x}><ellipse cx={x + 4} cy="198" rx="13" ry="17" fill="#EFE3CF" /><ellipse cx={x + 4} cy="198" rx="13" ry="17" fill={ORB} /></g>)}<path d="M50 206 H190 L182 268 H58 Z" fill="#D9CDB8" /><path d="M50 206 H190 L182 268 H58 Z" fill={HL} /></>,
        L: { x: 74, y: 216, w: 92, h: 44 },
      };
    case 'punnet':
      return {
        body: (
          <>
            {STRAW.map((x, i) => <g key={i}>{orb(x + 3, i < 4 ? 196 : 180, 15, i % 2 ? FS : F)}</g>)}
            {name.includes('딸기') && STRAW.map((x, i) => <path key={`t${i}`} d={`M${x - 3} ${i < 4 ? 182 : 166} l6 -6 l6 6`} stroke="#5E7A4E" strokeWidth="3" fill="none" />)}
            <path d="M58 200 H182 L174 268 H66 Z" fill="#E9E6DF" fillOpacity=".92" />
            <path d="M58 200 H182 L174 268 H66 Z" fill={HL} />
          </>
        ),
        L: { x: 78, y: 212, w: 84, h: 46 },
      };
    // loose items with a hanging tag
    case 'orbs':
      return tagged(<>{orb(150, 232, 34, FS)}{orb(92, 230, 38, F)}{orb(124, 196, 34, F)}{name.includes('양파') ? <path d="M124 162 q-2 -12 6 -18" stroke={FS} strokeWidth="4" fill="none" /> : <path d="M124 162 q2 -8 8 -11" stroke="#2B2A27" strokeWidth="2" fill="none" />}</>);
    case 'banana':
      return tagged(<>{[0, 14, 28].map((dy, i) => <path key={i} d={`M58 ${196 + dy} Q120 ${262 + dy * 0.3} 190 ${190 + dy} Q184 ${224 + dy} 120 ${236 + dy * 0.6} Q76 ${232 + dy * 0.6} 58 ${196 + dy} Z`} fill={i === 1 ? '#D6BB55' : '#E3CA6A'} />)}<rect x="184" y="182" width="12" height="16" rx="2" fill="#6B5A3C" /></>);
    case 'grapes':
      return tagged(<>{[[96, 120, 144], [84, 108, 132, 156], [96, 120, 144], [108, 132], [120]].flatMap((r, ri) => r.map((x) => <g key={`${ri}-${x}`}>{orb(x, 156 + ri * 24, 15, ri % 2 ? '#5E4E6E' : '#6E5C80')}</g>))}<path d="M120 140 V124 q8 -6 16 -2" stroke="#5E5040" strokeWidth="3" fill="none" /></>);
    case 'carrot':
      return tagged(<>{[-30, 0, 30].map((dx) => <g key={dx} transform={`rotate(${dx / 3} ${120 + dx} 268)`}><path d={`M${108 + dx} 150 H${132 + dx} L${120 + dx} 268 Z`} fill="#D2864A" /><path d={`M${112 + dx} 150 l-6 -30 M${120 + dx} 150 V114 M${128 + dx} 150 l6 -30`} stroke="#6E8A55" strokeWidth="4" /></g>)}</>);
    case 'leek':
      return tagged(<>{[96, 116, 136].map((x, i) => <g key={x}><rect x={x} y={66 + i * 6} width="14" height={202 - i * 6} rx="7" fill="#EFEBDD" /><rect x={x} y={66 + i * 6} width="14" height="96" rx="7" fill="#6E8A55" /></g>)}</>);
    case 'garlic': {
      const bulb = (cx: number, k: number) => <path d={`M${cx} ${170 + k} Q${cx + 30} ${198 + k} ${cx + 32} 232 Q${cx + 32} 266 ${cx} 266 Q${cx - 32} 266 ${cx - 32} 232 Q${cx - 30} ${198 + k} ${cx} ${170 + k} Z`} fill="#F1ECE1" stroke="#D9D1C1" />;
      return tagged(<>{bulb(150, 14)}{bulb(100, 0)}<path d="M100 186 Q90 226 100 264 M100 186 Q110 226 100 264" stroke="#D9D1C1" fill="none" /></>);
    }
    case 'broccoli':
      return tagged(<><path d="M108 268 L112 206 H128 L132 268 Z" fill="#A9BC7C" />{[[96, 196, 26], [144, 196, 26], [120, 176, 30], [104, 172, 20], [138, 170, 20]].map(([x, y, r], i) => <g key={i}>{orb(x!, y!, r!, i % 2 ? '#4E6B3E' : '#5C7A49')}</g>)}</>);
    case 'mushroom':
      return tagged(<>{([[92, 1], [148, 0.8]] as const).map(([x, k]) => <g key={x} transform={`translate(${x} 268) scale(${k}) translate(${-x} -268)`}><rect x={x - 12} y="210" width="24" height="58" rx="8" fill="#EFE7D8" /><path d={`M${x - 40} 214 Q${x - 40} 168 ${x} 168 Q${x + 40} 168 ${x + 40} 214 Z`} fill="#A07B5C" /><path d={`M${x - 40} 214 Q${x - 40} 168 ${x} 168 Q${x + 40} 168 ${x + 40} 214 Z`} fill={ORB} /></g>)}</>);
    case 'gourd':
      return tagged(<>{[0, 1].map((i) => <g key={i} transform={`rotate(${i ? -12 : -22} 120 240)`}><rect x="40" y={214 + i * 22} width="160" height="34" rx="17" fill={i ? FS : F} /><rect x="40" y={214 + i * 22} width="160" height="34" rx="17" fill={HL} /></g>)}</>);
    case 'leafy':
      return iconShape('vegetable', TONE.sage);
    case 'lettuce':
      return tagged(<>{orb(120, 214, 54, '#B7C98F')}<path d="M120 164 Q100 214 120 266 M96 176 Q86 220 100 262 M144 176 Q154 220 140 262" stroke="#93A86C" strokeWidth="2" fill="none" /></>);
    case 'wedge':
      return tagged(<><path d="M50 268 V214 L190 186 V268 Z" fill="#EBD48E" /><path d="M50 214 L76 200 L212 172 L190 186 Z" fill="#F3E0A4" /><path d="M190 186 L212 172 V254 L190 268 Z" fill="#D6BD72" /><circle cx="96" cy="242" r="8" fill="#D6BD72" /><circle cx="140" cy="228" r="6" fill="#D6BD72" /><circle cx="160" cy="252" r="5" fill="#D6BD72" /></>);
    case 'slices':
      return tagged(<>{[0, 1, 2].map((i) => <rect key={i} x={62 + i * 10} y={150 + i * 12} width="106" height="106" fill={i === 2 ? '#F0D78C' : '#E8CC7A'} stroke="#D6BD72" />)}</>);
    case 'loaf':
      return tagged(<><path d="M58 268 V176 Q58 140 90 140 H150 Q182 140 182 176 V268 Z" fill="#D9B07A" /><path d="M66 268 V182 Q66 152 92 152 H148 Q174 152 174 182 V268 Z" fill="#F2E3C6" /><path d="M58 268 V176 Q58 140 90 140 H150 Q182 140 182 176 V268 Z" fill={HL} /></>);
    case 'baguette':
      return tagged(<>{[0, 1].map((i) => <g key={i} transform={`rotate(${i ? -12 : -24} 120 240)`}><rect x="30" y={208 + i * 26} width="180" height="34" rx="17" fill={i ? '#C99A62' : '#D7AE78'} /><path d={`M70 ${216 + i * 26} l16 18 M106 ${216 + i * 26} l16 18 M142 ${216 + i * 26} l16 18`} stroke="#B98953" strokeWidth="3" /></g>)}</>);
    case 'croissant':
      return tagged(<><path d="M44 246 Q56 186 120 178 Q184 186 196 246 Q174 228 152 232 Q120 214 88 232 Q66 228 44 246 Z" fill="#D7A465" /><path d="M88 232 Q96 196 120 188 Q144 196 152 232 M66 236 Q76 206 96 196 M174 236 Q164 206 144 196" stroke="#B9853F" strokeWidth="2.5" fill="none" /></>);
    case 'bagel':
      return tagged(<><circle cx="120" cy="218" r="31" fill="none" stroke="#C99A62" strokeWidth="34" /><circle cx="120" cy="218" r="31" fill="none" stroke="#fff" strokeOpacity=".14" strokeWidth="10" /></>);
    case 'donut':
      return tagged(<><circle cx="120" cy="218" r="31" fill="none" stroke="#D7AE78" strokeWidth="34" /><circle cx="120" cy="214" r="30" fill="none" stroke="#C98B86" strokeWidth="24" />{[[96, 196], [140, 192], [150, 222], [92, 232], [124, 186]].map(([x, y], i) => <rect key={i} x={x} y={y} width="8" height="3" rx="1.5" fill={i % 2 ? WHITE : '#6E8A55'} transform={`rotate(${i * 40} ${x} ${y})`} />)}</>);
    case 'muffin':
      return tagged(<><path d="M84 206 H156 L148 268 H92 Z" fill="#E4D6BE" /><path d="M96 206 L100 268 M108 206 L110 268 M120 206 V268 M132 206 L130 268 M144 206 L140 268" stroke="#CDBEA6" /><path d="M74 212 Q74 160 120 160 Q166 160 166 212 Z" fill="#8E6A4E" /><path d="M74 212 Q74 160 120 160 Q166 160 166 212 Z" fill={ORB} /></>);
    case 'cookie':
      return tagged(<>{[0, 1, 2].map((i) => <g key={i}><ellipse cx="120" cy={252 - i * 18} rx="56" ry="13" fill={i % 2 ? '#C99A62' : '#D7AE78'} />{[-28, 0, 26].map((dx) => <circle key={dx} cx={120 + dx} cy={250 - i * 18} r="3" fill="#6B4E3D" />)}</g>)}</>);
    case 'cake':
      return tagged(<><path d="M60 268 V204 L184 230 V268 Z" fill="#E8D2B0" /><path d="M60 236 L184 252" stroke="#F7EEE0" strokeWidth="8" /><path d="M60 204 L100 188 L198 222 L184 230 Z" fill="#F7EEE0" /><path d="M184 230 L198 222 V260 L184 268 Z" fill="#D6BE98" />{orb(112, 192, 10, '#C0544A')}</>);
    case 'popsicle':
      return tagged(<><rect x="114" y="226" width="12" height="42" rx="3" fill="#D9C3A0" /><rect x="94" y="108" width="52" height="128" rx="26" fill={B} /><rect x="94" y="108" width="52" height="128" rx="26" fill={HL} /></>);
    case 'fries':
      return tagged(<>{[90, 100, 110, 120, 130, 140].map((x, i) => <rect key={x} x={x} y={140 + (i % 3) * 10} width="9" height="70" fill="#E3C46E" transform={`rotate(${(i - 2.5) * 4} ${x} 210)`} />)}<path d="M84 180 H156 L146 268 H94 Z" fill="#B65A4B" /><path d="M84 180 H156 L146 268 H94 Z" fill={HL} /></>);
    case 'tray':
      return tagged(<><rect x="44" y="196" width="152" height="72" rx="10" fill={WHITE} /><ellipse cx="120" cy="226" rx="60" ry="22" fill={F} /><ellipse cx="120" cy="226" rx="60" ry="22" fill={ORB} />{/연어|참치회/.test(name) && <path d="M76 218 Q120 206 164 218 M70 232 Q120 220 170 232" stroke={WHITE} strokeOpacity=".7" strokeWidth="3" fill="none" />}<rect x="44" y="196" width="152" height="72" rx="10" fill={HL} /></>);
    case 'bacon':
      return tagged(<><rect x="44" y="196" width="152" height="72" rx="10" fill={WHITE} />{[0, 1, 2].map((i) => <g key={i}><path d={`M58 ${214 + i * 16} q20 -8 40 0 t40 0 t40 0`} stroke={i % 2 ? '#C9776A' : '#B5594C'} strokeWidth="11" fill="none" /><path d={`M58 ${214 + i * 16} q20 -8 40 0 t40 0 t40 0`} stroke="#F2D9CC" strokeWidth="3" fill="none" /></g>)}</>);
    case 'ham':
      return tagged(<><rect x="54" y="190" width="124" height="78" rx="39" fill="#D9958A" /><ellipse cx="170" cy="229" rx="20" ry="39" fill="#E8B3A8" /><rect x="54" y="190" width="124" height="78" rx="39" fill={HL} /><path d="M90 192 V266 M120 192 V266" stroke="#B5594C" strokeWidth="3" /></>);
    case 'fish':
      return tagged(<><path d="M168 226 L204 200 V252 Z" fill="#5E6E78" /><path d="M40 226 Q104 180 172 226 Q104 272 40 226 Z" fill="#7C8C96" /><path d="M48 226 Q104 196 166 226" stroke="#4E5E68" strokeWidth="3" fill="none" /><path d="M40 226 Q104 180 172 226 Q104 272 40 226 Z" fill={ORB} /><circle cx="64" cy="220" r="4" fill="#1F1E1C" /></>);
    case 'riceTray':
      return tagged(<>{[0, 1, 2].map((i) => <g key={i}><path d={`M66 ${180 + i * 30} H174 L164 ${208 + i * 30} H76 Z`} fill={WHITE} stroke="#D9D1C1" /><rect x="64" y={176 + i * 30} width="112" height="6" rx="2" fill={S} /></g>)}</>);
    case 'banchan':
      return tagged(<><rect x="44" y="208" width="152" height="60" rx="8" fill={WHITE} stroke="#D9D1C1" /><ellipse cx="78" cy="236" rx="24" ry="16" fill="#C3624E" /><ellipse cx="120" cy="236" rx="16" ry="16" fill="#6E8A55" /><ellipse cx="162" cy="236" rx="24" ry="16" fill="#9E7B5A" /></>);
    case 'energyBar':
      return tagged(<>{[0, 1, 2].map((i) => <g key={i}><rect x={56 + i * 6} y={236 - i * 24} width="128" height="22" rx="4" fill={i % 2 ? S : B} /><rect x={56 + i * 6} y={236 - i * 24} width="16" height="22" fill={C} fillOpacity=".5" /></g>)}</>);
    case 'sponge':
      return tagged(<>{[0, 1].map((i) => <g key={i} transform={`translate(${i * 14} ${-i * 46})`}><rect x="54" y="226" width="118" height="42" rx="6" fill="#E8CF76" /><rect x="54" y="214" width="118" height="14" rx="4" fill="#6E8A55" /></g>)}</>);
    case 'toothpaste':
      return tagged(<><path d="M44 214 H168 L186 230 L168 246 H44 Z" fill={WHITE} stroke="#D9D1C1" /><rect x="44" y="214" width="48" height="32" fill={S} /><rect x="186" y="222" width="16" height="16" rx="2" fill={C} /></>);
    case 'toothbrush':
      return tagged(<><g transform="rotate(-8 105 244)"><rect x="100" y="94" width="10" height="150" rx="5" fill={B} /><rect x="96" y="98" width="14" height="22" fill={WHITE} /></g><g transform="rotate(8 137 244)"><rect x="132" y="94" width="10" height="150" rx="5" fill={S} /><rect x="132" y="98" width="14" height="22" fill={WHITE} /></g><rect x="86" y="196" width="68" height="72" rx="8" fill="#E9E6DF" /><rect x="86" y="196" width="68" height="72" rx="8" fill={HL} /></>);
    default:
      return iconShape(kind.startsWith('icon:') ? kind.slice(5) : kind, t);
  }
}

/** The original department silhouettes (fallback and shared container shapes). */
function iconShape(icon: string, t: Tone): Shape {
  const { body: B, side: S, cap: C } = t;
  switch (icon) {
    case 'beverage': {
      const d = 'M84 132 Q84 110 104 102 V68 H136 V102 Q156 110 156 132 V260 Q156 268 148 268 H92 Q84 268 84 260 Z';
      return { body: <><path d={d} fill={B} /><rect x="101" y="50" width="38" height="20" rx="2" fill={C} /><path d={d} fill={HL} /></>, L: { x: 84, y: 156, w: 72, h: 80 } };
    }
    case 'dairy': {
      const d = 'M72 112 L120 80 L168 112 V268 H72 Z';
      return { body: <><path d="M168 112 L188 100 V256 L168 268 Z" fill={S} /><path d="M120 80 L140 70 L188 100 L168 112 Z" fill={S} /><path d={d} fill={B} /><rect x="112" y="64" width="18" height="18" fill={B} /><path d={d} fill={HL} /><path d="M72 112 H168" stroke={S} /></>, L: { x: 80, y: 150, w: 80, h: 84 } };
    }
    case 'breakfast':
      return { body: <><path d="M166 72 L186 60 V256 L166 268 Z" fill={S} /><path d="M66 72 L86 60 H186 L166 72 Z" fill={S} /><rect x="66" y="72" width="100" height="196" fill={B} /><rect x="66" y="72" width="100" height="196" fill={HL} /></>, L: { x: 74, y: 138, w: 84, h: 90 } };
    case 'frozen':
      return { body: <><path d="M176 158 L196 146 V256 L176 268 Z" fill={S} /><path d="M52 158 L72 146 H196 L176 158 Z" fill={S} /><rect x="52" y="158" width="124" height="110" fill={B} /><rect x="52" y="158" width="124" height="110" fill={HL} /></>, L: { x: 62, y: 172, w: 104, h: 76 } };
    case 'canned':
      return { body: <><rect x="78" y="118" width="84" height="148" fill={B} /><ellipse cx="120" cy="266" rx="42" ry="6" fill={B} /><rect x="78" y="118" width="84" height="148" fill={HL} /><ellipse cx="120" cy="118" rx="42" ry="8" fill={S} /><ellipse cx="120" cy="118" rx="34" ry="5" fill="none" stroke={B} strokeOpacity=".5" /></>, L: { x: 78, y: 150, w: 84, h: 84 } };
    case 'sauce':
      return { body: <><rect x="78" y="118" width="84" height="150" rx="18" fill={B} /><rect x="78" y="118" width="84" height="150" rx="18" fill={HL} /><rect x="84" y="94" width="72" height="28" rx="3" fill={C} /><path d="M84 102 H156 M84 110 H156" stroke="#fff" strokeOpacity=".12" /></>, L: { x: 80, y: 156, w: 80, h: 76 } };
    case 'snack': {
      const d = 'M74 86 H166 L160 262 H80 Z';
      const crimp = 'M74 86 l6 -8 l6 8 l6 -8 l6 8 l6 -8 l6 8 l6 -8 l6 8 l6 -8 l6 8 l6 -8 l6 8 l6 -8 l6 8 l6 -8 V96 H74 Z';
      return { body: <><path d={d} fill={B} /><path d={d} fill={HL} /><path d={crimp} fill={S} /><rect x="80" y="256" width="80" height="12" fill={S} /></>, L: { x: 86, y: 140, w: 68, h: 84 } };
    }
    case 'bakery':
      return { body: <><rect x="70" y="112" width="100" height="156" fill={B} /><path d="M70 112 L78 92 H162 L170 112 Z" fill={S} /><path d="M78 92 l6 6 l6 -6 l6 6 l6 -6 l6 6 l6 -6 l6 6 l6 -6 l6 6 l6 -6 l6 6 l6 -6 l6 6 l6 -6" fill="none" stroke={B} strokeWidth="1.2" /><rect x="70" y="112" width="100" height="156" fill={HL} /></>, L: { x: 80, y: 152, w: 80, h: 80 } };
    case 'grain': {
      const d = 'M70 122 Q66 100 86 92 L96 86 H144 L154 92 Q174 100 170 122 V262 Q170 268 162 268 H78 Q70 268 70 262 Z';
      return { body: <><path d={d} fill={B} /><path d={d} fill={HL} /><path d="M96 86 Q120 96 144 86" fill="none" stroke={S} strokeWidth="3" /><rect x="104" y="80" width="32" height="7" fill={C} /></>, L: { x: 80, y: 148, w: 80, h: 86 } };
    }
    case 'baby_pet':
      return { body: <><rect x="58" y="84" width="124" height="184" rx="4" fill={B} /><rect x="58" y="84" width="124" height="184" rx="4" fill={HL} /><rect x="58" y="84" width="124" height="20" fill={S} /></>, L: { x: 70, y: 138, w: 100, h: 92 } };
    case 'household':
      return { body: <><rect x="84" y="102" width="72" height="166" rx="14" fill={B} /><rect x="84" y="102" width="72" height="166" rx="14" fill={HL} /><rect x="104" y="86" width="32" height="18" fill={C} /><rect x="112" y="60" width="16" height="28" fill={C} /><rect x="112" y="60" width="38" height="9" fill={C} /></>, L: { x: 88, y: 150, w: 64, h: 84 } };
    case 'meat':
      return { body: <><rect x="44" y="196" width="152" height="72" rx="10" fill={B} /><ellipse cx="120" cy="226" rx="60" ry="22" fill="#B98F7C" /><ellipse cx="120" cy="226" rx="60" ry="22" fill={ORB} /><rect x="44" y="196" width="152" height="72" rx="10" fill={HL} /><rect x="50" y="200" width="140" height="10" rx="4" fill="#fff" fillOpacity=".35" /></>, L: { x: 116, y: 212, w: 72, h: 50 } };
    case 'vegetable': {
      const leaves = [[-26, 104], [-12, 92], [0, 86], [12, 92], [26, 104]] as const;
      const leaf = (fill: (i: number) => string) =>
        leaves.map(([dx, ry], i) => (
          <ellipse key={i} cx={120 + dx} cy={236 - ry} rx={14 - Math.abs(dx) / 6} ry={ry / 2} transform={`rotate(${dx / 2} ${120 + dx} 236)`} fill={fill(i)} />
        ));
      return { body: <>{leaf((i) => (i % 2 ? S : B))}<g opacity=".25">{leaf(() => ORB)}</g><path d="M106 236 L114 268 M120 236 V268 M134 236 L126 268" stroke={S} strokeWidth="4" /><rect x="104" y="240" width="32" height="9" fill="#2B2A27" /></>, L: { x: 146, y: 118, w: 74, h: 46 }, tag: true };
    }
    default: {
      const orb = (cx: number, cy: number, r: number, f: string) => <><circle cx={cx} cy={cy} r={r} fill={f} /><circle cx={cx} cy={cy} r={r} fill={ORB} /></>;
      return { body: <>{orb(150, 232, 34, S)}{orb(92, 230, 38, B)}{orb(124, 196, 34, B)}<path d="M124 162 q2 -8 8 -11" stroke="#2B2A27" strokeWidth="2" fill="none" /></>, L: { x: 146, y: 110, w: 74, h: 46 }, tag: true };
    }
  }
}

function Label({ p, t, L }: { p: Product; t: Tone; L: Box }) {
  const ls = labelLines(p.name);
  const longest = Math.max(...ls.map((s) => s.length), 3);
  const fs = Math.min(13, Math.max(8.5, (L.w - 12) / longest));
  const lh = fs * 1.25;
  const y0 = L.y + L.h / 2 - 5 - ((ls.length - 1) * lh) / 2;
  const cx = L.x + L.w / 2;
  return (
    <>
      <rect x={L.x} y={L.y} width={L.w} height={L.h} fill={t.label} />
      {ls.map((s, i) => (
        <text key={i} x={cx} y={(y0 + i * lh).toFixed(1)} textAnchor="middle" dominantBaseline="middle" fontFamily="Noto Serif KR, serif" fontWeight={500} fontSize={fs.toFixed(1)} fill={t.text}>
          {s}
        </text>
      ))}
      <line x1={cx - 8} x2={cx + 8} y1={L.y + L.h - 15} y2={L.y + L.h - 15} stroke={t.text} strokeOpacity=".5" strokeWidth=".8" />
      <text x={cx} y={L.y + L.h - 7} textAnchor="middle" fontFamily="IBM Plex Mono, monospace" fontSize="6" letterSpacing=".6" fill={t.text} fillOpacity=".7">
        N°{p.product_id}
      </text>
    </>
  );
}

export function PackageGraphic({ product, className }: { product: Product; className?: string }) {
  const pair = ICON_TONES[product.icon] ?? ['oat', 'clay'];
  const t = TONE[pair[product.product_id % 2]!];
  const s = kindShape(packageKind(product), t, product.name);
  const scale = product.name.startsWith('대용량') ? 1.07 : product.name.startsWith('1인분') || product.name.startsWith('소포장') ? 0.92 : 1;
  return (
    <svg viewBox="0 0 240 300" className={className} role="img" aria-label={`${product.name} 패키지 그래픽`}>
      <ellipse cx="120" cy="271" rx={74 * scale} ry="7" fill="#1F1E1C" opacity=".16" filter="url(#ynb-soft)" />
      <g transform={`translate(120 268) scale(${scale}) translate(-120 -268)`}>
        {s.body}
        {s.tag && <path d={`M${s.L.x + 8} ${s.L.y + s.L.h / 2} L126 ${s.L.y + s.L.h + 22}`} stroke="#6B675F" strokeWidth=".8" />}
        <Label p={product} t={s.tag ? TONE.paper : t} L={s.L} />
      </g>
    </svg>
  );
}
