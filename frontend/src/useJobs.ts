import { useCallback, useEffect, useRef, useState } from 'react';

import { ApiError, api, words } from './api';
import type { Job } from './api';

const BUSY_MS = 3_000;
/** Another device may have started one. */
const CALM_MS = 30_000;
/** How long the figure tells that a job is done. */
const TELL_MS = 5_000;

/** Long work in the background, and what came of it until the user has seen it. */
export function useJobs() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [problem, setProblem] = useState('');
  const [told, setTold] = useState(false);
  const running = useRef(new Set<string>());
  const busy = jobs.some((j) => j.state === 'waiting' || j.state === 'running');

  const show = useCallback((now: Job[]) => {
    // Only what was seen running here is news. The rest was done before the page was opened.
    if (now.some((j) => j.state === 'done' && running.current.has(j.id))) setTold(true);
    running.current = new Set(now.filter((j) => j.state === 'waiting' || j.state === 'running').map((j) => j.id));
    setJobs(now);
  }, []);
  const load = useCallback(() => api.jobs().then(show, () => undefined), [show]);

  useEffect(() => {
    void load();
    const shown = () => {
      if (document.visibilityState === 'visible') void load();
    };
    document.addEventListener('visibilitychange', shown);
    return () => document.removeEventListener('visibilitychange', shown);
  }, [load]);
  useEffect(() => {
    // Goes on in a hidden tab, so its title can tell when a job is done.
    const timer = setInterval(() => void load(), busy ? BUSY_MS : CALM_MS);
    return () => clearInterval(timer);
  }, [busy, load]);
  useEffect(() => {
    if (!told) return;
    const timer = setTimeout(() => setTold(false), TELL_MS);
    return () => clearTimeout(timer);
  }, [told]);

  const run = useCallback(
    async (action: () => Promise<unknown>) => {
      setProblem('');
      try {
        await action();
      } catch (error) {
        // Taken off the list on another device: the new list says it all.
        if (!(error instanceof ApiError && error.status === 404)) setProblem(words(error));
      }
      await load();
    },
    [load],
  );
  const remove = useCallback((id: string) => run(() => api.removeJob(id)), [run]);

  return {
    jobs,
    problem,
    told,
    current: jobs.find((j) => j.state === 'running') ?? null,
    load,
    remove,
    retry: (id: string) => run(() => api.retryJob(id)),
    summarize: (document: string) => run(() => api.summarize(document)),
  };
}
