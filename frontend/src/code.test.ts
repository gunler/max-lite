import { expect, test } from 'vitest';

import { asksForCode, fileName, language } from './code';

test('knows a question about code from other questions', () => {
  for (const yes of [
    'Skriv en funktion som vänder på en sträng',
    'Kan du göra ett skript? Gör det i Python.',
    'Rätta buggen i koden',
    'skapa en sql-fråga',
  ])
    expect(asksForCode(yes), yes).toBe(true);
  for (const no of ['Skriv en dikt om havet', 'Vad är Python?', 'Skriv ett mejl om programmering', 'Hej!'])
    expect(asksForCode(no), no).toBe(false);
});

test('names the language and the file', () => {
  expect(language('language-py', '')).toBe('python');
  expect(language('language-HTML', '')).toBe('html');
  expect(language(undefined, 'import os\n')).toBe('python');
  expect(language(undefined, 'Hej på dig')).toBe('');
  expect(fileName('python')).toBe('kod.py');
  expect(fileName('brainf')).toBe('kod.txt');
});
