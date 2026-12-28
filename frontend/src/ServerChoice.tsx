import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';

import { api, words } from './api';
import type { Server } from './api';

/** A guess: the best one we know first, then anything that sounds like one. */
function searchModel(names: string[]): string {
  return names.find((n) => /bge-m3/i.test(n)) ?? names.find((n) => /embed|bge/i.test(n)) ?? '';
}

const isForSearch = (name: string) => /embed|bge/i.test(name);

/** Which server the models run on. First the address, then what it has to offer. */
export function ServerChoice({ onSaved }: { onSaved?: () => void }) {
  const [saved, setSaved] = useState<Server | null>(null);
  const [url, setUrl] = useState('');
  /** Null: the saved key, which never comes back to the page. */
  const [key, setKey] = useState<string | null>(null);
  const [names, setNames] = useState<string[] | null>(null);
  const [model, setModel] = useState('');
  const [search, setSearch] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const [done, setDone] = useState(false);

  useEffect(() => {
    api.server().then(
      (now) => {
        setSaved(now);
        setUrl(now.url);
        setModel(now.model);
        setSearch(now.search_model);
      },
      (error: unknown) => setProblem(words(error)),
    );
  }, []);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setProblem('');
    setDone(false);
    try {
      await action();
    } catch (error) {
      setProblem(words(error));
    }
    setBusy(false);
  }

  const find = () =>
    run(async () => {
      const found = await api.serverModels(url, key);
      if (!found.length) {
        setProblem('Servern har inga modeller än. Ladda ner en där först.');
        return;
      }
      setNames(found);
      if (!found.includes(model)) setModel(found.find((n) => !isForSearch(n)) ?? found[0]!);
      // A saved "none" is a choice too.
      if (!found.includes(search) && !(saved?.url && !search)) setSearch(searchModel(found));
    });

  const save = () =>
    run(async () => {
      const now = await api.saveServer({ url, key, model, search_model: search });
      setSaved(now);
      setUrl(now.url);
      setKey(null);
      setNames(null);
      setDone(true);
      onSaved?.();
    });

  function submit(event: FormEvent) {
    event.preventDefault();
    void (names ? save() : find());
  }

  /** The list belongs to the old address. */
  function moved() {
    setNames(null);
    setDone(false);
  }

  return (
    <form className="server" onSubmit={submit}>
      <label className="field">
        Adress
        <input
          value={url}
          onChange={(event) => {
            setUrl(event.target.value);
            moved();
          }}
          placeholder="192.168.1.20:11434"
          maxLength={300}
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          inputMode="url"
        />
      </label>
      <small className="muted">Ollama har oftast port 11434 och LM Studio 1234.</small>
      <label className="field">
        Nyckel, om servern kräver en
        <input
          type="password"
          value={key ?? ''}
          onChange={(event) => {
            setKey(event.target.value);
            moved();
          }}
          placeholder={saved?.has_key ? 'Sparad' : ''}
          maxLength={500}
          autoComplete="off"
        />
      </label>
      {names && (
        <>
          <label className="field">
            Modell för samtal
            <select value={model} onChange={(event) => setModel(event.target.value)}>
              {names.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Modell för att söka i dokument
            <select value={search} onChange={(event) => setSearch(event.target.value)}>
              <option value="">Ingen, sök bara på ord</option>
              {names.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
          <small className="muted">
            MAX Lite är utprovad med bge-m3. Byter du sökmodell räknas dokumenten om i bakgrunden.
          </small>
        </>
      )}
      <p className="problem" role="alert">
        {problem}
      </p>
      <div className="row">
        <span className="grow muted" role="status">
          {busy ? 'Kontaktar servern …' : done ? 'Sparat.' : !names && saved?.model ? saved.model : ''}
        </span>
        <button className="primary" disabled={busy || !url.trim()}>
          {names ? 'Spara' : 'Hämta modeller'}
        </button>
      </div>
      <small className="muted">
        Det du skriver, dina dokument och din mail skickas till den här servern. Välj en du litar på.
      </small>
    </form>
  );
}
