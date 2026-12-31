import { test } from 'node:test';
import assert from 'node:assert/strict';
import { containerMenuItems } from './container-menu.js';

test('[C20] menu tem detalhes e ocultar quando a tela permite esconder', () => {
  assert.deepEqual(containerMenuItems({ canToggleHidden: true }).map((i) => i.id), ['details', 'toggle-hidden']);
  assert.equal(containerMenuItems({ canToggleHidden: true })[1].labelKey, 'grid.hideContainer');
});

test('[C20] container escondido oferece mostrar', () => {
  assert.equal(containerMenuItems({ hidden: true, canToggleHidden: true })[1].labelKey, 'grid.showContainer');
});

test('[C20] sem permissão de esconder, só detalhes', () => {
  assert.deepEqual(containerMenuItems().map((i) => i.id), ['details']);
});
