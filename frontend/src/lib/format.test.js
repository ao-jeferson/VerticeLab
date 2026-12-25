import test from 'node:test';
import assert from 'node:assert/strict';
import { formatBytes, stripAnsi } from './format.js';

test('tamanho legível', () => {
  assert.equal(formatBytes(0), '0 B');
  assert.equal(formatBytes(1572864), '1,5 MB');
  assert.equal(formatBytes(200 * 1024 ** 2), '200 MB');
  assert.equal(formatBytes(null), '—');
});

test('log sem códigos de cor nem título de janela', () => {
  assert.equal(stripAnsi('\x1b[32mok\x1b[0m\r\n\x1b]0;app\x07fim'), 'ok\nfim');
});
