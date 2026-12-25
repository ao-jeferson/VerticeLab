import test from 'node:test';
import assert from 'node:assert/strict';
import { appGitops } from './live.js';

test('atualizar na hora descarta a leitura antiga que chega depois', async (t) => {
  const waiting = [];
  t.mock.method(globalThis, 'fetch', () => new Promise((resolve) => {
    waiting.push((state) => resolve({ ok: true, json: async () => ({ drift: { state } }) }));
  }));
  const store = appGitops('gitea');
  let seen;
  const stop = store.subscribe((v) => (seen = v.data?.drift.state));
  t.after(stop);
  const refreshed = store.refresh();
  waiting[1]('ok');
  await refreshed;
  assert.equal(seen, 'ok');
  waiting[0]('drift');
  await new Promise((r) => setTimeout(r, 5));
  assert.equal(seen, 'ok');

});
