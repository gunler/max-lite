import type { ReactNode } from 'react';

/**
 * Agentens förklädnader.
 *
 * Ritade i karaktärens egna koordinater (RX = 50, kroppen går från -40 till
 * 40 på höjden), så att de andas och lutar med kroppen. `back` ligger bakom
 * kroppen, `front` framför ögonen men under munnen. Ögonen sitter vid
 * x = ±14, y = -4.
 */

export type AccessoryKind =
  | 'none'
  | 'incognito'
  | 'fedora'
  | 'shades'
  | 'bowler'
  | 'flat-cap'
  | 'balaclava'
  | 'false-moustache'
  | 'monocle'
  | 'headphones'
  | 'night-vision';

const INK = '#15171c';
const FELT = '#2b2e36';
const BAND = '#0d0e11';
const STEEL = '#8d949f';
const PALE = '#ece6d6';
const BRASS = '#c8ad72';
/** Tunn ljus kant: figuren och golvet är mörka, så en mörk kant syns inte. */
const EDGE = { stroke: '#d9dce3', strokeOpacity: 0.32, strokeWidth: 1.2, strokeLinejoin: 'round' } as const;

/** På huvudet: origo är hattens nederkant, mitt på. */
const Hat = ({ children }: { children: ReactNode }) => <g transform="translate(0 -29) rotate(-5)">{children}</g>;

const Fedora = () => (
  <Hat>
    <path d="M-27 -3C-26 -17 -22 -29 -12 -29C-6 -29 -4 -25 0 -25S7 -30 13 -29C22 -28 26 -16 27 -3Z" fill={FELT} {...EDGE} />
    <path d="M-27.4 -4C-27 -8 -26.6 -10 -26 -12.5Q0 -7 26 -12.5C26.6 -10 27 -8 27.4 -4Z" fill={BAND} />
    <path d="M-49 -5C-36 -9 -24 -6 0 -5S38 -9 49 -7C44 3 24 6 0 6S-43 4 -49 -5Z" fill={FELT} {...EDGE} />
  </Hat>
);

/** Glasen släpper igenom lite av ögonen, så att blinkningarna syns. */
const Shades = () => (
  <g>
    <path d="M-47 -9L-27 -10M47 -9L27 -10M-4 -9Q0 -12 4 -9" fill="none" stroke={STEEL} strokeWidth="2.2" strokeLinecap="round" />
    {[-1, 1].map((side) => (
      <g key={side} transform={`scale(${side} 1)`}>
        <path d="M3.5 -12Q15 -15 28 -12Q29 5 16 6.5Q5 6 3.5 -12Z" fill="#050608" fillOpacity="0.8" stroke={STEEL} strokeWidth="1.5" />
      </g>
    ))}
    <path d="M-23 -9L-18 -10L-22 0ZM9 -9L14 -10L10 0Z" fill="#ffffff" opacity="0.3" />
  </g>
);

interface Layers {
  back?: ReactNode;
  front?: ReactNode;
}

export const ACCESSORIES: Record<Exclude<AccessoryKind, 'none'>, Layers> = {
  incognito: {
    front: (
      <>
        <Shades />
        <Fedora />
      </>
    ),
  },

  fedora: { front: <Fedora /> },

  shades: { front: <Shades /> },

  bowler: {
    front: (
      <Hat>
        <path d="M-25 -3C-27 -21 -16 -29 0 -29S27 -21 25 -3Z" fill={INK} {...EDGE} />
        <path d="M-25.2 -4L-25 -10Q0 -5 25 -10L25.2 -4Z" fill="#7e2f3a" />
        <path d="M-37 -7Q-34 -2 -24 -3Q0 0 24 -3Q34 -2 37 -7Q38 4 22 4.500Q0 6 -22 4.500Q-38 4 -37 -7Z" fill={INK} {...EDGE} />
      </Hat>
    ),
  },

  'flat-cap': {
    front: (
      <Hat>
        <path d="M-33 1C-37 -14 -20 -23 2 -21C24 -20 34 -10 33 -1Q0 -7 -33 1Z" fill="#5b5446" {...EDGE} />
        <path d="M-27 -10L22 -16M-31 -4L30 -9M-14 -19L-19 -3M4 -21L1 -5M20 -17L20 -5" fill="none" stroke="#8a806b" strokeWidth="1" opacity="0.6" />
        <path d="M-34 1Q-10 -8 14 -4Q10 6 -14 7Q-34 9 -34 1Z" fill="#473f33" {...EDGE} />
        <circle cx="2" cy="-21" r="2.2" fill="#473f33" {...EDGE} />
      </Hat>
    ),
  },

  balaclava: {
    // Hålen är utskurna, så ögonen och munnen är kvar bakom.
    front: (
      <g>
        <path
          fillRule="evenodd"
          d="M-51 -4C-51 -34 -40 -42 0 -42S51 -34 51 -4V8C51 24 40 30 0 30S-51 24 -51 8ZM-14 -16A12.5 12 0 1 0 -14 8A12.5 12 0 1 0 -14 -16ZM14 -16A12.5 12 0 1 0 14 8A12.5 12 0 1 0 14 -16Z"
          fill={INK}
          {...EDGE}
        />
        <path d="M-24 -36V-24M-12 -40V-24M0 -41V-24M12 -40V-24M24 -36V-24" stroke="#ffffff" strokeWidth="1.4" opacity="0.2" />
      </g>
    ),
  },

  'false-moustache': {
    front: (
      <g>
        <g fill="none" stroke={PALE} strokeWidth="2.2">
          <circle cx="-14" cy="-4" r="11.5" />
          <circle cx="14" cy="-4" r="11.5" />
          <path d="M-2.5 -5Q0 -7.5 2.5 -5M-25.5 -5L-44 -8M25.5 -5L44 -8" strokeLinecap="round" />
        </g>
        <path d="M0 4C-3 1 -9 2 -12 6C-14 9 -19 9 -21 7C-20 13 -8 15 0 8.500C8 15 20 13 21 7C19 9 14 9 12 6C9 2 3 1 0 4Z" transform="translate(0 3)" fill="#6b4a2f" {...EDGE} />
      </g>
    ),
  },

  monocle: {
    front: (
      <g fill="none" stroke={BRASS}>
        <circle cx="14" cy="-4" r="12" strokeWidth="2.6" fill="#ffffff" fillOpacity="0.07" />
        <path d="M25.5 0C35 8 34 18 26 30" strokeWidth="1.3" strokeDasharray="2.4 1.5" />
        <path d="M7 -9L12 -13" stroke="#ffffff" strokeOpacity="0.6" strokeWidth="1.5" strokeLinecap="round" />
      </g>
    ),
  },

  headphones: {
    back: <path d="M-49 -6C-54 -66 54 -66 49 -6" fill="none" stroke={STEEL} strokeWidth="5" strokeLinecap="round" />,
    front: (
      <g>
        {[-1, 1].map((side) => (
          <g key={side} transform={`scale(${side} 1)`}>
            <rect x="42" y="-17" width="14" height="27" rx="6.5" fill={INK} {...EDGE} />
            <rect x="47" y="-10" width="3" height="13" rx="1.5" fill={STEEL} />
          </g>
        ))}
        <path d="M-50 9C-50 19 -36 20 -23 15" fill="none" stroke={STEEL} strokeWidth="2.2" strokeLinecap="round" />
        <circle cx="-21" cy="14.5" r="3.4" fill={INK} stroke={STEEL} strokeWidth="1.3" />
      </g>
    ),
  },

  'night-vision': {
    front: (
      <g>
        <path d="M-49 -14Q0 -22 49 -14V-5Q0 -12 -49 -5Z" fill={INK} {...EDGE} />
        <rect x="-5" y="-9" width="10" height="7" fill={INK} />
        {[-14, 14].map((x) => (
          <g key={x}>
            <circle cx={x} cy="-4" r="12.5" fill="none" stroke={INK} strokeWidth="5" />
            <circle cx={x} cy="-4" r="10" fill="#5dff9b" fillOpacity="0.3" stroke="#5dff9b" strokeOpacity="0.8" strokeWidth="1.3" />
            <circle cx={x} cy="-4" r="15" fill="none" {...EDGE} />
          </g>
        ))}
      </g>
    ),
  },
};
