import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizeOpenMode, resolveOpenAction, performOpen } from './open-behavior.js';

test('[C21] automático: nova aba no navegador e também na PWA', () => {
  assert.equal(resolveOpenAction('auto', false), 'tab');
  assert.equal(resolveOpenAction('auto', true), 'tab');
  assert.equal(resolveOpenAction(undefined, true), 'tab');
  assert.equal(normalizeOpenMode('qualquer'), 'auto');
});

test('modos explícitos mandam nos dois contextos', () => {
  for (const standalone of [false, true]) {
    assert.equal(resolveOpenAction('panel', standalone), 'panel');
    assert.equal(resolveOpenAction('tab', standalone), 'tab');
    assert.equal(resolveOpenAction('system', standalone), 'system');
    assert.equal(resolveOpenAction('window', standalone), 'window');
    assert.equal(resolveOpenAction('ask', standalone), 'ask');
  }
});

test('performOpen executa painel, aba e sistema', () => {
  const calls = [];
  const deps = {
    url: 'https://app.exemplo', name: 'app',
    panel: () => calls.push('panel'),
    openWindow: (u, t) => calls.push(`open:${u}:${t}`),
    navigate: (u) => calls.push(`nav:${u}`),
  };
  assert.equal(performOpen({ ...deps, mode: 'panel' }), 'panel');
  assert.equal(performOpen({ ...deps, mode: 'tab' }), 'tab');
  assert.equal(performOpen({ ...deps, mode: 'system' }), 'system');
  assert.deepEqual(calls, ['panel', 'open:https://app.exemplo:_blank', 'nav:https://app.exemplo']);
});

test('abrir explícito no detalhe nunca vira ficar no painel', () => {
  const calls = [];
  const deps = { url: 'https://app.exemplo', explicit: true, panel: () => calls.push('panel'), openWindow: () => calls.push('open') };
  assert.equal(performOpen({ ...deps, mode: 'panel' }), 'tab');
  assert.equal(performOpen({ ...deps, mode: 'auto', standalone: true }), 'tab');
  assert.deepEqual(calls, ['open', 'open']);
});

test('perguntar: OK abre o app, cancelar fica no painel; sem URL, painel', () => {
  const calls = [];
  const deps = { url: 'https://app.exemplo', name: 'app', panel: () => calls.push('panel'), openWindow: () => calls.push('open') };
  assert.equal(performOpen({ ...deps, mode: 'ask', confirmFn: () => true }), 'tab');
  assert.equal(performOpen({ ...deps, mode: 'ask', confirmFn: () => false }), 'panel');
  assert.equal(performOpen({ ...deps, url: '', mode: 'tab' }), 'panel');
  assert.deepEqual(calls, ['open', 'panel', 'panel']);
});

test('[C21] janela/pop-up pede popup e cai para aba se o navegador bloquear', () => {
  const calls = [];
  const ok = { url: 'https://app.exemplo', mode: 'window', openWindow: (u, t, f) => { calls.push(f); return {}; } };
  assert.equal(performOpen(ok), 'window');
  assert.match(calls[0], /popup/);
  let n = 0;
  const blocked = { url: 'https://app.exemplo', mode: 'window', openWindow: (u, t, f) => { calls.push(f); n += 1; return n === 1 ? null : {}; } };
  assert.equal(performOpen(blocked), 'tab');
  assert.equal(calls[2], 'noreferrer');
});
