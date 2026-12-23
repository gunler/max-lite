import { useEffect, useRef, useState } from 'react';

import type { Document } from './api';
import type { useDocuments } from './useDocuments';

export const DOCUMENT_TYPES = '.pdf,.docx,.txt,.md';

export function stateWords(d: Document): string {
  if (d.state === 'waiting') return 'Väntar på sin tur';
  if (d.state === 'reading') return d.total ? `Läser inskannad sida ${Math.min(d.done + 1, d.total)} av ${d.total}` : 'Läser …';
  return d.state === 'error' ? d.problem : 'Läst';
}

export function Library({
  open,
  shelf,
  onChoose,
  onSummarize,
  onClose,
}: {
  open: boolean;
  shelf: ReturnType<typeof useDocuments>;
  /** Ask about just this one. */
  onChoose: (id: string) => void;
  /** Reads all of it, in the background. */
  onSummarize: (id: string) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const [sending, setSending] = useState(0);

  useEffect(() => {
    const element = dialog.current;
    if (open && !element?.open) element?.showModal();
    if (!open && element?.open) element.close();
  }, [open]);

  async function add(files: File[]) {
    setSending(files.length);
    for (const file of files) {
      await shelf.add(file);
      setSending((left) => left - 1);
    }
  }

  return (
    <dialog
      ref={dialog}
      className="drawer right"
      aria-label="Dokument"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && onClose()}
      onDragOver={(event) => event.preventDefault()}
      onDrop={(event) => {
        event.preventDefault();
        event.stopPropagation();
        void add([...event.dataTransfer.files]);
      }}
    >
      <div className="drawer-body">
        <header>
          <h2>Dokument</h2>
          <button type="button" className="icon" onClick={onClose} aria-label="Stäng">
            ✕
          </button>
        </header>
        <p className="muted">
          <small>Jag letar här när du frågar något, och visar var svaret står. PDF, Word, text och Markdown, högst 50 MB.</small>
        </p>
        <button type="button" className="primary" disabled={sending > 0} onClick={() => picker.current?.click()}>
          {sending > 0 ? 'Skickar …' : 'Lägg till dokument'}
        </button>
        <input
          ref={picker}
          type="file"
          accept={DOCUMENT_TYPES}
          multiple
          hidden
          onChange={(event) => {
            const files = [...(event.target.files ?? [])];
            event.target.value = ''; // so the same file can be picked again
            void add(files);
          }}
        />
        <p className="problem" role="alert">
          {shelf.problem}
        </p>
        <ul className="list">
          {shelf.documents?.map((d) => (
            <li key={d.id}>
              {asking === d.id ? (
                <>
                  <span className="grow">Ta bort dokumentet?</span>
                  <button type="button" className="danger" onClick={() => void shelf.remove(d.id).then(() => setAsking(null))}>
                    Ta bort
                  </button>
                  <button type="button" onClick={() => setAsking(null)}>
                    Nej
                  </button>
                </>
              ) : (
                <>
                  <span className="grow memory">
                    {d.name}
                    <small className={d.state === 'error' ? 'problem' : ''}>{stateWords(d)}</small>
                  </span>
                  {d.state === 'ready' && (
                    <>
                      <button
                        type="button"
                        onClick={() => {
                          onChoose(d.id);
                          onClose();
                        }}
                        aria-label={`Fråga om ${d.name}`}
                      >
                        Fråga
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          onSummarize(d.id);
                          onClose();
                        }}
                        aria-label={`Sammanfatta hela ${d.name}`}
                        title="Läser hela dokumentet i bakgrunden"
                      >
                        Sammanfatta
                      </button>
                    </>
                  )}
                  {d.state === 'error' && (
                    <button type="button" onClick={() => void shelf.retry(d.id)}>
                      Försök igen
                    </button>
                  )}
                  <button type="button" className="icon" onClick={() => setAsking(d.id)} aria-label={`Ta bort ${d.name}`}>
                    ✕
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
        {shelf.documents?.length === 0 && <p className="muted">Inga dokument än.</p>}
      </div>
    </dialog>
  );
}
