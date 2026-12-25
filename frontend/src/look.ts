import type { Profile } from './api';
import type { AccessoryKind } from './figure/accessories';

/** Shown before the device is paired, and until the real profile has arrived. */
export const DEFAULT_PROFILE: Profile = {
  name: 'MAX 007',
  accent: '#4a505c',
  accessory: 'incognito',
  tone: 'varm',
  chosen: true,
};

/** Coat colours. Muted, so that nobody turns around. */
export const COLOURS = [
  ['#4a505c', 'Grafit'],
  ['#a98a5b', 'Trenchcoat'],
  ['#34507d', 'Midnatt'],
  ['#7f8a99', 'Dimma'],
  ['#35705c', 'Flaskgrön'],
  ['#8d3a47', 'Vinröd'],
  ['#65487f', 'Plommon'],
  ['#2f7f86', 'Petrol'],
] as const;

export const ACCESSORY_NAMES: Record<AccessoryKind, string> = {
  none: 'Ingen',
  incognito: 'Inkognito',
  fedora: 'Filthatt',
  shades: 'Solglasögon',
  bowler: 'Plommonstop',
  'flat-cap': 'Keps',
  balaclava: 'Rånarluva',
  'false-moustache': 'Lösmustasch',
  monocle: 'Monokel',
  headphones: 'Avlyssning',
  'night-vision': 'Mörkerkikare',
};

export const TONES: Record<Profile['tone'], { name: string; sample: string }> = {
  varm: { name: 'Varm', sample: 'Bra att du kom till mig. Så här ligger det till.' },
  saklig: { name: 'Saklig', sample: 'Svaret är 42.' },
  lekfull: { name: 'Lekfull', sample: 'Håll i hatten, nu blir det svar!' },
  larare: { name: 'Lärare', sample: 'Vi tar det steg för steg.' },
};
