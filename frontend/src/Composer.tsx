import { useLayoutEffect, useRef } from 'react';
import type { KeyboardEvent } from 'react';

import { pictureUrl } from './api';
import type { Document } from './api';
import { asksForCode } from './code';
import { DOCUMENT_TYPES, stateWords } from './Library';

export function Composer({
  text,
  think,
  web,
  busy,
  answering,
  ready,
  pictures,
  uploading,
  document,
  takesFiles,
  mail,
  onText,
  onThink,
  onWeb,
  onFiles,
  onRemovePicture,
  onRemoveDocument,
  onRemoveMail,
  onSend,
  onLater,
  onDeep,
  onStop,
}: {
  text: string;
  think: boolean;
  web: boolean;
  busy: boolean;
  answering: boolean;
  /** There is something to send, and nothing it has to wait for. */
  ready: boolean;
  pictures: string[];
  uploading: boolean;
  document: Document | null;
  /** Not in the Android app yet. */
  takesFiles: boolean;
  /** Who the mail that is talked about is from. */
  mail: string | null;
  onText: (text: string) => void;
  onThink: (think: boolean) => void;
  onWeb: (web: boolean) => void;
  onFiles: (files: File[]) => void;
  onRemovePicture: (id: string) => void;
  onRemoveDocument: () => void;
  onRemoveMail: () => void;
  onSend: () => void;
  /** Send, but let the answer come later. */
  onLater: () => void;
  /** Send, and get a report later. */
  onDeep: () => void;
  onStop: () => void;
}) {
  const box = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);

  useLayoutEffect(() => {
    const element = box.current;
    if (!element) return;
    element.style.height = 'auto';
    element.style.height = `${Math.min(element.scrollHeight, 200)}px`;
  }, [text]);

  function key(event: KeyboardEvent) {
    // On a phone, Enter is the only way to get a new line.
    const phone = matchMedia('(pointer: coarse)').matches;
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing || phone) return;
    event.preventDefault();
    if (!answering && !busy && ready) onSend();
  }

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault();
        onSend();
      }}
    >
      {(document || mail !== null || pictures.length > 0 || uploading) && (
        <div className="attached">
          {document && (
            <span className="chip">
              <span>
                {document.name}
                {document.state !== 'ready' && <small> · {stateWords(document)}</small>}
              </span>
              <button type="button" className="icon" onClick={onRemoveDocument} aria-label={`Fråga inte bara om ${document.name}`}>
                ✕
              </button>
            </span>
          )}
          {mail !== null && (
            <span className="chip">
              <span>Mail från {mail}</span>
              <button type="button" className="icon" onClick={onRemoveMail} aria-label={`Sluta prata om mailet från ${mail}`}>
                ✕
              </button>
            </span>
          )}
          {pictures.map((id) => (
            <span key={id} className="thumb">
              <img src={pictureUrl(id)} alt="Bild att skicka" />
              <button type="button" className="icon" onClick={() => onRemovePicture(id)} aria-label="Ta bort bilden">
                ✕
              </button>
            </span>
          ))}
          {uploading && <small className="muted">Skickar …</small>}
        </div>
      )}
      <textarea
        ref={box}
        rows={1}
        value={text}
        maxLength={30_000}
        onChange={(event) => onText(event.target.value)}
        onKeyDown={key}
        onPaste={(event) => {
          const files = [...event.clipboardData.files];
          // Copied from Word there is both text and a picture of it. The text is meant.
          if (!files.length || event.clipboardData.types.includes('text/plain')) return;
          event.preventDefault();
          onFiles(files);
        }}
        placeholder={document ? 'Fråga om dokumentet …' : mail !== null ? 'Fråga om mailet, eller skriv: svara att …' : 'Skriv något …'}
        aria-label="Meddelande"
        autoFocus={!matchMedia('(pointer: coarse)').matches}
      />
      <div className="composer-row">
        {takesFiles && (
          <button
            type="button"
            className="toggle add"
            onClick={() => picker.current?.click()}
            aria-label="Lägg till bild eller dokument"
            title="Lägg till bild eller dokument"
          >
            +
          </button>
        )}
        <input
          ref={picker}
          type="file"
          accept={`image/*,${DOCUMENT_TYPES}`}
          multiple
          hidden
          onChange={(event) => {
            const files = [...(event.target.files ?? [])];
            event.target.value = ''; // so the same file can be picked again
            onFiles(files);
          }}
        />
        <button
          type="button"
          className="toggle"
          aria-pressed={think}
          onClick={() => onThink(!think)}
          title="Säkrare svar på svåra frågor, men det tar längre tid"
        >
          Tänk efter
        </button>
        {!document && mail === null && (
          <button
            type="button"
            className="toggle"
            aria-pressed={web}
            onClick={() => onWeb(!web)}
            title="Söker på webben före svaret. Sökorden skickas till DuckDuckGo"
          >
            Webb
          </button>
        )}
        {think && mail === null && !(web && !document) && !answering && (
          <button
            type="button"
            className="suggest"
            disabled={busy || !ready}
            onClick={onLater}
            title="Svaret kommer som ett jobb, och du kan chatta vidare så länge"
          >
            Skicka i bakgrunden
          </button>
        )}
        {web && !document && mail === null && !answering && (
          <button
            type="button"
            className="suggest"
            disabled={busy || !ready || !text.trim() || pictures.length > 0}
            onClick={onDeep}
            title="Söker flera gånger och skriver en rapport med källor. Det tar några minuter, och du kan chatta så länge"
          >
            Djupsök i bakgrunden
          </button>
        )}
        {!think && !web && !answering && asksForCode(text) && (
          <button type="button" className="suggest" onClick={() => onThink(true)}>
            Kod blir bättre med Tänk efter. Slå på
          </button>
        )}
        <span className="grow" />
        {answering ? (
          <button type="button" className="primary" onClick={onStop}>
            Stoppa
          </button>
        ) : (
          <button className="primary" disabled={busy || !ready}>
            Skicka
          </button>
        )}
      </div>
    </form>
  );
}
