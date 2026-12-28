import { useEffect, useLayoutEffect, useRef, useState } from 'react';

import { ApiError, api, onUnpaired, pictureUrl, words } from './api';
import type { Profile, Source } from './api';
import { Composer } from './Composer';
import { Drawer } from './Drawer';
import { Jobs } from './Jobs';
import { Mascot } from './figure/Mascot';
import { Library } from './Library';
import { DEFAULT_PROFILE } from './look';
import { ChatAnswer, MailPanel } from './Mail';
import type { Talk } from './Mail';
import { Markdown } from './Markdown';
import { MOODS, moodFor } from './mood';
import type { ModelState } from './mood';
import { Pair } from './Pair';
import { Settings } from './Settings';
import { Setup } from './Setup';
import { useChat } from './useChat';
import { useDocuments } from './useDocuments';
import { useJobs } from './useJobs';
import { ServerChoice } from './ServerChoice';
import { useMail } from './useMail';
import { useProfile } from './useProfile';

export function App() {
  const [paired, setPaired] = useState<boolean | null>(null);
  const who = useProfile(paired === true);

  useEffect(() => {
    onUnpaired.call = () => setPaired(false);
    api.status().then(
      () => setPaired(true),
      // Anything but "not paired" is shown by the page itself, which keeps trying.
      (error: unknown) => setPaired(!(error instanceof ApiError && error.status === 401)),
    );
  }, []);

  if (paired === null) return null;
  if (!paired) return <Pair onPaired={() => setPaired(true)} />;
  if (who.profile && !who.profile.chosen) return <Setup profile={who.profile} onDone={who.show} />;
  return <Home profile={who.profile} problem={who.problem} onProfile={who.change} />;
}

const MAX_PICTURES = 4;

const NOTES = {
  ok: '',
  stopped: 'Stoppat.',
  cut: 'Svaret blev för långt och klipptes. Skriv ”fortsätt” om du vill ha resten.',
  error: 'Svaret avbröts av ett fel.',
} as const;

function useModel() {
  const [now, setNow] = useState<{ model: ModelState; version: string; sandbox: boolean }>({
    model: 'unknown',
    version: '',
    sandbox: false,
  });
  const again = useRef(() => {});
  useEffect(() => {
    let timer = 0;
    let gone = false;
    const check = async () => {
      clearTimeout(timer);
      if (document.visibilityState === 'hidden') return;
      const next = await api.status().catch(() => null);
      if (gone) return;
      setNow((old) => next ?? { ...old, model: 'down' });
      timer = window.setTimeout(() => void check(), next?.model === 'ready' ? 30_000 : 4_000);
    };
    const shown = () => void check();
    again.current = shown;
    void check();
    document.addEventListener('visibilitychange', shown);
    return () => {
      gone = true;
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', shown);
    };
  }, []);
  return { ...now, check: () => again.current() };
}

function Home({
  profile: known,
  problem,
  onProfile,
}: {
  profile: Profile | null;
  problem: string;
  onProfile: (change: Partial<Profile>) => void;
}) {
  const profile = known ?? DEFAULT_PROFILE;
  const chat = useChat();
  const { model, version, sandbox, check } = useModel();
  const [text, setText] = useState('');
  const [think, setThink] = useState(false);
  /** Stays on until it is turned off, and is always off in a new window. */
  const [web, setWeb] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [settings, setSettings] = useState(false);
  const [library, setLibrary] = useState(false);
  const shelf = useDocuments();
  const work = useJobs();
  const mail = useMail();
  const [inbox, setInbox] = useState(false);
  /** The job that this conversation waits for, or has just got its answer from. */
  const job = work.jobs.find((j) => j.conversation_id === chat.conversation) ?? null;
  /** Goes with the next question. */
  const [pictures, setPictures] = useState<string[]>([]);
  /** All questions are about this one, until it is taken away. */
  const [chosen, setChosen] = useState<string | null>(null);
  /** The same for a mail. Set by the user, or by an answer about one. */
  const [talk, setTalk] = useState<Talk | null>(null);
  const [firstMail, setFirstMail] = useState<number | null>(null);
  /** Raised when the panel closes, since a draft may have been changed there. */
  const [mailVisits, setMailVisits] = useState(0);
  const [uploads, setUploads] = useState(0);
  const [fileProblem, setFileProblem] = useState('');
  const [dragging, setDragging] = useState(false);
  const about = shelf.documents?.find((d) => d.id === chosen) ?? null;
  const ready =
    (text.trim() !== '' || pictures.length > 0) && uploads === 0 && (job === null || job.state === 'done') && (about === null || about.state === 'ready');
  const wide = useWide();

  const mood = moodFor({ model, turn: chat.live?.state ?? null, after: chat.after, typing: text.trim() !== '', running: chat.running !== null, working: work.current !== null, told: work.told, reading: shelf.reading !== null });
  const empty = chat.messages.length === 0 && !chat.live && chat.conversation === null;

  // The answer decides: the user may have named another mail.
  const latest = [...chat.messages].reverse().find((m) => m.role === 'assistant');
  const read = latest?.sources.find((s) => s.mail?.focus);
  useEffect(() => {
    if (!read?.mail) return;
    setTalk({ uid: read.mail.uid, name: read.name });
    setChosen(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [latest?.id]);
  /** Only the last answer about a mail has the draft. */
  const drafts = new Map(chat.messages.flatMap((m) => m.sources.filter((s) => s.mail?.kind === 'draft').map((s) => [s.mail!.uid, m.id])));

  function choose(document: string | null) {
    setChosen(document);
    setTalk(null);
  }

  function stayAtEnd() {
    if (atEnd.current && log.current) log.current.scrollTop = log.current.scrollHeight;
  }

  function openMail(uid: number | null) {
    setFirstMail(uid);
    setInbox(true);
  }

  async function send() {
    if (!ready || chat.sending) return;
    const written = text.trim();
    const question = written || (pictures.length > 1 ? 'Vad ser du på bilderna?' : 'Vad ser du på bilden?');
    setFileProblem('');
    if (!(await chat.send(question, think, pictures, about?.id ?? null, web && !about && !talk, about ? null : (talk?.uid ?? null)))) return;
    setText((now) => (now.trim() === written ? '' : now));
    setPictures((now) => now.filter((id) => !pictures.includes(id)));
  }

  /** With `deep` it is a report from many searches. */
  async function sendLater(deep = false) {
    if (!ready || chat.sending) return;
    const written = text.trim();
    setFileProblem('');
    if (!(await chat.sendLater(written || 'Beskriv bilden.', pictures, about?.id ?? null, deep))) return;
    setText((now) => (now.trim() === written ? '' : now));
    setPictures((now) => now.filter((id) => !pictures.includes(id)));
    setThink(false);
    if (deep) setWeb(false);
    void work.load();
  }

  // The answer has come to the conversation on the screen: show it, and it is seen.
  const seen = job?.state === 'done' ? job : null;
  const { open } = chat;
  const { remove } = work;
  useEffect(() => {
    if (!seen || document.visibilityState !== 'visible') return;
    void open(seen.conversation_id).then(() => remove(seen.id));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seen]);

  const news = work.jobs.filter((j) => j.state === 'done').length;
  useEffect(() => {
    document.title = `${news ? `(${news}) ` : ''}${profile.name}`;
  }, [news, profile.name]);

  /** The model hears by itself what the code printed. See prompt.py. */
  function fix() {
    atEnd.current = true;
    void chat.send('Rätta felet och skriv hela programmet igen.', true, [], about?.id ?? null, false);
  }

  /** Pictures go with the question. Documents go to the library, and the question is about them. */
  async function addFiles(files: File[]) {
    setFileProblem('');
    setUploads((n) => n + files.length);
    let count = pictures.length;
    for (const file of files) {
      try {
        if (file.type.startsWith('image/')) {
          if (count >= MAX_PICTURES) throw new ApiError(0, `Högst ${MAX_PICTURES} bilder åt gången.`);
          count += 1;
          const { id } = await api.addPicture(file);
          setPictures((now) => [...now, id]);
        } else {
          const added = await api.addDocument(file);
          await shelf.load();
          choose(added.id);
        }
      } catch (error) {
        setFileProblem(words(error));
      } finally {
        setUploads((n) => n - 1);
      }
    }
  }

  function startNew() {
    chat.startNew();
    setPictures([]);
    choose(null);
    setFileProblem('');
  }

  const log = useRef<HTMLDivElement>(null);
  const atEnd = useRef(true);
  useLayoutEffect(() => {
    // Follow the answer, unless the reader has scrolled up.
    if (atEnd.current && log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [chat.messages, chat.live, chat.problem]);
  useEffect(() => {
    atEnd.current = true;
  }, [chat.conversation]);

  if (model === 'unset') {
    return (
      <main className="pair">
        <Mascot accent={profile?.accent ?? DEFAULT_PROFILE.accent} accessory={profile?.accessory ?? DEFAULT_PROFILE.accessory} size={170} status="listening" />
        <h1>Var finns min uppdragsgivare?</h1>
        <p>Skriv adressen till servern som kör modellen, till exempel Ollama eller LM Studio på din dator.</p>
        <ServerChoice onSaved={check} />
      </main>
    );
  }

  return (
    <div
      className={`home${empty ? ' empty' : ''}${dragging ? ' dragging' : ''}`}
      onDragOver={(event) => {
        if (!event.dataTransfer.types.includes('Files')) return;
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
      }}
      onDrop={(event) => {
        setDragging(false);
        if (!event.dataTransfer.files.length) return;
        event.preventDefault();
        void addFiles([...event.dataTransfer.files]);
      }}
    >
      <header className="top">
        <button type="button" onClick={() => setDrawer(true)} aria-label="Samtal">
          ☰<span className="label"> Samtal</span>
        </button>
        <span className="row">
          {!empty && (
            <button type="button" onClick={startNew}>
              Nytt
            </button>
          )}
          <button type="button" onClick={() => setLibrary(true)}>
            Dokument
          </button>
          <button type="button" onClick={() => openMail(null)} aria-label={mail.waiting ? `Mail, ${mail.waiting} väntar på dig` : 'Mail'}>
            Mail{mail.waiting > 0 && <span className="count">{mail.waiting}</span>}
          </button>
          <button type="button" disabled={!known} onClick={() => setSettings(true)}>
            Anpassa
          </button>
        </span>
      </header>

      <section className="stage">
        <Mascot
          accent={profile.accent}
          accessory={profile.accessory}
          size={wide ? 260 : empty ? 190 : 88}
          status={mood}
        />
        <p className="says" role="status">
          {known && <strong>{known.name}</strong>} {MOODS[mood].says}
          {mood === 'browsing' && chat.live?.about && ` efter ”${chat.live.about}”`}
          {mood === 'reading' && ` ${shelf.reading?.name}`}
        </p>
        {empty && <h1>Vad är uppdraget?</h1>}
        <Jobs
          work={work}
          onOpen={(done) => {
            setPictures([]);
            choose(done.document_id);
            void chat.open(done.conversation_id);
          }}
        />
      </section>

      <main className="chat">
        <div
          className="log"
          ref={log}
          onScroll={({ currentTarget: at }) => {
            atEnd.current = at.scrollHeight - at.scrollTop - at.clientHeight < 60;
          }}
        >
          {chat.messages.map((message) => (
            <article key={message.id} className={message.role}>
              {message.pictures.length > 0 && (
                <div className="pictures">
                  {message.pictures.map((id) => (
                    <a key={id} href={pictureUrl(id)} target="_blank" rel="noreferrer">
                      <img src={pictureUrl(id)} alt="Skickad bild" loading="lazy" />
                    </a>
                  ))}
                </div>
              )}
              {message.role === 'user' ? <p>{message.content}</p> : (
                <Markdown
                  text={message.content}
                  runner={
                    sandbox
                      ? {
                          runs: message.runs,
                          running: chat.running && (chat.running.message === message.id ? chat.running.code : ''),
                          onRun: (code) => void chat.run(message.id, code),
                          onFix:
                            message === chat.messages.at(-1) && !chat.live && !chat.sending ? fix : undefined,
                        }
                      : null
                  }
                />
              )}
              {message.sources.map(
                ({ mail: one, name, heading }) =>
                  one &&
                  (one.kind === 'draft' && drafts.get(one.uid) === message.id ? (
                    <ChatAnswer key={`${one.uid}-${mailVisits}`} uid={one.uid} sent={one.sent} onShown={stayAtEnd} onChange={() => void mail.load()} />
                  ) : (
                    <button key={one.uid} type="button" className="link" onClick={() => openMail(one.uid || null)}>
                      {one.kind === 'list' ? 'Öppna inkorgen' : `Mail från ${name}: ${heading || '(inget ämne)'}`}
                    </button>
                  )),
              )}
              {message.sources.some((s) => !s.mail) && <Sources sources={message.sources} />}
              {message.remembered.map((memory) => (
                <p key={memory.id} className="remembered">
                  <small>
                    <strong>Sparat i minnet:</strong> {memory.text}
                  </small>
                  <button type="button" onClick={() => void chat.forget(memory.id)}>
                    Glöm
                  </button>
                </p>
              ))}
              {NOTES[message.state] && <small className="muted">{NOTES[message.state]}</small>}
            </article>
          ))}
          {chat.live?.text && (
            <article className="assistant">
              <Markdown text={chat.live.text} />
            </article>
          )}
          {job && job.state !== 'done' && !chat.live && (
            <p className="muted">
              {job.state === 'error' ? 'Jobbet gick inte.' : 'Svaret kommer här när jobbet är klart. Tryck på Nytt för att prata om annat så länge.'}
            </p>
          )}
          <p className="problem" role="alert">
            {chat.problem || fileProblem}
          </p>
        </div>
        <Composer
          text={text}
          think={think}
          web={web}
          busy={chat.sending}
          answering={chat.live !== null}
          ready={ready}
          pictures={pictures}
          uploading={uploads > 0}
          document={about}
          mail={about ? null : (talk?.name ?? null)}
          onFiles={(files) => void addFiles(files)}
          onRemovePicture={(id) => setPictures((now) => now.filter((one) => one !== id))}
          onRemoveDocument={() => setChosen(null)}
          onRemoveMail={() => setTalk(null)}
          onText={setText}
          onThink={setThink}
          onWeb={setWeb}
          onSend={() => {
            atEnd.current = true;
            void send();
          }}
          onLater={() => void sendLater()}
          onDeep={() => void sendLater(true)}
          onStop={chat.stop}
        />
      </main>

      <Drawer
        open={drawer}
        current={chat.conversation}
        version={version}
        refresh={chat.messages.length}
        onClose={() => setDrawer(false)}
        onOpen={(id) => {
          setPictures([]);
          choose(null);
          void chat.open(id);
        }}
        onNew={startNew}
      />
      <Library open={library} shelf={shelf} onChoose={choose} onSummarize={(id) => void work.summarize(id)} onClose={() => setLibrary(false)} />
      <MailPanel
        open={inbox}
        first={firstMail}
        mail={mail}
        onTalk={(about) => {
          choose(null);
          setTalk(about);
          setInbox(false);
        }}
        onClose={() => {
          setInbox(false);
          setMailVisits((n) => n + 1);
        }}
      />
      <Settings
        open={settings}
        profile={profile}
        problem={problem}
        onChange={onProfile}
        onMemories={chat.syncMemories}
        onClose={() => setSettings(false)}
      />
    </div>
  );
}

/** Where the answer comes from, to compare with: the model can misread a number. */
function Sources({ sources }: { sources: Source[] }) {
  return (
    <details className="sources">
      <summary>{sources.length === 1 ? '1 källa' : `${sources.length} källor`}</summary>
      {sources.map((s, i) => (
        <figure key={i}>
          <figcaption>
            {s.url ? (
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.name}
              </a>
            ) : (
              <strong>{s.name}</strong>
            )}
            {s.url && `, ${new URL(s.url).hostname}`}
            {s.page !== null && `, sida ${s.page}`}
            {s.heading && `, ${s.heading}`}
          </figcaption>
          <blockquote>{s.text}</blockquote>
        </figure>
      ))}
    </details>
  );
}

function useWide(): boolean {
  const [wide, setWide] = useState(() => matchMedia('(min-width: 960px)').matches);
  useEffect(() => {
    const query = matchMedia('(min-width: 960px)');
    const changed = () => setWide(query.matches);
    query.addEventListener('change', changed);
    return () => query.removeEventListener('change', changed);
  }, []);
  return wide;
}
