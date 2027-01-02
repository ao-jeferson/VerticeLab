import test from 'node:test';
import assert from 'node:assert/strict';
import { sanitizeShell, moduleForRoute, MODULE_IDS, SHELL_DEFAULT } from './shell-layout.js';

test('redesenho e o padrao; atual/modulos seguem de reserva', () => {
  assert.equal(SHELL_DEFAULT, 'redesenho');
  assert.equal(sanitizeShell(undefined), 'redesenho');
  assert.equal(sanitizeShell('qualquer'), 'redesenho');
  assert.equal(sanitizeShell('redesenho'), 'redesenho');
  assert.equal(sanitizeShell('atual'), 'atual');
  assert.equal(sanitizeShell('modulos'), 'modulos');
});

test('layout opcional: modulo do topo acende pela rota e pela secao', () => {
  assert.equal(moduleForRoute('inicio-apps'), 'home');
  assert.equal(moduleForRoute('inicio'), 'visao-geral');
  assert.equal(moduleForRoute('operacao'), 'hosts');
  assert.equal(moduleForRoute('gitops'), 'hosts');
  assert.equal(moduleForRoute('historico'), 'hosts');
  assert.equal(moduleForRoute('apps'), 'apps');
  assert.equal(moduleForRoute('loja'), 'loja');
  assert.equal(moduleForRoute('arquivos'), 'arquivos');
  assert.equal(moduleForRoute('configuracoes', 'hosts'), 'hosts');
  assert.equal(moduleForRoute('configuracoes', 'rede'), 'hosts');
  assert.equal(moduleForRoute('configuracoes', 'ia'), 'sistema');
  assert.equal(moduleForRoute('configuracoes', 'aparencia'), 'sistema');
  assert.equal(moduleForRoute('mais'), 'sistema');
  assert.deepEqual(MODULE_IDS, ['home', 'visao-geral', 'hosts', 'apps', 'loja', 'arquivos', 'sistema']);
});
