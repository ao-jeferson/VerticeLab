import { test } from 'node:test';
import assert from 'node:assert/strict';
import { containerMenuItems } from './container-menu.js';

test('[C21] app que abre: nova aba, painel/detalhes, copiar endereço e janela', () => {
  const items = containerMenuItems({ canOpen: true, hasAddress: true, canToggleHidden: true });
  assert.deepEqual(items.map((i) => i.id), ['open-tab', 'details', 'copy-address', 'open-window', 'toggle-hidden']);
  assert.equal(items[0].labelKey, 'grid.openNewTab');
  assert.equal(items[1].labelKey, 'grid.openPanelDetails');
  assert.equal(items[3].labelKey, 'grid.openWindow');
});

test('[C21] parado com endereço: painel/detalhes e copiar, sem abrir', () => {
  assert.deepEqual(containerMenuItems({ hasAddress: true }).map((i) => i.id), ['details', 'copy-address']);
});

test('[C20] container escondido oferece mostrar; sem endereço, só detalhes', () => {
  assert.equal(containerMenuItems({ hidden: true, canToggleHidden: true })[1].labelKey, 'grid.showContainer');
  assert.deepEqual(containerMenuItems().map((i) => i.id), ['details']);
});

test('pin no menu: fixar e desafixar', () => {
  assert.equal(containerMenuItems({ canPin: true }).at(-1).labelKey, 'grid.pin');
  assert.equal(containerMenuItems({ canPin: true, pinned: true }).at(-1).labelKey, 'grid.unpin');
});
