import type { Job, TurnState } from './api';
import type { FaceName } from './figure/face';

/** What the figure shows. Always something that is really going on. */
export type Mood =
  | 'waking'
  | 'asleep'
  | 'resting'
  | 'listening'
  | 'reading'
  | 'searching'
  | 'mailing'
  | 'browsing'
  | 'looking'
  | 'queued'
  | 'thinking'
  | 'writing'
  | 'running'
  | 'working'
  | 'told'
  | 'done'
  | 'error';

export const MOODS: Record<Mood, { face: FaceName; says: string }> = {
  waking: { face: 'sleeping', says: 'Smyger fram …' },
  asleep: { face: 'sleeping', says: 'Ligger lågt. Modellen svarar inte.' },
  resting: { face: 'idle', says: 'Redo för uppdrag' },
  listening: { face: 'waving', says: 'Lyssnar' },
  reading: { face: 'working', says: 'Läser' },
  mailing: { face: 'thinking', says: 'Läser mailen' },
  searching: { face: 'thinking', says: 'Spanar i dokumenten' },
  browsing: { face: 'thinking', says: 'Spanar på webben' },
  looking: { face: 'thinking', says: 'Granskar bilden' },
  queued: { face: 'waiting', says: 'Väntar på sin tur' },
  thinking: { face: 'thinking', says: 'Tänker' },
  writing: { face: 'working', says: 'Skriver' },
  running: { face: 'working', says: 'Kör koden' },
  working: { face: 'working', says: 'Jobbar i det fördolda' },
  told: { face: 'done', says: 'Ett uppdrag är klart!' },
  done: { face: 'done', says: 'Uppdrag slutfört' },
  error: { face: 'error', says: 'Något gick snett' },
};

export type ModelState = 'ready' | 'loading' | 'down' | 'unset' | 'unknown';

export function moodFor(now: {
  model: ModelState;
  turn: TurnState | null;
  after: 'done' | 'error' | null;
  typing: boolean;
  /** Code runs in the sandbox. */
  running: boolean;
  /** A long job goes on. */
  working: boolean;
  /** A job was finished just now. */
  told: boolean;
  /** A document is being read in the background. */
  reading: boolean;
}): Mood {
  if (now.turn) return now.turn;
  if (now.running) return 'running';
  if (now.after) return now.after;
  if (now.model === 'loading') return 'waking';
  if (now.model === 'down' || now.model === 'unset') return 'asleep';
  if (now.told) return 'told';
  if (now.typing) return 'listening';
  if (now.working) return 'working';
  return now.reading ? 'reading' : 'resting';
}

export function jobWords(job: Job): string {
  if (job.state === 'waiting') return 'Väntar på sin tur';
  if (job.state === 'done') return 'Klart';
  if (job.state === 'error') return job.problem;
  if (job.kind === 'research') {
    if (!job.total) return 'Planerar sökningen';
    return job.done + 1 < job.total ? `Söker och läser, del ${job.done} av ${job.total - 2}` : 'Skriver rapporten';
  }
  if (!job.total) return 'Tänker';
  // The last step puts the parts together.
  return job.done + 1 < job.total ? `Läser del ${job.done + 1} av ${job.total - 1}` : 'Skriver sammanfattningen';
}
