import { useState } from 'react';
import type { FormEvent } from 'react';

import { Mascot } from './figure/Mascot';
import { api, words } from './api';
import { DEFAULT_PROFILE } from './look';

const guess = () => (/Android|iPhone|iPad|Mobile/.test(navigator.userAgent) ? 'Mobilen' : 'Datorn');

export function Pair({ onPaired }: { onPaired: () => void }) {
  const [code, setCode] = useState('');
  const [name, setName] = useState(guess);
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem('');
    try {
      await api.pair(code, name);
      onPaired();
    } catch (error) {
      setProblem(words(error));
      setBusy(false);
    }
  }

  return (
    <main className="pair">
      <Mascot
        accent={DEFAULT_PROFILE.accent}
        accessory={DEFAULT_PROFILE.accessory}
        size={170}
        status={problem ? 'error' : code ? 'listening' : 'resting'}
      />
      <h1>Vi har inte setts förut. Har du koden?</h1>
      <p>
        Skriv engångskoden som visades när MAX Lite startades eller installerades. En ny får du med <code>max-lite-007 kod</code> på din Jetson,
        eller under Enheter på en enhet som redan är kopplad.
      </p>
      <form onSubmit={(event) => void submit(event)}>
        <label>
          Engångskod
          <input
            className="code-input"
            value={code}
            onChange={(event) => setCode(event.target.value)}
            placeholder="ABCD-EFGH"
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            maxLength={20}
            autoFocus
            required
          />
        </label>
        <label>
          Vad ska enheten heta?
          <input value={name} onChange={(event) => setName(event.target.value)} maxLength={60} />
        </label>
        <p className="problem" role="alert">
          {problem}
        </p>
        <button className="primary" disabled={busy || !code.trim()}>
          Koppla
        </button>
      </form>
    </main>
  );
}
