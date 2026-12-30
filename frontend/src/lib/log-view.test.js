import test from 'node:test';
import assert from 'node:assert/strict';
import { linesAfterClear } from './log-view.js';

test('sem limpeza mostra tudo', () => {
  assert.deepEqual(linesAfterClear(['a', 'b'], null), ['a', 'b']);
  assert.deepEqual(linesAfterClear(['a'], []), ['a']);
});

test('limpar esconde o retrato e linhas novas aparecem', () => {
  assert.deepEqual(linesAfterClear(['a', 'b'], ['a', 'b']), []);
  assert.deepEqual(linesAfterClear(['a', 'b', 'c'], ['a', 'b']), ['c']);
});

test('janela deslizante: sobreposição parcial ainda reconhece o novo', () => {
  assert.deepEqual(linesAfterClear(['b', 'c', 'd'], ['a', 'b']), ['c', 'd']);
});

test('log girou por inteiro: tudo é novo', () => {
  assert.deepEqual(linesAfterClear(['x', 'y'], ['a', 'b']), ['x', 'y']);
  assert.deepEqual(linesAfterClear([], ['a']), []);
});
