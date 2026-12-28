import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';

import { ApiError, api, words } from './api';
import type { Memory, Profile } from './api';
import { Mascot } from './figure/Mascot';
import { LookFields, ToneFields } from './ProfileFields';
import { ServerChoice } from './ServerChoice';

export function Settings({
  open,
  profile,
  problem,
  onChange,
  onMemories,
  onClose,
}: {
  open: boolean;
  profile: Profile;
  problem: string;
  /** Every choice is saved at once. */
  onChange: (change: Partial<Profile>) => void;
  /** The memories as they are now, so the chat can show the same. */
  onMemories: (memories: Memory[]) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    if (open && !element?.open) element?.showModal();
    if (!open && element?.open) element.close();
  }, [open]);

  return (
    <dialog
      ref={dialog}
      className="drawer right"
      aria-label="Anpassa"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && onClose()}
    >
      {open && (
        <div className="drawer-body">
          <header>
            <h2>Anpassa</h2>
            <button type="button" className="icon" onClick={onClose} aria-label="Stäng">
              ✕
            </button>
          </header>
          <div className="preview">
            <Mascot accent={profile.accent} accessory={profile.accessory} size={110} />
          </div>
          <p className="problem" role="alert">
            {problem}
          </p>
          <NameField key={profile.name} name={profile.name} onSave={(name) => onChange({ name })} />
          <LookFields profile={profile} onChange={onChange} />
          <ToneFields profile={profile} onChange={onChange} />
          <section className="memories" aria-labelledby="server">
            <h2 id="server">Server</h2>
            <ServerChoice />
          </section>
          <Memories onMemories={onMemories} />
        </div>
      )}
    </dialog>
  );
}

function NameField({ name, onSave }: { name: string; onSave: (name: string) => void }) {
  const [text, setText] = useState(name);
  function save() {
    const next = text.trim();
    if (!next) setText(name);
    else if (next !== name) onSave(next);
  }
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        save();
      }}
    >
      <label className="field">
        Namn
        <input value={text} onChange={(event) => setText(event.target.value)} onBlur={save} maxLength={24} autoComplete="off" />
      </label>
    </form>
  );
}

function Memories({ onMemories }: { onMemories: (memories: Memory[]) => void }) {
  const [all, setAll] = useState<Memory[] | null>(null);
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const [text, setText] = useState('');
  const [problem, setProblem] = useState('');

  useEffect(() => {
    api.memories().then(setAll, (error: unknown) => setProblem(words(error)));
  }, []);

  /** Does it, and then shows what is really stored. */
  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setProblem('');
    let ok = true;
    try {
      await action();
    } catch (error) {
      // Removed on another device: the new list says it all.
      if (!(error instanceof ApiError && error.status === 404)) {
        setProblem(words(error));
        ok = false;
      }
    }
    const now = await api.memories().catch(() => null);
    if (now) {
      setAll(now);
      onMemories(now);
    }
    return ok;
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (text.trim() && (await run(() => api.addMemory(text)))) setText('');
  }

  async function change(event: FormEvent) {
    event.preventDefault();
    if (editing?.text.trim() && (await run(() => api.changeMemory(editing.id, editing.text)))) setEditing(null);
  }

  async function remove(id: string) {
    if (await run(() => (id === 'all' ? api.removeAllMemories() : api.removeMemory(id)))) setAsking(null);
  }

  return (
    <section className="memories" aria-labelledby="memories">
      <h2 id="memories">Minne</h2>
      <p className="muted">
        <small>Det här vet jag om dig i alla samtal. Be mig komma ihåg något, eller skriv det här.</small>
      </p>
      <p className="problem" role="alert">
        {problem}
      </p>
      <ul className="list">
        {all?.map((m) => (
          <li key={m.id}>
            {asking === m.id ? (
              <Confirm words="Glömma det här?" yes="Glöm" onYes={() => void remove(m.id)} onNo={() => setAsking(null)} />
            ) : editing?.id === m.id ? (
              <form className="row grow" onSubmit={(event) => void change(event)}>
                <input
                  value={editing.text}
                  onChange={(event) => setEditing({ id: m.id, text: event.target.value })}
                  onKeyDown={(event) => {
                    if (event.key !== 'Escape') return;
                    event.preventDefault(); // or the whole panel closes
                    setEditing(null);
                  }}
                  aria-label="Ändra minnet"
                  maxLength={300}
                  autoFocus
                />
                <button disabled={!editing.text.trim()}>Spara</button>
              </form>
            ) : (
              <>
                <span className="grow memory">{m.text}</span>
                <button type="button" className="icon" onClick={() => setEditing(m)} aria-label={`Ändra: ${m.text}`}>
                  ✎
                </button>
                <button type="button" className="icon" onClick={() => setAsking(m.id)} aria-label={`Glöm: ${m.text}`}>
                  ✕
                </button>
              </>
            )}
          </li>
        ))}
      </ul>
      {all?.length === 0 && <p className="muted">Inget än.</p>}
      <form className="row" onSubmit={(event) => void add(event)}>
        <input
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Jag dricker kaffet svart"
          aria-label="Nytt minne"
          maxLength={300}
        />
        <button disabled={!text.trim()}>Lägg till</button>
      </form>
      {all && all.length > 1 && (
        <div className="row">
          {asking === 'all' ? (
            <Confirm words="Glömma allt för gott?" yes="Glöm allt" onYes={() => void remove('all')} onNo={() => setAsking(null)} />
          ) : (
            <button type="button" className="danger" onClick={() => setAsking('all')}>
              Glöm allt
            </button>
          )}
        </div>
      )}
    </section>
  );
}

function Confirm({ words: question, yes, onYes, onNo }: { words: string; yes: string; onYes: () => void; onNo: () => void }) {
  return (
    <>
      <span className="grow">{question}</span>
      <button type="button" className="danger" onClick={onYes}>
        {yes}
      </button>
      <button type="button" onClick={onNo}>
        Nej
      </button>
    </>
  );
}
