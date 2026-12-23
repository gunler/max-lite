import type { Profile } from './api';
import type { AccessoryKind } from './figure/accessories';

/** Shown before the device is paired, and until the real profile has arrived. */
export const DEFAULT_PROFILE: Profile = {
  name: 'MAX Lite',
  accent: '#c9a227',
  accessory: 'sailor-cap',
  tone: 'varm',
  chosen: true,
};

/** The colours of the bots in MAX Stabsassistent. */
export const COLOURS = [
  ['#c9a227', 'Guld'],
  ['#2f6f9f', 'Blå'],
  ['#2f9f94', 'Turkos'],
  ['#3f8f5f', 'Grön'],
  ['#9f6f2f', 'Bärnsten'],
  ['#9f4f6f', 'Rosa'],
  ['#7a4f9f', 'Lila'],
  ['#5f6f8f', 'Skiffer'],
] as const;

export const ACCESSORY_NAMES: Record<AccessoryKind, string> = {
  none: 'Ingen',
  'sailor-cap': 'Sjömansmössa',
  'captain-cap': 'Kaptensmössa',
  'skipper-cap': 'Skepparmössa',
  'gold-anchor': 'Guldankare',
  'knit-cap': 'Stickad mössa',
  'straw-hat': 'Stråhatt',
  'santa-hat': 'Tomteluva',
  antenna: 'Antenn',
  'space-helmet': 'Rymdhjälm',
  'iron-hat': 'Järnhatt',
  crown: 'Krona',
};

export const TONES: Record<Profile['tone'], { name: string; sample: string }> = {
  varm: { name: 'Varm', sample: 'Vad roligt att du frågar! Så här tänker jag.' },
  saklig: { name: 'Saklig', sample: 'Svaret är 42.' },
  lekfull: { name: 'Lekfull', sample: 'Håll i mössan, nu blir det svar!' },
  larare: { name: 'Lärare', sample: 'Vi tar det steg för steg.' },
};
