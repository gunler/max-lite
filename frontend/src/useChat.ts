import { useCallback, useEffect, useRef, useState } from 'react';

import { ApiError, api, follow, words } from './api';
import type { Memory, Message, TurnEvent, TurnState } from './api';

interface Live {
  turn: string;
  state: TurnState;
  /** The words that are searched for on the web. */
  about: string;
  text: string;
}

/** How long the figure looks happy after an answer. */
const DONE_MS = 2500;

/** The open conversation, and the answer on its way. */
export function useChat() {
  const [conversation, setConversation] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [live, setLive] = useState<Live | null>(null);
  const [after, setAfter] = useState<'done' | 'error' | null>(null);
  const [problem, setProblem] = useState('');
  const [sending, setSending] = useState(false);
  const [running, setRunning] = useState<{ message: number; code: string } | null>(null);

  const unfollow = useRef(() => {});
  /** Raised whenever another conversation is shown, so late replies are dropped. */
  const visit = useRef(0);

  useEffect(() => () => unfollow.current(), []);
  useEffect(() => {
    if (after !== 'done') return;
    const timer = setTimeout(() => setAfter(null), DONE_MS);
    return () => clearTimeout(timer);
  }, [after]);

  const leave = useCallback(() => {
    visit.current += 1;
    unfollow.current();
    setLive(null);
    setAfter(null);
    setProblem('');
    setSending(false);
    return visit.current;
  }, []);

  const startNew = useCallback(() => {
    leave();
    setConversation(null);
    setMessages([]);
  }, [leave]);

  const open = useCallback(
    async (id: string) => {
      const mine = leave();
      setConversation(id);
      setMessages([]);
      try {
        const detail = await api.conversation(id);
        if (visit.current !== mine) return;
        setMessages(detail.messages);
        if (detail.turn) listen(detail.turn, id);
      } catch (error) {
        if (visit.current === mine) setProblem(words(error));
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [leave],
  );

  function listen(turn: string, id: string) {
    unfollow.current();
    setLive({ turn, state: 'thinking', about: '', text: '' });
    const on = (event: TurnEvent) => {
      if (event.type === 'end') {
        const { message } = event;
        if (message) setMessages((all) => [...all, message]);
        setLive(null);
        setProblem(event.problem);
        setAfter(event.state === 'error' ? 'error' : event.state === 'stopped' ? null : 'done');
      } else if (event.type === 'remembered') {
        const { id, text } = event;
        setMessages((all) => {
          const question = [...all].reverse().find((m) => m.role === 'user');
          // Already there when the page was opened in the middle of the answer.
          if (!question || question.remembered.some((m) => m.id === id)) return all;
          const more = { ...question, remembered: [...question.remembered, { id, text }] };
          return all.map((m) => (m === question ? more : m));
        });
      } else {
        setLive((now) =>
          now && event.type === 'text'
            ? { ...now, text: now.text + event.value }
            : now && event.type === 'state'
              ? { ...now, state: event.value, about: event.about ?? '' }
              : now,
        );
      }
    };
    // Lost means the server restarted. What was saved is the truth.
    unfollow.current = follow(turn, on, () => void open(id));
  }

  /** True when the question was taken, so the box can be emptied. */
  async function send(text: string, think: boolean, pictures: string[], document: string | null, web: boolean, mail: number | null = null): Promise<boolean> {
    const mine = visit.current;
    setSending(true);
    setProblem('');
    setAfter(null);
    try {
      const asked = await api.ask(text, think, conversation, pictures, document, web, mail);
      if (visit.current !== mine) return true;
      setConversation(asked.conversation.id);
      setMessages((all) => [...all, asked.message]);
      listen(asked.turn, asked.conversation.id);
      return true;
    } catch (error) {
      if (visit.current === mine) {
        setProblem(words(error));
        setAfter('error');
      }
      return false;
    } finally {
      if (visit.current === mine) setSending(false);
    }
  }

  /** The answer comes later, from a job. A new conversation is left at once, to go on with something else. */
  async function sendLater(text: string, pictures: string[], document: string | null, web: boolean): Promise<boolean> {
    const mine = visit.current;
    setSending(true);
    setProblem('');
    try {
      const asked = await api.askLater(text, conversation, pictures, document, web);
      if (visit.current === mine && conversation) setMessages((all) => [...all, asked.message]);
      return true;
    } catch (error) {
      if (visit.current === mine) setProblem(words(error));
      return false;
    } finally {
      if (visit.current === mine) setSending(false);
    }
  }

  /** Runs code from an answer. Only ever called when the user presses the button. */
  async function run(message: number, code: string) {
    const mine = visit.current;
    setRunning({ message, code });
    setProblem('');
    setAfter(null);
    try {
      const result = await api.runCode(message, code);
      if (visit.current !== mine) return;
      setMessages((all) =>
        all.map((m) => (m.id === message ? { ...m, runs: [...m.runs.filter((r) => r.code !== code), result] } : m)),
      );
      setAfter(result.state === 'ok' ? 'done' : 'error');
    } catch (error) {
      if (visit.current === mine) setProblem(words(error));
    } finally {
      setRunning(null);
    }
  }

  function stop() {
    if (live) api.stop(live.turn).catch((error: unknown) => setProblem(words(error)));
  }

  /** Shows the memories as they are now: some may be changed or gone. */
  function syncMemories(now: Memory[]) {
    const text = new Map(now.map((m) => [m.id, m.text]));
    setMessages((all) =>
      all.map((message) => ({
        ...message,
        remembered: message.remembered.flatMap(({ id }) => {
          const current = text.get(id);
          return current === undefined ? [] : [{ id, text: current }];
        }),
      })),
    );
  }

  async function forget(id: string) {
    try {
      await api.removeMemory(id);
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) return setProblem(words(error));
    }
    setMessages((all) =>
      all.map((message) => ({ ...message, remembered: message.remembered.filter((m) => m.id !== id) })),
    );
  }

  return { syncMemories, forget, conversation, messages, live, after, problem, sending, running, run, open, startNew, send, sendLater, stop };
}
