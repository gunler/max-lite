import { createContext, memo, useContext, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import ReactMarkdown from 'react-markdown';
import type { Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';

import type { Run } from './api';
import { fileName, language } from './code';
import { withoutLatex } from './formulas';

/** navigator.clipboard only exists over https, and we are on plain http. */
async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const box = document.createElement('textarea');
    box.value = text;
    box.style.position = 'fixed';
    box.style.opacity = '0';
    document.body.append(box);
    box.select();
    const ok = document.execCommand('copy');
    box.remove();
    return ok;
  }
}

function download(text: string, name: string) {
  if (window.maxLiteAndroid) {
    window.maxLiteAndroid.save(name, text);
    return;
  }
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/** What can be done with the code in one answer. Nothing while it is being written. */
export interface Runner {
  runs: Run[];
  /** The code that runs now, here or in another answer. */
  running: string | null;
  onRun: (code: string) => void;
  /** Asks the model to repair it. Missing when it cannot answer now, or for older answers. */
  onFix?: (() => void) | undefined;
}

const RunnerContext = createContext<Runner | null>(null);

const RESULTS: Record<Run['state'], string> = {
  ok: 'Klart',
  error: 'Koden kraschade',
  timeout: 'Avbröts: den blev inte klar i tid',
  flood: 'Avbröts: den skrev ut för mycket',
  memory: 'Avbröts: minnet tog slut',
  broken: 'Körningen avbröts',
};

function Code({ children }: { children?: ReactNode }) {
  const pre = useRef<HTMLPreElement>(null);
  const runner = useContext(RunnerContext);
  const [label, setLabel] = useState('Kopiera');
  const [code, setCode] = useState({ text: '', lang: '' });
  useEffect(() => {
    if (label === 'Kopiera') return;
    const timer = setTimeout(() => setLabel('Kopiera'), 1500);
    return () => clearTimeout(timer);
  }, [label]);
  useEffect(() => {
    const text = pre.current?.textContent ?? '';
    const lang = language(pre.current?.querySelector('code')?.className, text);
    setCode((now) => (now.text === text && now.lang === lang ? now : { text, lang }));
  }, [children]);

  const run = runner?.runs.find((one) => one.code === code.text);
  const mine = runner !== null && runner.running === code.text;
  return (
    <div className="code">
      <div className="code-bar">
        <small className="muted">{code.lang}</small>
        <span className="grow" />
        <button type="button" onClick={() => void copy(code.text).then((ok) => setLabel(ok ? 'Kopierat' : 'Gick inte'))}>
          {label}
        </button>
        <button type="button" onClick={() => download(code.text, fileName(code.lang))}>
          Ladda ner
        </button>
        {runner && code.lang === 'python' && (
          <button
            type="button"
            className="run"
            disabled={runner.running !== null}
            onClick={() => runner.onRun(code.text)}
            title="Körs i en låst sandlåda, utan internet och utan dina filer"
          >
            {mine ? 'Kör …' : run ? 'Kör igen' : 'Kör'}
          </button>
        )}
      </div>
      <pre ref={pre}>{children}</pre>
      {run && !mine && (
        <div className={`result ${run.state}`} role="status">
          <div className="code-bar">
            <small>
              {RESULTS[run.state]} · {run.seconds < 0.1 ? 'under 0,1' : run.seconds.toLocaleString('sv-SE', { maximumFractionDigits: 1 })} s
            </small>
            <span className="grow" />
            {run.state !== 'ok' && runner?.onFix && (
              <button type="button" onClick={runner.onFix}>
                Be om rättning
              </button>
            )}
          </div>
          {run.output.trim() ? <samp>{run.output}</samp> : <small className="muted">Koden skrev inte ut något.</small>}
        </div>
      )}
    </div>
  );
}

// Outside the component: new functions would make React build every code block again.
const COMPONENTS: Components = {
  pre: ({ children }) => <Code>{children}</Code>,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  ),
  table: ({ children }) => (
    <div className="table">
      <table>{children}</table>
    </div>
  ),
  // The model cannot show pictures, only addresses to them.
  img: ({ alt }) => <em>{alt || 'bild'}</em>,
};
const PLUGINS = [remarkGfm];

const Text = memo(function Text({ text }: { text: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown remarkPlugins={PLUGINS} components={COMPONENTS}>
        {withoutLatex(text)}
      </ReactMarkdown>
    </div>
  );
});

export function Markdown({ text, runner = null }: { text: string; runner?: Runner | null }) {
  return (
    <RunnerContext value={runner}>
      <Text text={text} />
    </RunnerContext>
  );
}
