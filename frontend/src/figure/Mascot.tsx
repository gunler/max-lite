import { useEffect, useId, useRef, useState } from 'react';

import { BREATH_SCALE, TIMING } from './tokens';
import { useCalm } from './motion';
import { ACCESSORIES, type AccessoryKind } from './accessories';
import { FACES, N, RATIO, bodyPath, mouthPath } from './face';
import type { Face, FaceName } from './face';
import { MOODS } from '../mood';
import type { Mood } from '../mood';

/**
 * Karaktären. Ritad i kod, egen form, en färg per bot.
 *
 * Allt som rör sig — andningen, blinkningarna och blicken — går i **en
 * enda rAF-slinga per karaktär** och skrivs rakt på DOM:en. React
 * renderar bara om när minen byts. Annars hade varje musrörelse blivit
 * en rendering, och ön ritar om sig själv tillräckligt ändå.
 *
 * Minerna ligger i `mascot/face.ts` som parametrar. Här finns bara
 * formen och beteendet.
 */

const RX = 50;
const RY = RX / RATIO;

/** Hur långt blicken går utanför mitten, i ritkoordinater. */
const LOOK_RANGE = 3.6;

/** Tre klick inom så här lång tid gör karaktären yr. */
const TRIPLE_MS = 900;

/** Muspekaren, delad av alla karaktärer. En lyssnare, inte en per styck. */
const pointer = { x: 0, y: 0, seen: false };
if (typeof window !== 'undefined') {
  window.addEventListener(
    'pointermove',
    (event) => {
      pointer.x = event.clientX;
      pointer.y = event.clientY;
      pointer.seen = true;
    },
    { passive: true },
  );
}

export function Mascot({
  accent,
  status = 'resting',
  face: forced,
  size = 26,
  interactive = true,
  accessory = 'none',
}: {
  accent: string;
  status?: Mood;
  /** Sätter minen för hand. Används av designsidan. */
  face?: FaceName;
  size?: number;
  interactive?: boolean;
  /** Hatt eller märke. Bara Kontoret använder det. */
  accessory?: AccessoryKind;
}) {
  const id = useId();
  const [poke, setPoke] = useState<FaceName | null>(null);
  const [hover, setHover] = useState(false);

  const name: FaceName =
    forced ?? poke ?? (hover && interactive ? 'hover' : MOODS[status].face);
  const face = FACES[name];
  const worn = accessory === 'none' ? null : ACCESSORIES[accessory];

  const root = useRef<SVGSVGElement>(null);
  const body = useRef<SVGGElement>(null);
  const eyes = useRef<SVGGElement>(null);
  const halo = useRef<SVGEllipseElement>(null);
  const dust = useRef<SVGGElement>(null);
  const current = useRef<Face>(face);
  current.current = face;

  const clicks = useRef<number[]>([]);

  // Slingan startas om när rörelseinställningen ändras: andningen ska
  // sluta direkt när Per väljer stilla, inte vid nästa omstart.
  const calm = useCalm();

  useEffect(() => {
    if (calm) {
      // Stilla betyder stilla, inte "fast i det läge slingan slutade i":
      // formen ställs tillbaka så ögonen inte står halvblinkande.
      if (body.current) body.current.style.transform = '';
      if (eyes.current) eyes.current.style.transform = '';
      if (halo.current) halo.current.style.opacity = current.current.glow ? '0.55' : '0';
      return;
    }

    let frame = 0;
    let blinkUntil = 0;
    let nextBlink = performance.now() + gap();

    const tick = (now: number) => {
      const shape = current.current;

      // Andning: långsam skala, och glöden andas med.
      const breath = 1 + (BREATH_SCALE - 1) * (0.5 - 0.5 * Math.cos((now / TIMING.breath) * Math.PI * 2));
      if (body.current) {
        body.current.style.transform = `scale(${breath.toFixed(4)}) rotate(${shape.tilt}deg)`;
      }
      if (halo.current) {
        halo.current.style.opacity = shape.glow ? (0.55 + (breath - 1) * 8).toFixed(3) : '0';
      }

      // Blinkning: slumpat mellanrum, kort stängning.
      if (now >= nextBlink) {
        blinkUntil = now + TIMING.blink;
        nextBlink = now + TIMING.blink + gap();
      }
      const blinking = now < blinkUntil;

      // Blicken: muspekarens riktning från karaktärens mitt, begränsad.
      let lookX = shape.look[0];
      let lookY = shape.look[1];
      if (shape.follow > 0 && pointer.seen && root.current) {
        const box = root.current.getBoundingClientRect();
        const dx = pointer.x - (box.left + box.width / 2);
        const dy = pointer.y - (box.top + box.height / 2);
        const away = Math.hypot(dx, dy) || 1;
        // Projicerad på en tänkt sfär: riktningen behålls, utslaget mättas.
        const reach = Math.min(1, away / 320);
        lookX += (dx / away) * reach * shape.follow;
        lookY += (dy / away) * reach * shape.follow;
      }

      if (eyes.current) {
        const open = blinking ? 0.06 : shape.eyeOpen;
        eyes.current.style.transform = `translate(${(lookX * LOOK_RANGE).toFixed(2)}px, ${(
          lookY * LOOK_RANGE
        ).toFixed(2)}px) scale(${shape.eyeWide.toFixed(3)}, ${open.toFixed(3)})`;
      }

      if (dust.current) {
        dust.current.style.opacity = shape.particles ? '1' : '0';
        dust.current.style.transform = `rotate(${(now / 26) % 360}deg)`;
      }

      frame = requestAnimationFrame(tick);
    };

    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [calm]);

  // Klick: ihoptryckt. Tre snabba: yr en stund.
  const poked = () => {
    if (!interactive) return;
    const now = performance.now();
    clicks.current = [...clicks.current, now].filter((one) => now - one < TRIPLE_MS);
    const dizzy = clicks.current.length >= 3;
    setPoke(dizzy ? 'dizzy' : 'squish');
    window.setTimeout(() => setPoke(null), dizzy ? TIMING.dizzy : 180);
  };

  return (
    <svg
      ref={root}
      className="mascot"
      viewBox={`${-RX - 6} ${-RY - 26} ${(RX + 6) * 2} ${RY * 2 + 34}`}
      width={size}
      height={size * ((RY * 2 + 34) / ((RX + 6) * 2))}
      aria-hidden="true"
      onPointerEnter={() => setHover(true)}
      onPointerLeave={() => setHover(false)}
      onPointerDown={poked}
    >
      <defs>
        <linearGradient id={`${id}-body`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.22" />
          <stop offset="0.55" stopColor="#ffffff" stopOpacity="0" />
          <stop offset="1" stopColor="#000000" stopOpacity="0.18" />
        </linearGradient>
        <clipPath id={`${id}-clip`}>
          <path d={bodyPath(N, RX, RY)} />
        </clipPath>
      </defs>

      {/* Glöd på golvet. Andas med kroppen. */}
      <ellipse
        ref={halo}
        className="halo"
        cx="0"
        cy={RY + 4}
        rx={RX * 0.8}
        ry="7"
        fill={face.glow || 'transparent'}
      />

      {/* Prickmolnet: snurrar sakta vid "tänker" och "klart". */}
      <g ref={dust} className="dust">
        {[0, 60, 120, 180, 240, 300].map((deg) => {
          const rad = (deg * Math.PI) / 180;
          return (
            <circle
              key={deg}
              cx={(Math.cos(rad) * (RX + 10)).toFixed(1)}
              cy={(Math.sin(rad) * (RY + 10)).toFixed(1)}
              r="2.4"
              fill={accent}
            />
          );
        })}
      </g>

      <g ref={body} className="body">
        {worn?.back}

        <path d={bodyPath(N, RX, RY)} fill={accent} />
        <path d={bodyPath(N, RX, RY)} fill={`url(#${id}-body)`} />

        {/* Ansiktet ligger i skugga. Bara ögonen och munnen syns. */}
        <path d={bodyPath(N, 41, 24)} transform="translate(0 -3)" fill="#0b0c0f" fillOpacity="0.88" />

        <g className="cheeks" opacity={face.cheeks}>
          <circle cx={-27} cy="7" r="7" fill="#ffffff" opacity="0.22" />
          <circle cx={27} cy="7" r="7" fill="#ffffff" opacity="0.22" />
        </g>

        <g ref={eyes} className="eyes">
          <ellipse cx={-14} cy={-4} rx="6.3" ry="8.7" transform={`rotate(${-face.eyeTilt})`} />
          <ellipse cx={14} cy={-4} rx="6.3" ry="8.7" transform={`rotate(${face.eyeTilt})`} />
        </g>

        {worn?.front}

        {/* Trenchcoaten: rocken, de uppfällda slagen och slipsen. */}
        <g clipPath={`url(#${id}-clip)`}>
          <path d="M-52 16Q-26 21 0 40Q26 21 52 16V44H-52Z" fill="#23262d" />
        </g>
        <path d="M-3.5 25H3.5L5 38L0 41L-5 38Z" fill="#8f2f35" />
        <g fill="#343841" stroke="#d9dce3" strokeOpacity="0.32" strokeWidth="1.2" strokeLinejoin="round">
          <path d="M-54 5Q-40 19 -4 25L-13 41Q-46 42 -52 27Z" />
          <path d="M54 5Q40 19 4 25L13 41Q46 42 52 27Z" />
        </g>

        {face.mouth !== 'none' && <path className="mouth" d={mouthPath(face.mouth)} />}
      </g>
    </svg>
  );
}

/** Blinkningar kommer oregelbundet; en jämn takt ser mekanisk ut. */
function gap(): number {
  return TIMING.blinkGapMin + Math.random() * (TIMING.blinkGapMax - TIMING.blinkGapMin);
}
