/**
 * The trailer. Every frame is a function of the time only, so it can be rendered frame by frame:
 * `window.frame(seconds)` draws one. Open the page with ?spela to watch it without sound.
 */
import { useLayoutEffect, useRef } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';

import { Mascot } from '../src/figure/Mascot';
import type { AccessoryKind } from '../src/figure/accessories';
import type { FaceName } from '../src/figure/face';
import dokument from './bilder/dokument.png';
import kod from './bilder/kod.png';
import mail from './bilder/mail.png';
import svar from './bilder/svar.png';
import webb from './bilder/webb.png';

export const LENGTH = 38;
const BEAT = 0.5;
const GOLD = '#c9a227';

const clamp = (x: number) => Math.min(1, Math.max(0, x));
const between = (t: number, a: number, b: number) => clamp((t - a) / (b - a));
const out = (x: number) => 1 - (1 - x) ** 4;
const back = (x: number) => 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2;
const mix = (a: number, b: number, x: number) => a + (b - a) * x;
/** 1 on the beat, then falling. */
const pulse = (t: number) => (1 - ((t / BEAT) % 1)) ** 3;

/** Text that slams in, and then drifts slowly closer. */
function Slam({ t, at, size, children, style }: { t: number; at: number; size: number; children: ReactNode; style?: CSSProperties }) {
  const x = out(between(t, at, at + 0.28));
  if (t < at) return null;
  return (
    <div className="big" style={{ fontSize: size, opacity: x, transform: `scale(${mix(1.9, 1, x) + (t - at) * 0.02})`, filter: x < 1 ? `blur(${(1 - x) * 18}px)` : undefined, ...style }}>
      {children}
    </div>
  );
}

function Sea({ t }: { t: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useLayoutEffect(() => {
    const c = canvas.current!.getContext('2d')!;
    const beat = t >= 4 && t < 36 ? pulse(t) : 0;
    const sky = c.createRadialGradient(960, 430, 60, 960, 520, 1250);
    sky.addColorStop(0, `rgb(${28 + beat * 16} ${62 + beat * 20} ${116 + beat * 26})`);
    sky.addColorStop(0.55, '#0a1a35');
    sky.addColorStop(1, '#040912');
    c.fillStyle = sky;
    c.fillRect(0, 0, 1920, 1080);
    for (let i = 0; i < 90; i++) {
      const seed = Math.abs(Math.sin(i * 91.7) * 9973) % 1;
      const seed2 = Math.abs(Math.sin(i * 37.3) * 7919) % 1;
      const y = 1100 - ((seed2 * 1150 + t * (30 + seed * 90)) % 1150);
      c.fillStyle = `rgba(240 200 90 / ${0.12 + 0.4 * seed * (0.6 + 0.4 * Math.sin(t * 3 + i))})`;
      c.beginPath();
      c.arc(seed * 1960 + Math.sin(t + i) * 22, y, 1.5 + seed2 * 5, 0, 7);
      c.fill();
    }
    for (let w = 0; w < 5; w++) {
      c.beginPath();
      c.moveTo(0, 1080);
      for (let x = 0; x <= 1920; x += 16)
        c.lineTo(x, 890 + w * 42 + Math.sin(x / (210 + w * 34) + t * (1.5 + w * 0.3) + w * 2) * (20 + beat * 14));
      c.lineTo(1920, 1080);
      c.fillStyle = `rgba(${10 + w * 4} ${34 + w * 7} ${72 + w * 10} / 0.55)`;
      c.fill();
      c.strokeStyle = `rgba(227 199 102 / ${0.1 + w * 0.07 + beat * 0.14})`;
      c.lineWidth = 2.5;
      c.stroke();
    }
  });
  return <canvas ref={canvas} width={1920} height={1080} className="fill" />;
}

const Max = ({ size, face, hat = 'captain-cap', accent = GOLD }: { size: number; face: FaceName; hat?: AccessoryKind; accent?: string }) => (
  <Mascot accent={accent} accessory={hat} face={face} size={size} interactive={false} />
);

function Opening({ t }: { t: number }) {
  const lines: [number, ReactNode, number][] = [
    [0, 'Tänk dig', 210],
    [1, <>en <span className="gold">egen AI</span></>, 250],
    [2, 'som bor', 210],
    [3, <span className="gold">hemma hos dig.</span>, 230],
  ];
  const now = lines.filter(([at]) => t >= at).at(-1)!;
  return <div className="fill mid"><Slam key={now[0]} t={t} at={now[0]} size={now[2]}>{now[1]}</Slam></div>;
}

function Entrance({ t }: { t: number }) {
  const fall = between(t, 0, 0.35);
  const squash = Math.exp(-Math.max(0, t - 0.35) * 5) * Math.sin(Math.max(0, t - 0.35) * 22) * 0.24;
  const aside = out(between(t, 0.95, 1.4));
  return (
    <div className="fill">
      <div style={{ position: 'absolute', left: mix(960, 480, aside), top: 520, transform: `translate(-50%, -50%) translateY(${(fall ** 2 - 1) * 1000}px) scale(${1 + squash}, ${1 - squash})`, transformOrigin: '50% 90%' }}>
        <Max size={620} face={t < 0.35 ? 'dizzy' : t < 0.9 ? 'squish' : 'waving'} />
      </div>
      <div style={{ position: 'absolute', left: 880, top: 330, width: 1000 }}>
        <Slam t={t} at={1} size={200} style={{ transformOrigin: '0 50%', whiteSpace: 'nowrap' }}><span className="gold">MAX</span> Lite</Slam>
        <Slam t={t} at={2} size={58} style={{ transformOrigin: '0 50%', marginTop: 44, fontFamily: 'Segoe UI', fontWeight: 600, letterSpacing: 0, lineHeight: 1.3 }}>
          På en Jetson Orin Nano.<br />Eller en USB-sticka.
        </Slam>
      </div>
    </div>
  );
}

function Feature({ t, title, sub, face, children }: { t: number; title: [ReactNode, ReactNode]; sub: string; face: FaceName; children: ReactNode }) {
  return (
    <div className="fill">
      <div className="fill" style={{ perspective: 2000 }}>{children}</div>
      <div style={{ position: 'absolute', left: 90, top: 235, width: 760 }}>
        <Slam t={t} at={0.1} size={112} style={{ transformOrigin: '0 50%', whiteSpace: 'nowrap' }}>{title[0]}</Slam>
        <Slam t={t} at={0.6} size={112} style={{ transformOrigin: '0 50%', whiteSpace: 'nowrap', marginTop: 14 }}><span className="gold" style={{ paddingBottom: 20 }}>{title[1]}</span></Slam>
        <div style={{ fontSize: 45, fontWeight: 600, marginTop: 42, color: '#c9d6ea', opacity: between(t, 1.1, 1.4), transform: `translateX(${(1 - out(between(t, 1.1, 1.5))) * -80}px)` }}>{sub}</div>
      </div>
      <div style={{ position: 'absolute', left: 130, top: 690, transform: `translateY(${(1 - back(between(t, 0.2, 0.7))) * 500 - pulse(t) * 16}px)` }}>
        <Max size={270} face={face} />
      </div>
    </div>
  );
}

/** A picture of the app, flying in at an angle and then moving in on (x, y). */
function Shot({ t, src, x = 0, y = 0, zoom = 1.12 }: { t: number; src: string; x?: number; y?: number; zoom?: number }) {
  const come = out(between(t, 0, 0.7));
  const near = between(t, 0.7, 4);
  return (
    <div className="shot" style={{ left: 850, top: 200, width: 1010, height: 640, transform: `translateX(${(1 - come) * 1300}px) rotateY(${mix(-55, -13, come) + near * 7}deg) rotateX(${mix(18, 4, come)}deg) scale(${1 + near * 0.05})` }}>
      <img src={src} style={{ transformOrigin: `${x}% ${y}%`, transform: `scale(${mix(zoom, zoom * 1.05, near)})` }} />
    </div>
  );
}

/** The right-hand panel of the app only. */
function Panel({ t, at, src, left, turn, tall }: { t: number; at: number; src: string; left: number; turn: number; tall: number }) {
  const come = back(between(t, at, at + 0.55));
  return (
    <div className="shot" style={{ left, top: 130, width: 490, height: 780, opacity: between(t, at, at + 0.15), transform: `translateY(${(1 - come) * 700}px) rotateY(${turn + (t - at) * 2.5}deg) rotateZ(${turn / 5}deg)` }}>
      <img src={src} style={{ width: 1180, marginLeft: -691, marginTop: tall }} />
    </div>
  );
}

function Promise_({ t }: { t: number }) {
  const cards: [number, string, string, string, string][] = [
    [0, '0', 'moln', '#c9a227', '#0a1424'],
    [1, '0', 'telemetri', '#1d4c86', '#fff'],
    [2, '100 %', 'hemma hos dig', '#f5f7fa', '#0b1f3a'],
  ];
  return (
    <>
      {cards.filter(([at]) => t >= at).map(([at, number, word, back_, ink]) => {
        const x = out(between(t, at, at + 0.3));
        return (
          <div key={at} className="fill mid" style={{ background: back_, color: ink, clipPath: `circle(${x * 125}% at 50% 50%)` }}>
            <div>
              <Slam t={t} at={at} size={440}>{number}</Slam>
              <Slam t={t} at={at + 0.15} size={130} style={{ marginTop: 10 }}>{word}</Slam>
            </div>
          </div>
        );
      })}
    </>
  );
}

const LOOKS: [AccessoryKind, string, FaceName][] = [
  ['sailor-cap', '#2f6f9f', 'waving'], ['crown', '#7a4f9f', 'done'], ['space-helmet', '#2f9f94', 'hover'], ['straw-hat', '#9f6f2f', 'idle'],
  ['santa-hat', '#3f8f5f', 'waving'], ['knit-cap', '#9f4f6f', 'done'], ['iron-hat', '#5f6f8f', 'squish'], ['captain-cap', '#c9a227', 'waving'],
];

function Dress({ t }: { t: number }) {
  const n = Math.min(LOOKS.length - 1, Math.floor(t / 0.4));
  const since = t - n * 0.4;
  const [hat, accent, face] = LOOKS[n]!;
  const hop = 1 + Math.exp(-since * 9) * 0.22;
  return (
    <div className="fill" style={{ background: `radial-gradient(circle at 50% 45%, ${accent}, ${accent}30 60%, transparent 85%)` }}>
      <div className="fill mid" style={{ alignItems: 'flex-start', paddingTop: 70 }}><Slam t={t} at={0} size={130}>Gör den till din.</Slam></div>
      <div className="fill mid" style={{ paddingTop: 200, transform: `scale(${hop}) rotate(${(n % 2 ? 1 : -1) * Math.exp(-since * 7) * 9}deg)` }}><Max size={640} face={face} hat={hat} accent={accent} /></div>
    </div>
  );
}

function End({ t }: { t: number }) {
  return (
    <div className="fill mid" style={{ flexDirection: 'column', opacity: 1 - between(t, 5.3, 5.9) }}>
      <div style={{ transform: `scale(${back(between(t, 0, 0.5))})`, height: 330, marginBottom: 20 }}><Max size={390} face={t > 2.5 && t < 3.1 ? 'done' : 'waving'} /></div>
      <Slam t={t} at={0.25} size={190}><span className="gold">MAX</span> Lite</Slam>
      <Slam t={t} at={1} size={60} style={{ marginTop: 34, fontFamily: 'Segoe UI', fontWeight: 600, letterSpacing: 0 }}>Din egen assistent. Gratis och öppen källkod.</Slam>
      <div style={{ marginTop: 50, padding: '18px 46px 24px', borderRadius: 99, background: GOLD, color: '#0a1424', fontSize: 50, fontWeight: 700, opacity: between(t, 1.5, 1.7), transform: `scale(${back(between(t, 1.5, 1.95)) + pulse(t) * 0.025})` }}>github.com/gunler/max-lite</div>
      <div style={{ position: 'absolute', bottom: 34, fontSize: 25, color: '#b8c6dc', opacity: between(t, 2, 2.4) }}>Innehållet i skärmbilderna är påhittat.</div>
    </div>
  );
}

const CUTS = [8, 12, 16, 20, 24, 28, 32];

function Film({ t }: { t: number }) {
  const hit = t >= 4.35 ? Math.exp(-(t - 4.35) * 7) * 26 : 0;
  const flash = Math.max(...[4.35, 24, 28, 32].map((c) => (t >= c ? 1 - between(t, c, c + 0.3) : 0)));
  const cut = CUTS.find((c) => Math.abs(t - c) < 0.25);
  return (
    <div className="fill" style={{ transform: `translate(${Math.sin(t * 91) * hit}px, ${Math.cos(t * 77) * hit}px)` }}>
      <Sea t={t} />
      {t < 4 && <Opening t={t} />}
      {t >= 4 && t < 8 && <Entrance t={t - 4} />}
      {t >= 8 && t < 12 && <Feature t={t - 8} title={['Läser dina', 'dokument.']} sub="Och visar källan till svaret." face="working"><Shot t={t - 8} src={dokument} x={86} y={9} zoom={1.6} /></Feature>}
      {t >= 12 && t < 16 && <Feature t={t - 12} title={['Söker på', 'webben.']} sub="Bara när du slår på det." face="hover"><Shot t={t - 12} src={webb} x={86} y={7} zoom={1.62} /></Feature>}
      {t >= 16 && t < 20 && <Feature t={t - 16} title={['Läser mailen.', 'Skriver svar.']} sub="Du bestämmer vad som skickas." face="thinking">
        <Panel t={t - 16} at={0} src={mail} left={890} turn={-9} tall={0} /><Panel t={t - 16} at={1} src={svar} left={1400} turn={4} tall={-140} /></Feature>}
      {t >= 20 && t < 24 && <Feature t={t - 20} title={['Skriver kod.', 'Kör den.']} sub="I en sandlåda utan nätverk." face="done"><Shot t={t - 20} src={kod} x={86} y={7} zoom={1.62} /></Feature>}
      {t >= 24 && t < 28 && <Promise_ t={t - 24} />}
      {t >= 28 && t < 32 && <Dress t={t - 28} />}
      {t >= 32 && <End t={t - 32} />}
      {cut !== undefined && [GOLD, '#f7dc7a', '#1d4c86'].map((color, i) => (
        <div key={color} style={{ position: 'absolute', top: -100, height: 1300, width: 2700 - i * 500, left: mix(-3300, 2500, between(t, cut - 0.25 + i * 0.02, cut + 0.23 + i * 0.01)) + i * 250, background: color, transform: 'skewX(-18deg)' }} />
      ))}
      <div className="fill" style={{ background: '#fff', opacity: flash * 0.75 }} />
      <div className="fill" style={{ background: '#000', opacity: between(t, 37.4, 37.95) }} />
    </div>
  );
}

const root = createRoot(document.getElementById('film')!);
const frame = (t: number) => flushSync(() => root.render(<Film t={t} />));
Object.assign(window, { frame, LENGTH });
frame(0);
if (location.search === '?spela') {
  const start = performance.now();
  const next = () => { frame(((performance.now() - start) / 1000) % LENGTH); requestAnimationFrame(next); };
  next();
}
