import { useCallback, useEffect, useRef, useState } from 'react';

import { api, words } from './api';
import type { Profile } from './api';

const RETRY_MS = 4_000;

/** Who the assistant is. Null until known: then nothing may ask for a first start. */
export function useProfile(paired: boolean) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [problem, setProblem] = useState('');
  const saving = useRef(Promise.resolve());
  /** Raised at every change here, so an older answer cannot undo it. */
  const version = useRef(0);

  const load = useCallback(async () => {
    const asked = version.current;
    const now = await api.profile();
    if (version.current === asked) setProfile(now);
  }, []);

  useEffect(() => {
    if (!paired) return;
    let timer = 0;
    let gone = false;
    const check = () => {
      clearTimeout(timer);
      if (document.visibilityState === 'hidden') return;
      load().catch(() => {
        if (!gone) timer = window.setTimeout(check, RETRY_MS);
      });
    };
    check();
    // It may have been changed on another device.
    document.addEventListener('visibilitychange', check);
    return () => {
      gone = true;
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', check);
    };
  }, [paired, load]);

  const show = useCallback((next: Profile) => {
    version.current += 1;
    setProfile(next);
  }, []);

  /** Shows the change at once and saves in the order the choices were made. */
  function change(more: Partial<Profile>) {
    if (!profile) return;
    const next = { ...profile, ...more };
    show(next);
    setProblem('');
    saving.current = saving.current.then(async () => {
      try {
        await api.saveProfile(next);
      } catch (error) {
        setProblem(words(error));
        await load().catch(() => {});
      }
    });
  }

  return { profile, problem, show, change };
}
