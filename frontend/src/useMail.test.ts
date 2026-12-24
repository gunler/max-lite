import { describe, expect, it } from 'vitest';

import type { Mail } from './api';
import { isDue, isLater, isWaiting } from './useMail';

const NOW = 1_800_000_000_000;
const mail = (more: Partial<Mail>) => ({ need: 'läsa', done: false, remind: null, ...more }) as Mail;

describe('which mails wait for the user', () => {
  it('follows the need until it is done', () => {
    expect(isWaiting(mail({ need: 'svara' }), NOW)).toBe(true);
    expect(isWaiting(mail({ need: 'svara', done: true }), NOW)).toBe(false);
    expect(isWaiting(mail({}), NOW)).toBe(false);
  });
  it('is quiet until the reminder is due', () => {
    const later = mail({ need: 'göra', remind: NOW / 1000 + 60 });
    expect([isWaiting(later, NOW), isLater(later, NOW), isDue(later, NOW)]).toEqual([false, true, false]);
    const due = mail({ remind: NOW / 1000 - 60 });
    expect([isWaiting(due, NOW), isLater(due, NOW), isDue(due, NOW)]).toEqual([true, false, true]);
  });
});
