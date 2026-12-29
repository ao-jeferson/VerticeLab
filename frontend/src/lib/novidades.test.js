import { test } from 'node:test';
import assert from 'node:assert/strict';
import { shouldShow, markSeen, lastSeen, pick, highlightsFor, UI, KEY } from './novidades.js';

test('mostra quando a versão instalada é diferente da última vista', () => {
  assert.equal(shouldShow('4.7.0', null), true);
  assert.equal(shouldShow('4.7.0', '4.6.0'), true);
  assert.equal(shouldShow('4.7.0', '4.7.0'), false);
  assert.equal(shouldShow('', null), false);
});

test('guarda a versão vista e lê de volta, sem quebrar sem armazenamento', () => {
  const data = {};
  const storage = { getItem: (k) => data[k] ?? null, setItem: (k, v) => { data[k] = v; } };
  markSeen('4.7.0', storage);
  assert.equal(data[KEY], '4.7.0');
  assert.equal(lastSeen(storage), '4.7.0');
  const broken = { getItem() { throw new Error('x'); }, setItem() { throw new Error('x'); } };
  assert.equal(lastSeen(broken), null);
  assert.doesNotThrow(() => markSeen('4.7.0', broken));
});

test('cada destaque tem texto nos três idiomas e a janela também', () => {
  for (const item of highlightsFor('4.7.0')) {
    for (const loc of ['pt-BR', 'en', 'es']) assert.ok(item.text[loc], `falta ${loc}`);
  }
  for (const loc of ['pt-BR', 'en', 'es']) assert.ok(UI[loc].title && UI[loc].close);
});

test('idioma sem tradução cai no inglês', () => {
  assert.equal(pick({ en: 'hi' }, 'fr'), 'hi');
  assert.deepEqual(highlightsFor('9.9.9'), []);
});
