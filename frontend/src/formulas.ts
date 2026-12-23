/** The model writes formulas as LaTeX, whatever it is told. Simple ones read well as text. */

const SIGNS: Record<string, string> = {
  times: '×', cdot: '·', div: '÷', pm: '±', approx: '≈', neq: '≠', ne: '≠', leq: '≤', le: '≤', geq: '≥', ge: '≥',
  rightarrow: '→', to: '→', implies: '⇒', pi: 'π', infty: '∞', sum: '∑', degree: '°', circ: '°', quad: ' ',
  left: '', right: '',
};

function plain(formula: string): string {
  return formula
    .replace(/\\(?:text|mathrm|mathbf|boxed)\{([^{}]*)\}/g, '$1')
    .replace(/\\d?frac\{([^{}]*)\}\{([^{}]*)\}/g, (_, over: string, under: string) =>
      [over, under].map((part) => (/^[\w.,]+$/.test(part.trim()) ? part.trim() : `(${part.trim()})`)).join('/'),
    )
    .replace(/\\sqrt\{([^{}]*)\}/g, '√($1)')
    .replace(/\\([a-zA-Z]+) ?/g, (all, name: string) => {
      const sign = SIGNS[name];
      return sign === undefined ? all : all.endsWith(' ') && sign ? `${sign} ` : sign;
    })
    .replace(/\\([%$,;! ])/g, (_, sign: string) => (sign === '%' || sign === '$' ? sign : ' '))
    .replace(/\^\{?2\}?(?!\d)/g, '²')
    .replace(/\^\{?3\}?(?!\d)/g, '³')
    .replace(/\*/g, '\\*')
    .trim();
}

/** Between two prices there are words. */
const isFormula = (inside: string) => !/\p{L}{3}/u.test(inside.replace(/\\[a-zA-Z]+(\{[^{}]*\})?/g, ''));

/** Code is left as it is, and so are prices in dollars. */
export function withoutLatex(text: string): string {
  return text
    .split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/)
    .map((part, i) =>
      i % 2
        ? part
        : part
            .replace(/\$\$([\s\S]{1,400}?)\$\$/g, (_, f: string) => plain(f))
            .replace(/\\\[([\s\S]{1,400}?)\\\]/g, (_, f: string) => plain(f))
            .replace(/\\\(([^\n]{1,200}?)\\\)/g, (_, f: string) => plain(f))
            .replace(/(?<![\w$\\])\$(?=\S)([^$\n]{1,200}?)(?<=\S)\$(?![\w$])/g, (all, f: string) => (isFormula(f) ? plain(f) : all)),
    )
    .join('');
}
