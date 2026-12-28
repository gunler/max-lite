import type { AccessoryKind } from './figure/accessories';

export interface Profile {
  name: string;
  accent: string;
  accessory: AccessoryKind;
  tone: 'varm' | 'saklig' | 'lekfull' | 'larare';
  /** False until the first start is done. */
  chosen: boolean;
}

/** Where the models run. The key itself never comes to the page. */
export interface Server {
  url: string;
  has_key: boolean;
  model: string;
  search_model: string;
}

export interface Memory {
  id: string;
  text: string;
}

export interface Document {
  id: string;
  name: string;
  state: 'waiting' | 'reading' | 'ready' | 'error';
  problem: string;
  /** Scanned pages, which take time. */
  done: number;
  total: number;
}

export interface Source {
  name: string;
  page: number | null;
  heading: string;
  text: string;
  /** Only for a page on the web. */
  url?: string;
  /** Only for a mail. `focus`: the next question is about it too. */
  mail?: { uid: number; sent: number; kind: 'read' | 'ask' | 'draft' | 'list'; focus: boolean };
}

/** What came of code from an answer, run in the sandbox. */
export interface Run {
  id: number;
  code: string;
  state: 'ok' | 'error' | 'timeout' | 'flood' | 'memory' | 'broken';
  output: string;
  seconds: number;
}

export interface Message {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  state: 'ok' | 'stopped' | 'cut' | 'error';
  created: number;
  /** What the assistant saved because of this question. */
  remembered: Memory[];
  pictures: string[];
  /** The passages the answer is built on. */
  sources: Source[];
  /** The last run of each piece of code. */
  runs: Run[];
}

export interface Conversation {
  id: string;
  title: string;
  updated: number;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
  /** An answer on its way, to be followed. */
  turn: string | null;
}

/** Long work in the background. Its result is an answer in the conversation. */
export interface Mail {
  uid: number;
  name: string;
  address: string;
  subject: string;
  /** Seconds since 1970. */
  sent: number;
  seen: boolean;
  /** Until then the summary, the tag and the need are empty. */
  sorted: boolean;
  summary: string;
  tag: string;
  need: '' | 'svara' | 'göra' | 'läsa';
  /** The user is through with it. */
  done: boolean;
  /** Seconds since 1970. */
  remind: number | null;
  answered: number | null;
  /** There is a draft that has not been sent. */
  drafted: boolean;
}

export interface WholeMail extends Mail {
  text: string;
  attachments: string[];
  /** Where an answer goes. Not always the sender. */
  answer_to: string;
  draft: string;
  /** The last answer sent. */
  answer: string;
}

export interface Inbox {
  account: {
    address: string;
    name: string;
    kind: 'gmail' | 'microsoft' | 'own';
    /** What to call it in a sentence. */
    provider: string;
    checked: number | null;
    problem: string;
  } | null;
  mails: Mail[];
  /** How many that are not sorted yet. */
  left: number;
  /** A login at Microsoft: what the user is to type there, or why it failed. */
  signing: { code: string; page: string; problem: string } | null;
  /** The user must have an ID of their own from Microsoft. */
  needs_app: boolean;
}

export interface MailServer {
  imap: string;
  imap_port: number;
  smtp: string;
  smtp_port: number;
  login: string;
}

export interface Job {
  id: string;
  kind: 'summary' | 'question' | 'research';
  title: string;
  state: 'waiting' | 'running' | 'done' | 'error';
  problem: string;
  done: number;
  total: number;
  conversation_id: string;
  document_id: string | null;
}

export interface Device {
  id: string;
  name: string;
  seen: number;
  current: boolean;
}

export type TurnState = 'queued' | 'searching' | 'mailing' | 'browsing' | 'looking' | 'thinking' | 'writing';

export type TurnEvent =
  | { type: 'state'; value: TurnState; about?: string }
  | { type: 'text'; value: string }
  | ({ type: 'remembered' } & Memory)
  | { type: 'end'; state: Message['state']; message: Message | null; problem: string };

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export function words(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Något gick fel i sidan. Ladda om den.';
}

/** Set by the app: this device is no longer paired. */
export const onUnpaired = { call: () => {} };

async function call<T>(path: string, method = 'GET', body?: unknown, fileName = ''): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      ...(body !== undefined && {
        headers:
          body instanceof Blob
            ? { 'Content-Type': 'application/octet-stream', 'X-File-Name': encodeURIComponent(fileName) }
            : { 'Content-Type': 'application/json' },
        body: body instanceof Blob ? body : JSON.stringify(body),
      }),
    });
  } catch {
    throw new ApiError(0, 'Når inte MAX Lite. Är ditt UNO Q igång?');
  }
  if (res.ok) return (await res.json()) as T;
  if (res.status === 401) onUnpaired.call();
  const detail = await res.json().then(
    (data: { detail?: unknown }) => data.detail,
    () => null,
  );
  // FastAPI describes invalid input as a list, which is not for people.
  throw new ApiError(res.status, typeof detail === 'string' ? detail : 'Det där gick inte att skicka.');
}

export const pictureUrl = (id: string) => `/api/pictures/${id}`;

export const api = {
  documents: () => call<Document[]>('/documents'),
  addDocument: (file: File) => call<Document>('/documents', 'POST', file, file.name),
  removeDocument: (id: string) => call(`/documents/${id}`, 'DELETE'),
  retryDocument: (id: string) => call<Document>(`/documents/${id}/retry`, 'POST'),
  addPicture: (file: File) => call<{ id: string }>('/pictures', 'POST', file),
  pair: (code: string, name: string) => call('/pair', 'POST', { code, name }),
  status: () => call<{ model: 'ready' | 'loading' | 'down' | 'unset'; version: string; sandbox: boolean }>('/status'),
  server: () => call<Server>('/server'),
  /** A key that is null is the saved one. */
  serverModels: (url: string, key: string | null) => call<string[]>('/server/models', 'POST', { url, key }),
  saveServer: (choice: { url: string; key: string | null; model: string; search_model: string }) =>
    call<Server>('/server', 'PUT', choice),
  profile: () => call<Profile>('/profile'),
  saveProfile: ({ name, accent, accessory, tone }: Profile) =>
    call<Profile>('/profile', 'PUT', { name, accent, accessory, tone }),
  memories: () => call<Memory[]>('/memories'),
  addMemory: (text: string) => call<Memory>('/memories', 'POST', { text }),
  changeMemory: (id: string, text: string) => call<Memory>(`/memories/${id}`, 'PUT', { text }),
  removeMemory: (id: string) => call(`/memories/${id}`, 'DELETE'),
  removeAllMemories: () => call('/memories', 'DELETE'),
  conversations: (search: string) =>
    call<Conversation[]>(`/conversations?q=${encodeURIComponent(search)}`),
  conversation: (id: string) => call<ConversationDetail>(`/conversations/${id}`),
  removeConversation: (id: string) => call(`/conversations/${id}`, 'DELETE'),
  jobs: () => call<Job[]>('/jobs'),
  summarize: (document: string) => call<Job>(`/documents/${document}/summary`, 'POST'),
  retryJob: (id: string) => call<Job>(`/jobs/${id}/retry`, 'POST'),
  removeJob: (id: string) => call(`/jobs/${id}`, 'DELETE'),
  inbox: () => call<Inbox>('/mail'),
  mail: (uid: number) => call<WholeMail>(`/mail/${uid}`),
  /** Without a server it is Gmail. */
  connectMail: (address: string, password: string, server?: MailServer) => call('/mail/account', 'PUT', { address, password, server }),
  connectMicrosoft: (address: string, app: string) => call('/mail/microsoft', 'POST', { address, app }),
  disconnectMail: () => call('/mail/account', 'DELETE'),
  checkMail: () => call('/mail/check', 'POST'),
  changeMail: (uid: number, change: { done?: boolean; remind?: number | null; draft?: string }) => call(`/mail/${uid}`, 'PATCH', change),
  draftAnswer: (uid: number, wish: string, name: string) => call<{ text: string }>(`/mail/${uid}/draft`, 'POST', { wish, name }),
  /** The only call that sends a mail. */
  sendAnswer: (uid: number, to: string, name: string, text: string) => call(`/mail/${uid}/send`, 'POST', { to, name, text }),
  /** The same as ask, but the answer comes later. With `web` it is a report from many searches. */
  askLater: (text: string, conversation: string | null, pictures: string[], document: string | null, web: boolean) =>
    call<{ conversation: Conversation; message: Message; job: Job }>('/ask', 'POST', {
      text,
      background: true,
      web,
      conversation_id: conversation,
      pictures,
      document_id: document,
    }),
  ask: (text: string, think: boolean, conversation: string | null, pictures: string[], document: string | null, web: boolean, mail: number | null) =>
    call<{ conversation: Conversation; message: Message; turn: string }>('/ask', 'POST', {
      text,
      think,
      web,
      mail_uid: mail,
      conversation_id: conversation,
      pictures,
      document_id: document,
    }),
  runCode: (message: number, code: string) => call<Run>(`/messages/${message}/runs`, 'POST', { code }),
  stop: (turn: string) => call(`/turns/${turn}/stop`, 'POST'),
  devices: () => call<Device[]>('/devices'),
  deviceCode: () => call<{ code: string; minutes: number }>('/devices/code', 'POST'),
  removeDevice: (id: string) => call(`/devices/${id}`, 'DELETE'),
};

/**
 * Follows an answer. The browser reconnects by itself after a short break. A
 * phone that has slept may hold a dead connection, so we also start over when
 * the page is shown again, from the event after the last one we got.
 */
export function follow(turn: string, on: (event: TurnEvent) => void, onLost: () => void): () => void {
  let source: EventSource;
  let next = 0;

  const open = () => {
    source = new EventSource(`/api/turns/${turn}/events?start=${next}`);
    source.onmessage = (message: MessageEvent<string>) => {
      next = Number(message.lastEventId) + 1;
      const event = JSON.parse(message.data) as TurnEvent;
      if (event.type === 'end') close();
      on(event);
    };
    source.onerror = () => {
      // CLOSED means the server said no: the turn is gone. Otherwise it retries.
      if (source.readyState === EventSource.CLOSED) {
        close();
        onLost();
      }
    };
  };
  const shown = () => {
    if (document.visibilityState === 'visible') {
      source.close();
      open();
    }
  };
  const close = () => {
    document.removeEventListener('visibilitychange', shown);
    source.close();
  };

  document.addEventListener('visibilitychange', shown);
  open();
  return close;
}
