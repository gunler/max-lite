import { useCallback, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';

import { api, words } from './api';
import type { Mail, WholeMail } from './api';
import { isDue, isLater, isWaiting } from './useMail';
import type { useMail } from './useMail';

const ADVERTISING = 'Reklam och nyhetsbrev';
const NEEDS = { svara: 'Svara', göra: 'Att göra' } as const;
const DAY = new Intl.DateTimeFormat('sv-SE', { day: 'numeric', month: 'short' });
const TIME = new Intl.DateTimeFormat('sv-SE', { hour: '2-digit', minute: '2-digit' });
const SHORT = new Intl.DateTimeFormat('sv-SE', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const WHOLE = new Intl.DateTimeFormat('sv-SE', { dateStyle: 'full', timeStyle: 'short' });

function when(sent: number): string {
  const date = new Date(sent * 1000);
  return (date.toDateString() === new Date().toDateString() ? TIME : DAY).format(date);
}

/** On this computer itself, or through https, nobody on the network can listen. */
const isOpenNetwork = () => location.protocol === 'http:' && !['localhost', '127.0.0.1'].includes(location.hostname);

type PanelProps = {
  open: boolean;
  /** The mail to begin with, or the whole inbox. */
  first: number | null;
  mail: ReturnType<typeof useMail>;
  onTalk: (about: Talk) => void;
  onClose: () => void;
};

/** The mail that the chat is about. */
export interface Talk {
  uid: number;
  name: string;
}

export function MailPanel({ open, first, mail, onTalk, onClose }: PanelProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [reading, setReading] = useState<number | null>(null);
  const { load, inbox } = mail;

  useEffect(() => {
    const element = dialog.current;
    if (open && !element?.open) {
      setReading(first);
      element?.showModal();
      void load();
    }
    if (!open && element?.open) element.close();
  }, [open, first, load]);

  return (
    <dialog
      ref={dialog}
      className="drawer right mail"
      aria-label="Mail"
      onClose={() => {
        setReading(null);
        onClose();
      }}
      onClick={(event) => event.target === dialog.current && onClose()}
    >
      <div className="drawer-body">
        <header>
          {reading === null ? (
            <h2>Mail</h2>
          ) : (
            <button type="button" onClick={() => setReading(null)}>
              ← Inkorgen
            </button>
          )}
          <button type="button" className="icon" onClick={onClose} aria-label="Stäng">
            ✕
          </button>
        </header>
        {inbox && !inbox.account && <Connect mail={mail} />}
        {inbox?.account && reading === null && <List mail={mail} onRead={setReading} />}
        {inbox?.account && reading !== null && (
          <Read key={reading} uid={reading} name={inbox.account.name} onChange={load} onTalk={onTalk} onDone={() => setReading(null)} />
        )}
      </div>
    </dialog>
  );
}

function Connect({ mail }: { mail: ReturnType<typeof useMail> }) {
  const [address, setAddress] = useState('');
  const [password, setPassword] = useState('');

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (await mail.connect(address, password)) setPassword('');
  }

  return (
    <form className="connect" onSubmit={(event) => void submit(event)}>
      <p>Jag hämtar inkorgen från Gmail, sorterar den och sammanfattar varje mail. Inkorgen hos Google ändras inte. Jag kan skriva utkast till svar, men inget skickas förrän du trycker på Skicka.</p>
      <p>
        Du behöver ett applösenord. Slå på tvåstegsverifiering hos Google och skapa det på{' '}
        <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">
          myaccount.google.com/apppasswords
        </a>
        . Använd aldrig ditt vanliga lösenord här.
      </p>
      <label className="field">
        Gmail-adress
        <input type="email" value={address} onChange={(event) => setAddress(event.target.value)} autoComplete="off" maxLength={200} required />
      </label>
      <label className="field">
        Applösenord, 16 bokstäver
        <input
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete="off"
          maxLength={100}
          required
        />
      </label>
      {isOpenNetwork() && (
        <p className="muted">
          <small>Lösenordet går okrypterat från den här enheten till MAX Lite. Gör det bara på ett nätverk du litar på.</small>
        </p>
      )}
      <p className="problem" role="alert">
        {mail.problem}
      </p>
      <button type="submit" className="primary" disabled={mail.busy}>
        {mail.busy ? 'Ansluter …' : 'Anslut Gmail'}
      </button>
    </form>
  );
}

function List({ mail, onRead }: { mail: ReturnType<typeof useMail>; onRead: (uid: number) => void }) {
  const [asking, setAsking] = useState(false);
  const { account, mails, left } = mail.inbox!;
  const first = !account!.checked && !account!.problem;
  const rest = mails.filter((m) => !isWaiting(m) && !isLater(m));
  const groups = [
    ['Påminnelser', mails.filter((m) => isDue(m))],
    ['Väntar på dig', mails.filter((m) => isWaiting(m) && !isDue(m))],
    ['Påminn senare', mails.filter((m) => isLater(m)).sort((a, b) => a.remind! - b.remind!)],
    ['Att läsa', rest.filter((m) => m.tag !== ADVERTISING)],
  ] as const;
  const advertising = rest.filter((m) => m.tag === ADVERTISING);

  return (
    <>
      <div className="row">
        <span className="grow muted" role="status">
          <small>
            {first ? 'Hämtar inkorgen …' : left > 0 ? `Sorterar, ${left} kvar` : account!.checked ? `Hämtat ${when(account!.checked)}` : ''}
          </small>
        </span>
        <button type="button" disabled={mail.busy || first} onClick={() => void mail.check()}>
          {mail.busy ? 'Hämtar …' : 'Hämta nu'}
        </button>
      </div>
      <p className="problem" role="alert">
        {mail.problem || account!.problem}
      </p>
      {groups.map(
        ([title, some]) =>
          some.length > 0 && (
            <section key={title}>
              <h3>{title}</h3>
              <Mails mails={some} onRead={onRead} />
            </section>
          ),
      )}
      {advertising.length > 0 && (
        <details>
          <summary>
            {ADVERTISING} ({advertising.length})
          </summary>
          <Mails mails={advertising} onRead={onRead} />
        </details>
      )}
      {!first && mails.length === 0 && !account!.problem && <p className="muted">Inga mail de senaste 30 dagarna.</p>}
      <div className="devices">
        {asking ? (
          <div className="row">
            <span className="grow">Koppla bort Gmail? Mailen tas bort härifrån men finns kvar hos Google.</span>
            <button type="button" className="danger" disabled={mail.busy} onClick={() => void mail.disconnect()}>
              Koppla bort
            </button>
            <button type="button" onClick={() => setAsking(false)}>
              Nej
            </button>
          </div>
        ) : (
          <div className="row">
            <small className="grow muted">{account!.address}</small>
            <button type="button" onClick={() => setAsking(true)}>
              Koppla bort
            </button>
          </div>
        )}
      </div>
    </>
  );
}

function Mails({ mails, onRead }: { mails: Mail[]; onRead: (uid: number) => void }) {
  return (
    <ul className="list">
      {mails.map((m) => (
        <li key={m.uid}>
          <button type="button" className={m.seen ? 'open grow' : 'open grow unread'} onClick={() => onRead(m.uid)}>
            <span className="from">
              <span>{m.name || m.address}</span>
              <small>{when(m.sent)}</small>
            </span>
            <span className="subject">{m.subject || '(inget ämne)'}</span>
            {m.summary && <span className="summary">{m.summary}</span>}
            <Tags mail={m} />
          </button>
        </li>
      ))}
    </ul>
  );
}

function Tags({ mail }: { mail: Mail }) {
  return (
    <span className="tags">
      {!mail.done && (mail.need === 'svara' || mail.need === 'göra') && <b>{NEEDS[mail.need]}</b>}
      {mail.remind !== null && <b>Påminnelse {SHORT.format(new Date(mail.remind * 1000))}</b>}
      {mail.answered !== null ? <i>Besvarat</i> : mail.done && <i>Klart</i>}
      {mail.drafted && <i>Utkast</i>}
      {mail.tag && <i>{mail.tag}</i>}
    </span>
  );
}

type ReadProps = { uid: number; name: string; onTalk: (about: Talk) => void; onChange: () => Promise<unknown>; onDone: () => void };

function Read({ uid, name, onTalk, onChange, onDone }: ReadProps) {
  const [mail, setMail] = useState<WholeMail | null>(null);
  const [problem, setProblem] = useState('');
  const [answering, setAnswering] = useState(false);

  useEffect(() => {
    api.mail(uid).then(
      (found) => {
        setMail(found);
        setAnswering(found.draft !== '');
      },
      (error: unknown) => setProblem(words(error)),
    );
  }, [uid]);

  async function change(what: { done?: boolean; remind?: number | null }, close: boolean) {
    setProblem('');
    try {
      await api.changeMail(uid, what);
      await onChange();
      if (close) onDone();
      else setMail(await api.mail(uid));
    } catch (error) {
      setProblem(words(error));
    }
  }

  if (!mail) return <p className={problem ? 'problem' : 'muted'}>{problem || 'Hämtar …'}</p>;
  return (
    <article className="letter">
      <h2>{mail.subject || '(inget ämne)'}</h2>
      {/* The name is whatever the sender wrote, so the address is always next to it. */}
      <p>
        {mail.name} <span className="muted">{mail.address}</span>
        <br />
        <small className="muted">{WHOLE.format(new Date(mail.sent * 1000))}</small>
      </p>
      <Tags mail={mail} />
      {mail.summary && <p className="gist">{mail.summary}</p>}
      <p className="text">{mail.text || 'Mailet har ingen text.'}</p>
      {mail.attachments.length > 0 && (
        <p className="muted">
          <small>Bilagor, öppnas i Gmail: {mail.attachments.join(', ')}</small>
        </p>
      )}
      {mail.answered !== null && (
        <div className="gist">
          <small className="muted">Du svarade {SHORT.format(new Date(mail.answered * 1000))}</small>
          <p className="text">{mail.answer}</p>
        </div>
      )}
      <p className="problem" role="alert">
        {problem}
      </p>
      <div className="row actions">
        {!answering && (
          <button type="button" className="primary" onClick={() => setAnswering(true)}>
            Svara
          </button>
        )}
        <button type="button" onClick={() => onTalk({ uid, name: mail.name || mail.address })}>
          Prata om mailet
        </button>
        <button type="button" onClick={() => void change({ done: !mail.done }, !mail.done)}>
          {mail.done ? 'Inte klart' : 'Klart'}
        </button>
      </div>
      {answering && (
        <Answer
          mail={mail}
          name={name}
          onSent={() => {
            void onChange();
            onDone();
          }}
          onDraft={() => void onChange()}
        />
      )}
      <Remind mail={mail} onPick={(remind) => void change({ remind }, remind !== null)} />
    </article>
  );
}

type ChatAnswerProps = { uid: number; sent: number; onShown: () => void; onChange: () => void };

/** The draft under an answer in the chat. What is shown is always the draft that is saved. */
export function ChatAnswer({ uid, sent, onShown, onChange }: ChatAnswerProps) {
  const [mail, setMail] = useState<WholeMail | null>(null);
  const [name, setName] = useState('');
  const [problem, setProblem] = useState('');

  const load = useCallback(async () => {
    try {
      const [found, inbox] = await Promise.all([api.mail(uid), api.inbox()]);
      // Another account, or Gmail has numbered the mails again.
      if (found.sent !== sent) return setProblem('Mailet finns inte kvar i inkorgen.');
      setName(inbox.account?.name ?? '');
      setMail(found);
    } catch (error) {
      setProblem(words(error));
    }
  }, [uid, sent]);
  useEffect(() => void load(), [load]);
  // It comes after the answer that it belongs to, so the page has to move once more.
  useEffect(onShown, [mail === null]);

  if (!mail) return problem ? <p className="muted">{problem}</p> : null;
  if (!mail.draft) {
    if (mail.answered === null) return <p className="muted">Utkastet är borttaget.</p>;
    return (
      <div className="gist">
        <small className="muted">
          Skickat till {mail.answer_to} {SHORT.format(new Date(mail.answered * 1000))}
        </small>
        <p className="text">{mail.answer}</p>
      </div>
    );
  }
  return (
    <Answer
      mail={mail}
      name={name}
      inChat
      onDraft={onChange}
      onSent={() => {
        void load();
        onChange();
      }}
    />
  );
}

const SAVE_MS = 800;

type AnswerProps = { mail: WholeMail; name: string; inChat?: boolean; onSent: () => void; onDraft: () => void };

/** The model writes a draft here, and only the button at the bottom sends it. */
function Answer({ mail, name: known, inChat = false, onSent, onDraft }: AnswerProps) {
  const [wish, setWish] = useState('');
  const [name, setName] = useState(known);
  const [text, setText] = useState(mail.draft);
  const [busy, setBusy] = useState<'' | 'draft' | 'send'>('');
  const [problem, setProblem] = useState('');
  const saved = useRef(mail.draft);
  const latest = useRef(text);
  latest.current = text;

  // Saved while it is written, and when the panel is closed.
  useEffect(() => {
    if (busy || text === saved.current) return;
    const timer = setTimeout(save, SAVE_MS);
    return () => clearTimeout(timer);
  }, [text, busy]);
  useEffect(() => () => save(), []);

  function save() {
    const now = latest.current;
    if (now === saved.current) return;
    saved.current = now;
    api.changeMail(mail.uid, { draft: now }).then(onDraft, () => (saved.current = ''));
  }

  async function run(what: 'draft' | 'send', action: () => Promise<void>) {
    setProblem('');
    setBusy(what);
    try {
      await action();
    } catch (error) {
      setProblem(words(error));
    } finally {
      setBusy('');
    }
  }

  const draft = () =>
    run('draft', async () => {
      const made = (await api.draftAnswer(mail.uid, wish, name)).text;
      saved.current = made;
      setText(made);
      onDraft();
    });
  const send = () =>
    run('send', async () => {
      await api.sendAnswer(mail.uid, mail.answer_to, name, text);
      saved.current = latest.current; // nothing is left to save
      onSent();
    });

  return (
    <section className="answer" aria-label="Svar">
      {inChat && <small className="muted">Svar på: {mail.subject || '(inget ämne)'}</small>}
      {!inChat && (
        <label className="field">
          Vad vill du svara?
          <input value={wish} onChange={(event) => setWish(event.target.value)} maxLength={1000} placeholder="Till exempel: ja, men först efter klockan 15" />
        </label>
      )}
      {!(inChat && known) && (
        <label className="field">
          Ditt namn, syns för mottagaren
          <input value={name} onChange={(event) => setName(event.target.value)} maxLength={100} autoComplete="name" />
        </label>
      )}
      {!inChat && (
        <button type="button" disabled={busy !== '' || !wish.trim()} onClick={() => void draft()}>
          {busy === 'draft' ? 'Skriver …' : text ? 'Skriv om utkastet' : 'Skriv ett utkast'}
        </button>
      )}
      <label className="field">
        Svaret
        <textarea value={text} onChange={(event) => setText(event.target.value)} rows={9} maxLength={10000} disabled={busy !== ''} />
      </label>
      <p className="muted">
        <small>Mailet du svarar på följer med under svaret.</small>
      </p>
      {mail.answer_to !== mail.address && (
        <p className="problem">
          Svaret går till {mail.answer_to}, som inte är samma adress som avsändarens. Det är vanligt hos företag men förekommer också i bluffmail.
        </p>
      )}
      <p className="problem" role="alert">
        {problem}
      </p>
      <button type="button" className="primary" disabled={busy !== '' || !text.trim()} onClick={() => void send()}>
        {busy === 'send' ? 'Skickar …' : `Skicka till ${mail.answer_to}`}
      </button>
    </section>
  );
}

function at(days: number, hour: number): Date {
  const date = new Date();
  date.setDate(date.getDate() + days);
  date.setHours(hour, 0, 0, 0);
  return date;
}

function Remind({ mail, onPick }: { mail: WholeMail; onPick: (at: number | null) => void }) {
  const [own, setOwn] = useState('');
  const pick = (date: Date) => onPick(date.getTime() / 1000);
  const choices = [
    ['I kväll 18', at(0, 18)],
    ['I morgon 8', at(1, 8)],
    ['Om en vecka', at(7, 8)],
  ] as const;

  return (
    <details className="remind">
      <summary>{mail.remind === null ? 'Påminn mig' : `Påminnelse ${SHORT.format(new Date(mail.remind * 1000))}`}</summary>
      <div className="row actions">
        {choices.map(
          ([label, date]) =>
            date.getTime() > Date.now() && (
              <button key={label} type="button" onClick={() => pick(date)}>
                {label}
              </button>
            ),
        )}
        {mail.remind !== null && (
          <button type="button" onClick={() => onPick(null)}>
            Ta bort påminnelsen
          </button>
        )}
      </div>
      <div className="row actions">
        <label className="field grow">
          Annan tid
          <input type="datetime-local" value={own} onChange={(event) => setOwn(event.target.value)} />
        </label>
        <button type="button" disabled={!own} onClick={() => pick(new Date(own))}>
          Påminn
        </button>
      </div>
      <p className="muted">
        <small>Påminnelsen syns här i appen, på knappen Mail. Den försvinner om mailet tas bort från inkorgen i Gmail.</small>
      </p>
    </details>
  );
}
