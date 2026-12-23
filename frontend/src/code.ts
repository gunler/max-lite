/** Which code can be run and saved, and when a question seems to be about code. */

const ENDINGS: Record<string, string> = {
  python: 'py', py: 'py', javascript: 'js', js: 'js', typescript: 'ts', ts: 'ts', bash: 'sh', sh: 'sh', shell: 'sh',
  powershell: 'ps1', html: 'html', css: 'css', json: 'json', sql: 'sql', yaml: 'yaml', yml: 'yaml', c: 'c', cpp: 'cpp',
  csharp: 'cs', java: 'java', go: 'go', rust: 'rs', markdown: 'md', xml: 'xml', csv: 'csv',
};

export function language(className: string | undefined, code: string): string {
  const named = /language-([\w+#-]+)/.exec(className ?? '')?.[1]?.toLowerCase();
  if (named) return named === 'py' || named === 'python3' ? 'python' : named;
  // The model sometimes forgets to say so.
  return /^(def \w+\(|import \w+|from \w+ import |print\()/m.test(code) ? 'python' : '';
}

export const fileName = (lang: string) => `kod.${ENDINGS[lang] ?? 'txt'}`;

const MAKE = /\b(skriv|gör|skapa|bygg|koda|programmera|rätta|fixa|felsök|förbättra|ändra)\b/i;
const CODE =
  /\b(kod(en)?|python|skript(et)?|script(et)?|funktion(en)?|program(met)?|sql|bash|powershell|javascript|regex|html|css|algoritm(en)?|bugg(en)?)(?![\wåäö])/i;

/** Thinking makes code much better, so the app suggests it. */
export const asksForCode = (text: string) => MAKE.test(text) && CODE.test(text);
