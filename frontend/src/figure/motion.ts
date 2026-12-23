/**
 * Reducerad rörelse.
 *
 * Windows har en egen inställning (Hjälpmedel > Visuella effekter >
 * Animeringseffekter) och den gäller som standard. Men ön andas och
 * morfar mitt över skrivbordet, och det kan störa i en lektion även när
 * Windows tillåter animeringar — därför går det att välja för hand här
 * också, i båda riktningarna.
 *
 * Valet skrivs som `data-motion` på <html>. Då ser både CSS och JS samma
 * sak: CSS kan inte läsa localStorage, och mediafrågan kan inte se ett
 * eget val. `prefersReducedMotion` i design/tokens.ts läser attributet.
 */

import { useEffect, useState } from 'react';

export type MotionChoice =
  /** Följ Windows. Standard. */
  | 'system'
  /** Alltid stilla: inga fjädrar, ingen andning, inga blinkningar. */
  | 'calm'
  /** Alltid full rörelse, även när Windows ber om mindre. */
  | 'full';

const KEY = 'max-motion';

/** Händelsen som säger till de andra komponenterna i samma fönster. */
const CHANGED = 'max-motion-changed';

const QUERY = '(prefers-reduced-motion: reduce)';

export function stored(): MotionChoice {
  try {
    const value = localStorage.getItem(KEY);
    if (value === 'system' || value === 'calm' || value === 'full') return value;
  } catch {
    // Blockerad lagring: Windows inställning gäller.
  }
  return 'system';
}

export function apply(choice: MotionChoice): void {
  const root = document.documentElement;
  if (choice === 'system') {
    delete root.dataset.motion;
  } else {
    root.dataset.motion = choice;
  }
}

export function choose(choice: MotionChoice): void {
  try {
    localStorage.setItem(KEY, choice);
  } catch {
    // Går inte att spara: valet gäller ändå tills fönstret stängs.
  }
  apply(choice);
  window.dispatchEvent(new Event(CHANGED));
}

/** Körs före första renderingen, så inget rör sig på vägen in. */
export function start(): void {
  apply(stored());
}

/** Sant när rörelsen ska vara avstängd just nu. */
export function calm(): boolean {
  if (typeof window === 'undefined') return false;
  const choice = stored();
  if (choice === 'calm') return true;
  if (choice === 'full') return false;
  return window.matchMedia(QUERY).matches;
}

/**
 * Samma svar som `calm()`, men komponenten renderas om när det ändras —
 * både när Per byter i inställningarna och när Windows byter under
 * fötterna på oss.
 */
export function useCalm(): boolean {
  const [still, setStill] = useState(calm);

  useEffect(() => {
    const update = () => setStill(calm());
    const media = window.matchMedia(QUERY);
    media.addEventListener('change', update);
    window.addEventListener(CHANGED, update);
    // Det andra fönstret skriver samma nyckel; storage-händelsen kommer dit.
    window.addEventListener('storage', update);
    update();
    return () => {
      media.removeEventListener('change', update);
      window.removeEventListener(CHANGED, update);
      window.removeEventListener('storage', update);
    };
  }, []);

  return still;
}
