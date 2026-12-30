import test from 'node:test';
import assert from 'node:assert/strict';
import { copyText, copyTextDeferred } from './clipboard.js';

function setNavigator(value) {
  Object.defineProperty(globalThis, 'navigator', { value, configurable: true });
}

function stubDocument() {
  const areas = [];
  globalThis.document = {
    body: { append: (el) => areas.push(el) },
    createElement: () => ({
      style: {},
      setAttribute() {},
      focus() {},
      select() {},
      setSelectionRange() {},
      remove() {},
    }),
    execCommand: () => true,
  };
  return areas;
}

test('copia pelo clipboard quando o navegador deixa', async () => {
  let written = '';
  setNavigator({ clipboard: { writeText: async (t) => { written = t; } } });
  assert.equal(await copyText('linha do log'), true);
  assert.equal(written, 'linha do log');
});

test('sem clipboard, cai para a textarea selecionada', async () => {
  const areas = stubDocument();
  setNavigator({ clipboard: { writeText: async () => { throw new Error('bloqueado'); } } });
  assert.equal(await copyText('log inteiro'), true);
  assert.equal(areas[0].value, 'log inteiro');
});

test('cópia adiada nasce no clique com ClipboardItem', async () => {
  let item = null;
  globalThis.ClipboardItem = class { constructor(data) { this.data = data; } };
  setNavigator({ clipboard: { write: async (items) => { item = items[0]; } } });
  const ok = await copyTextDeferred(Promise.resolve('últimas linhas'));
  assert.equal(ok, true);
  const blob = await item.data['text/plain'];
  assert.equal(await blob.text(), 'últimas linhas');
  delete globalThis.ClipboardItem;
});
