import { useEffect, useRef, useState } from 'react';

import { api, words } from './api';
import type { Conversation, Device } from './api';

const day = new Intl.DateTimeFormat('sv-SE', { day: 'numeric', month: 'short' });

export function Drawer({
  open,
  current,
  version,
  engine,
  takesFiles,
  refresh,
  onClose,
  onOpen,
  onNew,
}: {
  open: boolean;
  current: string | null;
  version: string;
  /** What the model runs on. Only the Android app knows. */
  engine: string;
  /** False in the Android app without the models for pictures and documents. */
  takesFiles: boolean;
  /** Changes when the list may be out of date. */
  refresh: unknown;
  onClose: () => void;
  onOpen: (id: string) => void;
  onNew: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [search, setSearch] = useState('');
  const [found, setFound] = useState<Conversation[] | null>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const [problem, setProblem] = useState('');

  useEffect(() => {
    const element = dialog.current;
    if (open && !element?.open) element?.showModal();
    if (!open && element?.open) element.close();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    let old = false;
    const timer = setTimeout(
      () => {
        api.conversations(search).then(
          (list) => {
            if (old) return;
            setFound(list);
            setProblem('');
          },
          (error: unknown) => !old && setProblem(words(error)),
        );
      },
      search ? 200 : 0,
    );
    return () => {
      old = true;
      clearTimeout(timer);
    };
  }, [open, search, refresh]);

  async function remove(id: string) {
    try {
      await api.removeConversation(id);
      setFound((all) => all?.filter((c) => c.id !== id) ?? null);
      setAsking(null);
      if (id === current) onNew();
    } catch (error) {
      setProblem(words(error));
    }
  }

  return (
    <dialog
      ref={dialog}
      className="drawer"
      aria-label="Samtal och enheter"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && onClose()}
    >
      <div className="drawer-body">
        <header>
          <h2>Samtal</h2>
          <button type="button" className="icon" onClick={onClose} aria-label="Stäng">
            ✕
          </button>
        </header>
        <button
          type="button"
          className="primary"
          onClick={() => {
            onNew();
            onClose();
          }}
        >
          Nytt samtal
        </button>
        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Sök i samtalen"
          aria-label="Sök i samtalen"
        />
        <p className="problem" role="alert">
          {problem}
        </p>
        <ul className="list">
          {found?.map((c) => (
            <li key={c.id} className={c.id === current ? 'current' : ''}>
              {asking === c.id ? (
                <>
                  <span className="grow">Radera för gott?</span>
                  <button type="button" className="danger" onClick={() => void remove(c.id)}>
                    Radera
                  </button>
                  <button type="button" onClick={() => setAsking(null)}>
                    Nej
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    className="grow open"
                    onClick={() => {
                      onOpen(c.id);
                      onClose();
                    }}
                  >
                    <span>{c.title}</span>
                    <small>{day.format(c.updated * 1000)}</small>
                  </button>
                  <button type="button" className="icon" onClick={() => setAsking(c.id)} aria-label={`Radera ${c.title}`}>
                    ✕
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
        {found?.length === 0 && <p className="muted">{search ? 'Inget samtal matchar.' : 'Inga samtal än.'}</p>}
        {open && <Devices />}
        {window.maxLiteAndroid && version && !takesFiles && (
          <button type="button" onClick={() => window.maxLiteAndroid?.addFiles()}>
            Lägg till bilder och dokument
          </button>
        )}
        <p className="muted version">
          MAX Lite 007 · {version}
          {engine && (
            <>
              <br />
              {engine}
            </>
          )}
        </p>
      </div>
    </dialog>
  );
}

function Devices() {
  const [devices, setDevices] = useState<Device[]>([]);
  const [code, setCode] = useState<{ code: string; minutes: number } | null>(null);
  const [problem, setProblem] = useState('');

  const load = () => api.devices().then(setDevices, (error: unknown) => setProblem(words(error)));
  useEffect(() => void load(), []);

  return (
    <details className="devices">
      <summary>Enheter</summary>
      <ul className="list">
        {devices.map((d) => (
          <li key={d.id}>
            <span className="grow">
              {d.name}
              <small>{d.current ? 'den här' : `sågs ${day.format(d.seen * 1000)}`}</small>
            </span>
            {!d.current && (
              <button
                type="button"
                onClick={() => void api.removeDevice(d.id).then(load, (error: unknown) => setProblem(words(error)))}
              >
                Koppla bort
              </button>
            )}
          </li>
        ))}
      </ul>
      {code ? (
        <p className="new-code">
          <strong>{code.code}</strong>
          <small>
            Öppna {location.origin} på den nya enheten och skriv koden inom {code.minutes} minuter.
          </small>
        </p>
      ) : (
        <button
          type="button"
          onClick={() => void api.deviceCode().then(setCode, (error: unknown) => setProblem(words(error)))}
        >
          Koppla en ny enhet
        </button>
      )}
      <p className="problem" role="alert">
        {problem}
      </p>
    </details>
  );
}
