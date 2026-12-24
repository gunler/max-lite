import { useCallback, useEffect, useState } from 'react';

import { api, words } from './api';
import type { Inbox, Mail } from './api';

const BUSY_MS = 3_000;
const CALM_MS = 60_000;

/** The user asked to be reminded, and it is time. */
export const isDue = (m: Mail, now = Date.now()) => m.remind !== null && m.remind * 1000 <= now;
/** Put aside until later, so it does not wait for the user now. */
export const isLater = (m: Mail, now = Date.now()) => m.remind !== null && m.remind * 1000 > now;
export const isWaiting = (m: Mail, now = Date.now()) =>
  !m.done && !isLater(m, now) && (isDue(m, now) || m.need === 'svara' || m.need === 'göra');

/** The inbox on Gmail. The server fetches and sorts it, and this only looks at what is there. */
export function useMail() {
  const [inbox, setInbox] = useState<Inbox | null>(null);
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);
  const account = inbox?.account ?? null;
  const working = account !== null && ((inbox?.left ?? 0) > 0 || (!account.checked && !account.problem));

  const load = useCallback(() => api.inbox().then(setInbox, () => undefined), []);

  useEffect(() => {
    void load();
    const shown = () => {
      if (document.visibilityState === 'visible') void load();
    };
    document.addEventListener('visibilitychange', shown);
    return () => document.removeEventListener('visibilitychange', shown);
  }, [load]);
  useEffect(() => {
    if (account === null) return;
    const timer = setInterval(() => document.visibilityState === 'visible' && void load(), working ? BUSY_MS : CALM_MS);
    return () => clearInterval(timer);
  }, [account === null, working, load]);

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setProblem('');
    setBusy(true);
    try {
      await action();
      return true;
    } catch (error) {
      setProblem(words(error));
      return false;
    } finally {
      await load();
      setBusy(false);
    }
  }

  return {
    inbox,
    problem,
    busy,
    load,
    /** How many mails wait for the user. */
    waiting: inbox?.mails.filter((m) => isWaiting(m)).length ?? 0,
    connect: (address: string, password: string) => run(() => api.connectMail(address, password)),
    disconnect: () => run(api.disconnectMail),
    check: () => run(api.checkMail),
  };
}
