import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { COMPONENTS, searchComponents } from '../template/kit/components.js';

test('busca ignora acentos e encontra por classe', () => {
  assert.deepEqual(searchComponents('BOTOES').map((c) => c.id), ['botoes']);
  assert.ok(searchComponents('vl-table').some((c) => c.id === 'tabela'));
  assert.equal(searchComponents('').length, COMPONENTS.length);
});

test('toda classe do kit existe no template.css', () => {
  const css = readFileSync(new URL('../template/template.css', import.meta.url), 'utf8');
  for (const c of COMPONENTS)
    for (const [cls] of c.code.matchAll(/vl-[a-z-]+/g)) assert.ok(css.includes(`.${cls}`), `${cls} em ${c.id}`);
});
