/**
 * Design-tokens som bara JS kan läsa: fjädrar och botfärger.
 *
 * CSS kan inte räkna fjädrar, och animationsbiblioteket läser inte
 * CSS-variabler. Därför ligger rörelsen här och färger och mått i
 * `styles/tokens.css` — en källa per konsument, med samma namn på båda
 * sidor.
 *
 * Värdena kommer ur designprompten: stiffness ~300, damping ~22 som
 * grund, öppning ~0,45 s med lätt överskjutning, kort som poppar ut
 * 0,96 → 1,0 med glöd på ~0,3 s.
 */

/** Fjädrar, i animationsbibliotekets egna termer. */
export const SPRING = {
  /** Öns morfning mellan tillstånd: bredd, höjd och radie samtidigt. */
  island: { type: 'spring', stiffness: 300, damping: 22 },
  /** Öppna och stänga: något mjukare, med lätt överskjutning. */
  open: { type: 'spring', stiffness: 240, damping: 19 },
  /** Kort som poppar ut ur listan. Kort och bestämd. */
  pop: { type: 'spring', stiffness: 420, damping: 26 },
  /** Karaktärens rörelser: mjukast av dem. */
  character: { type: 'spring', stiffness: 180, damping: 18 },
} as const;

/** Tider i millisekunder för det som inte är fjädrar. */
export const TIMING = {
  /** En blinkning. */
  blink: 135,
  /** Mellan blinkningar — slumpas i intervallet. */
  blinkGapMin: 3000,
  blinkGapMax: 7000,
  /** Andningscykel: in och ut. */
  breath: 3500,
  /** Glöd som tonar in runt det som väntar på svar. */
  glow: 300,
  /** Yr efter tre snabba klick. */
  dizzy: 2500,
} as const;

/** Hur mycket karaktären andas: skala 1,00 → 1,03. */
export const BREATH_SCALE = 1.03;

/**
 * Botfärger. Första fyra är exempelbotarnas nuvarande färger, så de
 * behåller sitt utseende; resten är nya och valda för att gå att skilja
 * åt både mot öns nära-svarta botten och på en ljus panel.
 */
export const BOT_ACCENTS = [
  '#2f6f9f', // Postmästaren: blå
  '#7a4f9f', // Labbstöd: lila
  '#3f8f5f', // Sammanställaren: grön
  '#9f6f2f', // Spanaren: amber
  '#c9a227', // MAX: guld
  '#2f9f94', // turkos
  '#9f4f6f', // rosa
  '#5f6f8f', // skiffer
] as const;

/**
 * Färgen en ny bot får. Samma id ger alltid samma färg, så den inte
 * hoppar mellan omstarter, och `taken` gör att två botar i samma lista
 * helst inte blir lika.
 */
export function accentFor(id: string, taken: readonly string[] = []): string {
  const free = BOT_ACCENTS.filter((one) => !taken.includes(one));
  const palette = free.length > 0 ? free : BOT_ACCENTS;
  let sum = 0;
  for (const ch of id) sum = (sum * 31 + ch.charCodeAt(0)) % 100000;
  return palette[sum % palette.length] as string;
}

/**
 * Sant när rörelsen ska vara avstängd.
 *
 * Windows inställning gäller som standard, men Per kan välja för hand i
 * båda riktningarna — ön andas mitt över skrivbordet och kan störa i en
 * lektion även när Windows tillåter animeringar. Valet står som
 * `data-motion` på <html> och skrivs av `lib/motion.ts`; att läsa
 * attributet i stället för lagringen håller det här lagret fritt från
 * appens moduler, och CSS ser samma sak.
 */
export function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined') return false;
  const choice = document.documentElement.dataset.motion;
  if (choice === 'calm') return true;
  if (choice === 'full') return false;
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/**
 * Fjädern att faktiskt använda. Vid reducerad rörelse blir allt ett hopp
 * i stället: läget ska ändras, men inte röra sig dit.
 *
 * `calm` går att skicka in från en komponent som redan följer
 * inställningen (`useCalm`), så den renderas om när den ändras.
 */
export function motionFor<T extends object>(
  spring: T,
  calm = prefersReducedMotion(),
): T | { duration: 0 } {
  return calm ? { duration: 0 } : spring;
}
