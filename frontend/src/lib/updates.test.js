import test from 'node:test';
import assert from 'node:assert/strict';
import { changeText, lastResult, targets, updateState } from './updates.js';

const web = { service: 'web', tag: '1.2.0', minor: { tag: '1.3.0', size: 10 }, major: { tag: '2.0.0', size: 20 }, error: '' };
const cache = { service: 'cache', tag: 'latest', minor: { tag: 'latest', version: '7.4', size: 5 }, major: null, error: '' };

test('diz de qual versão para qual', () => {
  assert.equal(changeText(web, web.minor), '1.2.0 → 1.3.0');
  assert.equal(changeText(cache, cache.minor), 'latest: imagem mais recente (7.4)');
});

test('versão principal leva junto os outros serviços', () => {
  assert.deepEqual(targets([web, cache], true).map((t) => t.text), ['1.2.0 → 2.0.0', 'latest: imagem mais recente (7.4)']);
  assert.deepEqual(targets([cache], true), []);
});

test('registro fora do ar não aparece como em dia', () => {
  assert.equal(updateState({ available: false, ignored: false, services: [{ error: 'x' }] }).labelKey, 'av.update.stateUnverified');
  assert.equal(updateState({ available: false, ignored: false, services: [web] }).labelKey, 'av.update.stateUpToDate');
});

test('atualização desfeita diz o motivo', () => {
  const r = lastResult({ state: 'reverted', at: '2026-12-26T12:00:00Z', message: 'web parou', change: '1.2.0 para 1.3.0' });
  assert.equal(r.tone, 'amber');
  assert.match(r.text, /desfeita: web parou/);
});
