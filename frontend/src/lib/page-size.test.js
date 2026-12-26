import test from 'node:test';
import assert from 'node:assert/strict';
import { pageSize, savePageSize } from './page-size.js';

test('sem armazenamento no navegador, vale o padrão', () => {
  savePageSize('loja', 50);
  assert.equal(pageSize('loja', 20), 20);
});

test('guarda uma escolha por lista, inclusive todos, e ignora valor estranho', () => {
  const data = {};
  globalThis.localStorage = { getItem: (k) => data[k] ?? null, setItem: (k, v) => { data[k] = v; } };
  savePageSize('loja', 0);
  savePageSize('alertas', 7);
  assert.equal(pageSize('loja', 20), 0);
  assert.equal(pageSize('alertas', 10), 10);
  delete globalThis.localStorage;
});
