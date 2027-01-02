import { test } from 'node:test';
import assert from 'node:assert/strict';
import { contextMenuItems } from './context-menu.js';

const ids = (items) => items.map((i) => i.id);

test('campo editável com seleção: recortar, copiar, colar, selecionar tudo', () => {
  const items = contextMenuItems({ kind: 'editable', hasSelection: true });
  assert.deepEqual(ids(items), ['cut', 'copy', 'paste', 'selectAll']);
  assert.ok(items.every((i) => !i.disabled));
  assert.equal(items[0].labelKey, 'context.cut');
});

test('campo somente leitura sem seleção: só copiar página não entra, itens desabilitados', () => {
  const items = contextMenuItems({ kind: 'editable', readOnly: true });
  assert.deepEqual(items.map((i) => i.disabled), [true, true, true, false]);
});

test('link com seleção oferece copiar texto; sem seleção, não', () => {
  assert.deepEqual(ids(contextMenuItems({ kind: 'link', hasSelection: true })), ['openLink', 'openLinkTab', 'copyLink', 'copy']);
  assert.deepEqual(ids(contextMenuItems({ kind: 'link' })), ['openLink', 'openLinkTab', 'copyLink']);
});

test('imagem: abrir, copiar endereço e salvar', () => {
  assert.deepEqual(ids(contextMenuItems({ kind: 'image' })), ['openImage', 'copyImageAddress', 'saveImage']);
});

test('seleção de texto: copiar', () => {
  assert.deepEqual(ids(contextMenuItems({ kind: 'selection', hasSelection: true })), ['copy', 'copyPageAddress']);
});

test('terminal: copiar depende de seleção, colar sempre', () => {
  assert.deepEqual(contextMenuItems({ kind: 'terminal' }).map((i) => i.disabled), [true, false]);
});

test('página logado: navegação, endereço, busca e aparência; deslogado sem busca', () => {
  assert.deepEqual(ids(contextMenuItems({ kind: 'page', canSearch: true, canSettings: true })),
    ['back', 'forward', 'reload', 'copyPageAddress', 'search', 'appearance']);
  assert.deepEqual(ids(contextMenuItems({ kind: 'page' })), ['back', 'forward', 'reload', 'copyPageAddress']);
});
