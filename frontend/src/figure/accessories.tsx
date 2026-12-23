import type { ReactNode } from 'react';

/**
 * Accessoarerna till Kontorets teman.
 *
 * Ritade i karaktärens egna koordinater (RX = 50, kroppen går från -40 till
 * 40 på höjden), så att de andas och lutar med kroppen. `back` ligger bakom
 * kroppen, `front` framför ögonen men under munnen. Periskopet sitter vid
 * x = 14, och därför sitter allt på huvudet till vänster om det.
 */

export type AccessoryKind =
  | 'none'
  | 'gold-anchor'
  | 'sailor-cap'
  | 'captain-cap'
  | 'knit-cap'
  | 'santa-hat'
  | 'straw-hat'
  | 'skipper-cap'
  | 'antenna'
  | 'space-helmet'
  | 'iron-hat'
  | 'crown';

const NAVY = '#12264a';
const GOLD = '#f0c440';
const WHITE = '#fbfcfe';
const RED = '#c8322f';
const STEEL = '#a9b4c2';
/** Tunn mörk kant, så formen syns mot alla botfärger och golv. */
const EDGE = { stroke: '#0b1220', strokeOpacity: 0.55, strokeWidth: 1.4, strokeLinejoin: 'round' } as const;

/** På huvudet: origo är hattens nederkant, mitt på. */
const Hat = ({ children }: { children: ReactNode }) => (
  <g transform="translate(-16 -34) rotate(-7)">{children}</g>
);

const Anchor = ({ color }: { color: string }) => (
  <g fill="none" stroke={color} strokeWidth="1.9" strokeLinecap="round">
    <circle cy="-5.4" r="1.9" />
    <path d="M0 -3.4V6M-3.6 -1H3.6M-6 1.6C-5 5 -2.6 6 0 6S5 5 6 1.6" />
  </g>
);

const star = (outer: number, inner: number) =>
  `M${Array.from({ length: 10 }, (_, i) => {
    const r = i % 2 ? inner : outer;
    const a = (i * Math.PI) / 5 - Math.PI / 2;
    return `${(Math.cos(a) * r).toFixed(2)} ${(Math.sin(a) * r).toFixed(2)}`;
  }).join('L')}Z`;

/** Skärmmössa: kapten och skeppare har samma form i olika färger. */
const PeakedCap = ({ top, band, children }: { top: string; band: string; children: ReactNode }) => (
  <Hat>
    <path d="M-23 -6C-34 -15 -28 -24 0 -25S33 -15 23 -6Z" fill={top} {...EDGE} />
    <path d="M-23 -7Q0 -12 23 -7V1Q0 -4 -23 1Z" fill={band} {...EDGE} />
    <path d="M-24 1Q0 -5 24 1Q14 10 0 9T-24 1Z" fill="#10151f" {...EDGE} />
    <path d="M-22 0Q0 -5.5 22 0" fill="none" stroke={GOLD} strokeWidth="1.8" />
    {children}
  </Hat>
);

const Epaulette = ({ side }: { side: -1 | 1 }) => (
  <g transform={`translate(${side * 44} 8) scale(${side} 1)`}>
    <path d="M-8 3V11M-4.5 3V12M-1 3V12M2.5 3V12M6 3V11" stroke={GOLD} strokeWidth="2.2" strokeLinecap="round" />
    <rect x="-11" y="-4" width="20" height="8" rx="4" fill={GOLD} {...EDGE} />
  </g>
);

interface Layers {
  back?: ReactNode;
  front?: ReactNode;
}

export const ACCESSORIES: Record<Exclude<AccessoryKind, 'none'>, Layers> = {
  // Märket är navy: stabschefen är ofta guldfärgad själv.
  'gold-anchor': {
    front: (
      <g transform="translate(0 25)">
        <circle r="10.5" fill={NAVY} stroke={GOLD} strokeWidth="1.8" />
        <Anchor color={GOLD} />
      </g>
    ),
  },

  'sailor-cap': {
    back: <path d="M-42 -30L-55 -14L-49 -13L-46 -8L-36 -26Z" fill={NAVY} {...EDGE} />,
    front: (
      <Hat>
        <path d="M-22 -6C-33 -13 -27 -20 0 -20S32 -13 22 -6Z" fill={WHITE} {...EDGE} />
        <path d="M-22 -7Q0 -11 22 -7V3Q0 -1 -22 3Z" fill={NAVY} {...EDGE} />
        <path d="M-13 -3.6Q0 -5.6 13 -3.6" fill="none" stroke={GOLD} strokeWidth="2.4" strokeDasharray="2.6 1.6" />
        <circle cy="-20" r="3" fill={RED} {...EDGE} />
      </Hat>
    ),
  },

  'captain-cap': {
    front: (
      <>
        <Epaulette side={-1} />
        <Epaulette side={1} />
        <PeakedCap top={WHITE} band={NAVY}>
          <g transform="translate(0 -13)">
            <circle r="7" fill={NAVY} stroke={GOLD} strokeWidth="1.6" />
            <g transform="scale(.68)">
              <Anchor color={GOLD} />
            </g>
          </g>
        </PeakedCap>
      </>
    ),
  },

  'knit-cap': {
    front: (
      <Hat>
        <path d="M-23 -2C-23 -28 23 -28 23 -2Z" fill="#2f6fb5" {...EDGE} />
        <path d="M-18 -12L-12 -17L-6 -12L0 -17L6 -12L12 -17L18 -12" fill="none" stroke={WHITE} strokeWidth="2.6" strokeLinejoin="round" />
        <rect x="-25" y="-7" width="50" height="10" rx="5" fill={WHITE} {...EDGE} />
        <path d="M-17 -5V1M-10 -5V1M-3 -5V1M4 -5V1M11 -5V1M18 -5V1" stroke="#b9c8da" strokeWidth="1.6" strokeLinecap="round" />
        <circle cy="-24" r="6" fill={WHITE} {...EDGE} />
      </Hat>
    ),
  },

  'santa-hat': {
    front: (
      <>
        <path
          d="M-36 6Q-40 26 -24 33Q-12 46 0 42Q12 46 24 33Q40 26 36 6Q30 14 20 8Q10 1 0 5Q-10 1 -20 8Q-30 14 -36 6Z"
          fill={WHITE}
          {...EDGE}
        />
        <path d="M-22 20Q-18 27 -11 29M22 20Q18 27 11 29M-5 25Q0 31 5 25" fill="none" stroke="#c3cddb" strokeWidth="1.8" strokeLinecap="round" />
        <Hat>
          <path d="M-22 -3C-20 -24 2 -30 10 -24C2 -23 18 -12 22 -3Z" fill={RED} {...EDGE} />
          <path d="M4 -25C-14 -34 -34 -24 -35 -10C-28 -20 -16 -20 -10 -16Z" fill={RED} {...EDGE} />
          <circle cx="-35" cy="-8" r="6" fill={WHITE} {...EDGE} />
          <rect x="-26" y="-7" width="52" height="11" rx="5.5" fill={WHITE} {...EDGE} />
        </Hat>
      </>
    ),
  },

  'straw-hat': {
    front: (
      <Hat>
        <ellipse cy="0" rx="32" ry="6.5" fill="#e3bd68" {...EDGE} />
        <path d="M-18 -1V-16Q0 -22 18 -16V-1Q0 4 -18 -1Z" fill="#efcf85" {...EDGE} />
        <path d="M-18 -8Q0 -3.5 18 -8V-1Q0 4 -18 -1Z" fill={NAVY} />
        <path d="M-14 -13.5Q0 -18 14 -13.5M-26 0Q-24 3 -14 4M26 0Q24 3 14 4" fill="none" stroke="#b98f3c" strokeWidth="1.4" strokeLinecap="round" />
      </Hat>
    ),
  },

  'skipper-cap': {
    front: (
      <>
        <PeakedCap top="#23395f" band="#0f1c36">
          <g transform="translate(0 -12) scale(.85)">
            <Anchor color={GOLD} />
          </g>
        </PeakedCap>
        <g className="pipe">
          <path d="M8 12Q18 13 24 21" fill="none" stroke="#2b1a10" strokeWidth="3.6" strokeLinecap="round" />
          <path d="M22 15H35V22Q35 29 28.5 29T22 22Z" fill="#7b4526" {...EDGE} />
          <ellipse cx="28.5" cy="15" rx="6.5" ry="2" fill="#2b1a10" />
          <g fill="#dfe6ee" opacity="0.8">
            <circle cx="30" cy="8" r="2.6" />
            <circle cx="34" cy="1" r="3.4" />
          </g>
        </g>
      </>
    ),
  },

  antenna: {
    back: (
      <>
        <path d="M-20 -36L-20 -43L-15 -46L-25 -49L-15 -52L-20 -55V-60" fill="none" stroke={STEEL} strokeWidth="2.4" strokeLinejoin="round" />
        <circle cx="-20" cy="-61" r="5" fill="#59e0ff" {...EDGE} />
        <circle cx="-21.6" cy="-62.6" r="1.6" fill={WHITE} />
      </>
    ),
    front: (
      <>
        <path d="M-31 -36.5Q-20 -48 -9 -38Q-20 -33 -31 -36.5Z" fill={STEEL} {...EDGE} />
        <g transform="translate(0 25)">
          <rect x="-13" y="-6" width="26" height="12" rx="4" fill="#dfe6ee" {...EDGE} />
          <circle cx="-7" r="2.4" fill={RED} />
          <circle r="2.4" fill={GOLD} />
          <circle cx="7" r="2.4" fill="#3fbf7f" />
        </g>
      </>
    ),
  },

  // Glaset ligger bakom kroppen, blänket och kragen framför.
  'space-helmet': {
    back: <ellipse cy="-7" rx="59" ry="54" fill="#9fe3ff" fillOpacity="0.28" stroke="#d9e4ef" strokeWidth="3" />,
    front: (
      <>
        <path d="M-47 -26Q-39 -47 -18 -53" fill="none" stroke={WHITE} strokeWidth="5" strokeLinecap="round" opacity="0.85" />
        <path d="M-51 -13L-50 -17" stroke={WHITE} strokeWidth="5" strokeLinecap="round" opacity="0.85" />
        <path d="M-48 24Q0 38 48 24L50 34Q0 50 -50 34Z" fill="#e6ecf3" {...EDGE} />
        <path d="M-47 30Q0 44 47 30" fill="none" stroke={RED} strokeWidth="2.4" />
        <path d={star(9.5, 4.2)} transform="translate(0 35)" fill={GOLD} {...EDGE} />
      </>
    ),
  },

  'iron-hat': {
    front: (
      <Hat>
        <path d="M-19 -3C-19 -27 19 -27 19 -3Z" fill={STEEL} {...EDGE} />
        <path d="M0 -21V-4" stroke="#7d8999" strokeWidth="2.6" />
        <path d="M-12 -9Q-11 -15 -6 -18" fill="none" stroke={WHITE} strokeWidth="2.4" strokeLinecap="round" opacity="0.7" />
        <path d="M-32 4Q-22 -7 0 -7T32 4Q0 -2 -32 4Z" fill="#8b97a7" {...EDGE} />
        <g fill="#e4eaf1">
          <circle cx="-14" cy="-3" r="1.5" />
          <circle cy="-4.3" r="1.5" />
          <circle cx="14" cy="-3" r="1.5" />
        </g>
      </Hat>
    ),
  },

  crown: {
    back: (
      <>
        <path d="M-40 -22Q-60 4 -62 42Q0 54 62 42Q60 4 40 -22Z" fill={RED} {...EDGE} />
        <path d="M-62 36Q0 48 62 36V43Q0 56 -62 43Z" fill={WHITE} {...EDGE} />
        <path d="M-56 41v3M-47 42.5v3M47 42.5v3M56 41v3" stroke="#10151f" strokeWidth="2.2" strokeLinecap="round" />
      </>
    ),
    front: (
      <>
        <path d="M-49 13Q0 34 49 13L48 23Q0 44 -48 23Z" fill={WHITE} {...EDGE} />
        <path d="M-37 21v3M-24 25v3M24 25v3M37 21v3" stroke="#10151f" strokeWidth="2.2" strokeLinecap="round" />
        <circle cy="29" r="5.4" fill={GOLD} {...EDGE} />
        <Hat>
          <path d="M-21 2L-25 -19L-12 -9L0 -25L12 -9L25 -19L21 2Q0 -3 -21 2Z" fill={GOLD} {...EDGE} />
          <g {...EDGE}>
            <circle cx="-25" cy="-20" r="2.8" fill={RED} />
            <circle cy="-26" r="3.2" fill="#3b82f6" />
            <circle cx="25" cy="-20" r="2.8" fill={RED} />
            <circle cx="-11" cy="-4" r="2.4" fill="#3fbf7f" />
            <circle cy="-5" r="2.8" fill={RED} />
            <circle cx="11" cy="-4" r="2.4" fill="#3fbf7f" />
          </g>
        </Hat>
      </>
    ),
  },
};
