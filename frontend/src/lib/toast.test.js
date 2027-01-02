import { test } from 'node:test';
import assert from 'node:assert/strict';
import { get } from 'svelte/store';
import { dismissToast, showToast, toasts } from './toast.js';

test('toast entra na fila e sai ao dispensar', () => {
  const id = showToast('Link copiado', 'ok', 0);
  assert.equal(get(toasts).at(-1).text, 'Link copiado');
  dismissToast(id);
  assert.ok(!get(toasts).some((toast) => toast.id === id));
});

test('toast vazio não entra e a fila guarda no máximo três', () => {
  assert.equal(showToast('', 'ok', 0), null);
  const ids = ['a', 'b', 'c', 'd'].map((text) => showToast(text, 'ok', 0));
  assert.equal(get(toasts).length, 3);
  ids.forEach(dismissToast);
});
