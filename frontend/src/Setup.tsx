import { useState } from 'react';
import type { FormEvent } from 'react';

import { api, words } from './api';
import type { Profile } from './api';
import { Mascot } from './figure/Mascot';
import { LookFields, ToneFields } from './ProfileFields';

/** The first start: the figure asks who it is to be. */
export function Setup({ profile, onDone }: { profile: Profile; onDone: (profile: Profile) => void }) {
  const [draft, setDraft] = useState<Profile>({ ...profile, name: '' });
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const change = (more: Partial<Profile>) => setDraft((now) => ({ ...now, ...more }));
  const name = draft.name.trim();

  async function save(chosen: Profile) {
    setBusy(true);
    setProblem('');
    try {
      onDone(await api.saveProfile(chosen));
    } catch (error) {
      setProblem(words(error));
      setBusy(false);
    }
  }

  function next(event: FormEvent) {
    event.preventDefault();
    if (step < 2) setStep(step + 1);
    else void save(draft);
  }

  return (
    <main className="pair setup">
      <Mascot
        accent={draft.accent}
        accessory={draft.accessory}
        size={170}
        status={problem ? 'error' : step === 2 ? 'done' : step === 0 && name ? 'listening' : 'resting'}
      />
      <h1 aria-live="polite">
        {step === 0 && 'Ny agent på plats. Vad är mitt kodnamn?'}
        {step === 1 && `${name}, uppfattat. Vilken förklädnad tar jag?`}
        {step === 2 && 'Ingen känner igen mig. Hur ska jag låta?'}
      </h1>
      <form onSubmit={next}>
        {step === 0 && (
          <input
            value={draft.name}
            onChange={(event) => change({ name: event.target.value })}
            placeholder="Till exempel Räven"
            aria-label="Namn"
            maxLength={24}
            autoComplete="off"
            autoFocus
          />
        )}
        {step === 1 && <LookFields profile={draft} onChange={change} />}
        {step === 2 && <ToneFields profile={draft} onChange={change} />}
        <p className="problem" role="alert">
          {problem}
        </p>
        <div className="row">
          {step === 0 ? (
            <button type="button" disabled={busy} onClick={() => void save(profile)}>
              Hoppa över
            </button>
          ) : (
            <button type="button" disabled={busy} onClick={() => setStep(step - 1)}>
              Tillbaka
            </button>
          )}
          <span className="grow muted">{step + 1} av 3</span>
          <button className="primary" disabled={busy || !name}>
            {step === 2 ? 'Klart' : 'Nästa'}
          </button>
        </div>
      </form>
      <p className="muted">
        <small>Allt går att ändra senare under Anpassa.</small>
      </p>
    </main>
  );
}
