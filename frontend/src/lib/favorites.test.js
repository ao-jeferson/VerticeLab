import test from 'node:test';
import assert from 'node:assert/strict';
import { nextCopyId, readFavorites, toggleFavorite, writeFavorites } from './favorites.js';

const memory = () => {
  const data = new Map();
  return { getItem: (k) => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, String(v)) };
};

test('fixar e desafixar alterna o app sem repetir', () => {
  assert.deepEqual(toggleFavorite([], 'sonarr'), ['sonarr']);
  assert.deepEqual(toggleFavorite(['sonarr'], 'sonarr'), []);
  assert.deepEqual(toggleFavorite(['a'], 'b'), ['a', 'b']);
});

test('favoritos guardados voltam ao abrir, e lixo no armazenamento é ignorado', () => {
  const storage = memory();
  writeFavorites(['sonarr', 'radarr'], storage);
  assert.deepEqual(readFavorites(storage), ['sonarr', 'radarr']);
  storage.setItem('vl-loja-favoritas', '{não é json');
  assert.deepEqual(readFavorites(storage), []);
  storage.setItem('vl-loja-favoritas', JSON.stringify([1, 'ok']));
  assert.deepEqual(readFavorites(storage), ['ok']);
});

test('cópia usa o sufixo 2, ou o próximo livre', () => {
  assert.equal(nextCopyId('sonarr', []), 'sonarr2');
  assert.equal(nextCopyId('sonarr', ['sonarr2']), 'sonarr3');
});
