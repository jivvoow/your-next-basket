// Minimal package still-life (docs/design-system.md §7): a category silhouette + a printed label
// with the product name. Decorative representation only — not the real product's appearance.
import type { ReactNode } from 'react';
import type { Product } from '../data/types';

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

function shape(icon: string, t: Tone): Shape {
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
  const s = shape(product.icon, t);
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
