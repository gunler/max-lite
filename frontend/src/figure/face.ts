/**
 * Karaktärens form och uttryck.
 *
 * Kroppen är en **superellips**: |x/a|^n + |y/b|^n = 1. Vid n = 2 är det
 * en ellips, vid n → ∞ en rektangel. Vi ligger på n = 3,6 och bredare än
 * hög, vilket ger den mjuka "marshmallow"-formen utan att bli rund.
 *
 * Uttrycken är **parametrar**, inte bilder: ögonens höjd och bredd,
 * lutningen på ögonlocket, munnen, kinderna och glöden. Därför går de
 * att blanda och animera mellan, och en ny min är en rad i en tabell i
 * stället för en ny fil.
 *
 * Allt ritas i kod. Inga bilder, ingen Lottie — formen är vår egen och
 * trenchcoaten och ansiktet i skugga är det som skiljer den från
 * förlagan.
 */

/** Formfaktorn. 3,6 ligger mellan rundad fyrkant och ellips. */
export const N = 3.6;

/** Bredare än hög, som en liggande kudde. */
export const RATIO = 1.26;

export type Mouth = 'none' | 'smile' | 'flat' | 'open' | 'wave' | 'frown';

export interface Face {
  /** Ögonhöjd, 1 = normal. 0 = blundar. */
  eyeOpen: number;
  /** Ögonbredd, 1 = normal. Större vid hover. */
  eyeWide: number;
  /** Inre ögonvrån upp (+) eller ner (−), i grader. Ger arg eller ledsen. */
  eyeTilt: number;
  /** Fast blickriktning, −1..1 i x och y. Läggs till muspekarens. */
  look: [number, number];
  /** Hur mycket blicken följer muspekaren, 0..1. */
  follow: number;
  mouth: Mouth;
  /** Kindernas styrka, 0..1. */
  cheeks: number;
  /** Färg på glöden under. Tom = ingen. */
  glow: string;
  /** Kroppens lutning i grader. */
  tilt: number;
  /** Prickmolnet runt karaktären. */
  particles: boolean;
}

const BASE: Face = {
  eyeOpen: 1,
  eyeWide: 1,
  eyeTilt: 0,
  look: [0, 0],
  follow: 1,
  mouth: 'none',
  cheeks: 0.5,
  glow: '',
  tilt: 0,
  particles: false,
};

function face(over: Partial<Face>): Face {
  return { ...BASE, ...over };
}

/**
 * Minerna. De sex första motsvarar botarnas lägen; resten är sådant som
 * händer när Per petar på karaktären eller när ön vilar.
 */
export const FACES = {
  idle: face({}),
  working: face({
    eyeOpen: 0.62,
    eyeTilt: 6,
    mouth: 'flat',
    glow: 'var(--state-working-glow)',
    follow: 0.35,
    particles: true,
  }),
  thinking: face({
    eyeOpen: 0.8,
    look: [0.7, -0.6],
    follow: 0,
    mouth: 'flat',
    particles: true,
  }),
  waiting: face({
    eyeOpen: 1.15,
    eyeWide: 1.08,
    mouth: 'smile',
    cheeks: 0.8,
    glow: 'var(--state-waiting-glow)',
  }),
  done: face({ eyeOpen: 0.3, mouth: 'smile', cheeks: 1, particles: true }),
  error: face({ eyeOpen: 0.7, eyeTilt: 16, mouth: 'frown', cheeks: 0.2, tilt: -4 }),

  hover: face({ eyeOpen: 1.25, eyeWide: 1.15, cheeks: 0.7 }),
  /** Klick: ihoptryckt och lite sur. */
  squish: face({ eyeOpen: 0.45, eyeTilt: 18, mouth: 'flat', cheeks: 0.3 }),
  dizzy: face({ eyeOpen: 1.1, eyeWide: 1.1, mouth: 'open', follow: 0, cheeks: 0.9 }),
  sleeping: face({ eyeOpen: 0.06, mouth: 'wave', cheeks: 0.35, follow: 0, tilt: 3 }),
  waving: face({ eyeOpen: 1.1, mouth: 'smile', cheeks: 0.9 }),
} satisfies Record<string, Face>;

export type FaceName = keyof typeof FACES;

/**
 * Superellipsens kant som en SVG-bana.
 *
 * Punkterna räknas ut en gång per form och cachas: formeln är billig men
 * den körs för varje karaktär i varje rendering annars.
 */
const cache = new Map<string, string>();

export function bodyPath(n = N, rx = 50, ry = 50 / RATIO, steps = 72): string {
  const key = `${n}|${rx}|${ry}|${steps}`;
  const known = cache.get(key);
  if (known) return known;

  const power = 2 / n;
  const points: string[] = [];
  for (let i = 0; i < steps; i += 1) {
    const t = (i / steps) * Math.PI * 2;
    const cos = Math.cos(t);
    const sin = Math.sin(t);
    const x = Math.sign(cos) * Math.abs(cos) ** power * rx;
    const y = Math.sign(sin) * Math.abs(sin) ** power * ry;
    points.push(`${x.toFixed(2)} ${y.toFixed(2)}`);
  }
  const path = `M${points.join('L')}Z`;
  cache.set(key, path);
  return path;
}

/** Munnen som en bana. Koordinater i samma system som kroppen. */
export function mouthPath(mouth: Mouth): string {
  switch (mouth) {
    case 'smile':
      return 'M-9 6 Q0 14 9 6';
    case 'frown':
      return 'M-9 12 Q0 4 9 12';
    case 'flat':
      return 'M-7 9 L7 9';
    case 'open':
      return 'M-6 6 Q0 17 6 6 Q0 10 -6 6';
    case 'wave':
      return 'M-9 9 Q-4.5 5 0 9 Q4.5 13 9 9';
    default:
      return '';
  }
}
