import { expect, test } from 'vitest';

import { FACES } from './figure/face';
import { MOODS, jobWords, moodFor } from './mood';

const calm = { model: 'ready', turn: null, after: null, typing: false, running: false, working: false, told: false, reading: false } as const;

test('the work in progress wins over everything else', () => {
  expect(moodFor({ ...calm, turn: 'thinking', after: 'done', typing: true, model: 'down' })).toBe('thinking');
});

test('a sleeping model shows, but not over a fresh answer', () => {
  expect(moodFor({ ...calm, model: 'down', typing: true, reading: false })).toBe('asleep');
  expect(moodFor({ ...calm, model: 'loading' })).toBe('waking');
  expect(moodFor({ ...calm, model: 'down', after: 'error' })).toBe('error');
});

test('running code shows', () => {
  expect(moodFor({ ...calm, running: true, after: 'done', typing: true })).toBe('running');
});

test('a job shows behind the chat', () => {
  expect(moodFor({ ...calm, working: true })).toBe('working');
  expect(moodFor({ ...calm, working: true, typing: true })).toBe('listening');
  expect(moodFor({ ...calm, working: true, turn: 'writing' })).toBe('writing');
  expect(moodFor({ ...calm, told: true, typing: true })).toBe('told');
});

test('a job tells how far it is', () => {
  const job = { id: '', kind: 'summary', title: '', problem: 'Oj', conversation_id: '', document_id: '' } as const;
  expect(jobWords({ ...job, state: 'running', done: 0, total: 4 })).toBe('Läser del 1 av 3');
  expect(jobWords({ ...job, state: 'running', done: 2, total: 4 })).toBe('Läser del 3 av 3');
  expect(jobWords({ ...job, state: 'running', done: 3, total: 4 })).toBe('Skriver sammanfattningen');
  expect(jobWords({ ...job, state: 'running', done: 0, total: 1 })).toBe('Skriver sammanfattningen');
  expect(jobWords({ ...job, state: 'running', done: 0, total: 0 })).toBe('Tänker');
  const deep = { ...job, kind: 'research', state: 'running' } as const;
  expect(jobWords({ ...deep, done: 0, total: 0 })).toBe('Planerar sökningen');
  expect(jobWords({ ...deep, done: 1, total: 8 })).toBe('Söker och läser, del 1 av 6');
  expect(jobWords({ ...deep, done: 6, total: 8 })).toBe('Söker och läser, del 6 av 6');
  expect(jobWords({ ...deep, done: 7, total: 8 })).toBe('Skriver rapporten');
  expect(jobWords({ ...job, state: 'error', done: 0, total: 0 })).toBe('Oj');
});

test('typing makes it listen', () => {
  expect(moodFor(calm)).toBe('resting');
  expect(moodFor({ ...calm, typing: true, reading: false })).toBe('listening');
  expect(moodFor({ ...calm, model: 'unknown' })).toBe('resting');
});

test('every mood has a face', () => {
  for (const { face } of Object.values(MOODS)) expect(FACES[face]).toBeDefined();
});
