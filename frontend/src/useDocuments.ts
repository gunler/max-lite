import { useCallback, useEffect, useState } from 'react';

import { ApiError, api, words } from './api';
import type { Document } from './api';

const POLL_MS = 1_500;

/** The library. Asks again while something is being read. */
export function useDocuments() {
  const [documents, setDocuments] = useState<Document[] | null>(null);
  const [problem, setProblem] = useState('');
  const busy = documents?.some((d) => d.state === 'waiting' || d.state === 'reading') ?? false;

  const load = useCallback(
    () => api.documents().then(setDocuments, (error: unknown) => setProblem(words(error))),
    [],
  );

  useEffect(() => {
    void load();
    const shown = () => {
      if (document.visibilityState === 'visible') void load();
    };
    document.addEventListener('visibilitychange', shown);
    return () => document.removeEventListener('visibilitychange', shown);
  }, [load]);

  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(timer);
  }, [busy, load]);

  async function run<T>(action: () => Promise<T>): Promise<T | null> {
    setProblem('');
    let result: T | null = null;
    try {
      result = await action();
    } catch (error) {
      // Removed on another device: the new list says it all.
      if (!(error instanceof ApiError && error.status === 404)) setProblem(words(error));
    }
    const now = await api.documents().catch(() => null);
    if (now) setDocuments(now);
    return result;
  }

  return {
    documents,
    problem,
    load,
    reading: documents?.find((d) => d.state === 'reading') ?? null,
    add: (file: File) => run(() => api.addDocument(file)),
    remove: (id: string) => run(() => api.removeDocument(id)),
    retry: (id: string) => run(() => api.retryDocument(id)),
  };
}
