import { expect, test } from 'vitest';

import { withoutLatex } from './formulas';

test('formulas become text', () => {
  expect(withoutLatex('Anna betalar $2 \\times 210 = 420$ kr.')).toBe('Anna betalar 2 × 210 = 420 kr.');
  expect(withoutLatex('Så $X = \\frac{840}{4} = 210$, alltså')).toBe('Så X = 840/4 = 210, alltså');
  expect(withoutLatex('$$\\frac{a + b}{2}$$')).toBe('(a + b)/2');
  expect(withoutLatex('\\(r^2 \\cdot \\pi\\) och $50\\%$')).toBe('r² · π och 50%');
  expect(withoutLatex('($A = 2B$).')).toBe('(A = 2B).');
});

test('code and prices are left alone', () => {
  for (const same of ['Den kostar $5 och den $6.', 'echo `$HOME och $PATH`', '```bash\necho $A $B$\n```', 'Skriv $5, inte 5$', '```\n$x$'])
    expect(withoutLatex(same)).toBe(same);
});
