import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sortRows, nextSort } from './sort.js';

const rows = [
  { name: 'nextcloud', size: 889 },
  { name: 'Anchor', size: null },
  { name: 'app10', size: 2 },
  { name: 'app2', size: 300 },
];

test('texto ordena em pt-BR, sem diferenciar maiúsculas, com números naturais', () => {
  assert.deepEqual(sortRows(rows, { key: 'name', dir: 'asc' }, { name: 'text' }).map((r) => r.name), ['Anchor', 'app2', 'app10', 'nextcloud']);
});

test('número em ordem decrescente, com ausentes sempre no fim', () => {
  const out = sortRows(rows, { key: 'size', dir: 'desc' }, { size: 'number' }).map((r) => r.name);
  assert.deepEqual(out, ['nextcloud', 'app2', 'app10', 'Anchor']);
  const asc = sortRows(rows, { key: 'size', dir: 'asc' }, { size: 'number' }).map((r) => r.name);
  assert.equal(asc.at(-1), 'Anchor');
});

test('não altera a lista original e aceita lista vazia ou sem ordenação', () => {
  const copy = rows.slice();
  sortRows(rows, { key: 'name', dir: 'desc' }, { name: 'text' });
  assert.deepEqual(rows, copy);
  assert.deepEqual(sortRows(undefined, { key: 'name', dir: 'asc' }), []);
  assert.deepEqual(sortRows(rows, null), rows);
});

test('nextSort inverte a mesma coluna e começa outra pelo primeiro sentido dela', () => {
  assert.deepEqual(nextSort({ key: 'name', dir: 'asc' }, 'name'), { key: 'name', dir: 'desc' });
  assert.deepEqual(nextSort({ key: 'name', dir: 'asc' }, 'size', 'desc'), { key: 'size', dir: 'desc' });
});
