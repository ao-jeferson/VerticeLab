import test from 'node:test';
import assert from 'node:assert/strict';
import { SETTLE_MS, tunnelView } from './tunnel.js';

test('conectado aparece na hora', () => {
  assert.equal(tunnelView('connected', 0).tone, 'ok');
});

test('falha no começo ainda é espera: o túnel novo pode levar segundos para valer', () => {
  for (const state of ['', 'connecting', 'rejected', 'network']) assert.equal(tunnelView(state, SETTLE_MS - 1).tone, 'wait');
});

test('passado o prazo, diz o motivo', () => {
  assert.match(tunnelView('rejected', SETTLE_MS).text, /recusou o token/);
  assert.match(tunnelView('network', SETTLE_MS).text, /7844/);
  assert.equal(tunnelView('connecting', SETTLE_MS).tone, 'warn');
  assert.equal(tunnelView('off', SETTLE_MS).tone, 'error');
});
