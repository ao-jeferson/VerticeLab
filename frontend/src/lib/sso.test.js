import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ssoState, ssoNextStep, canApply } from './sso.js';

const plano = { status: 'plano', domain: 'exemplo.com.br', sso_on: false, authelia_on: false, apply_enabled: true, users_ready: ['jef'], users_missing: [] };

test('sem domínio não liga nada', () => {
  assert.equal(ssoState({ status: 'sem_dominio', domain: '' }), 'sem_dominio');
  assert.equal(ssoNextStep({ status: 'sem_dominio', domain: '' }), 'sso.next.domain');
  assert.equal(canApply({ status: 'sem_dominio', domain: '' }), false);
});

test('authelia desligado, pronto e ligado', () => {
  assert.equal(ssoState(plano), 'desligado');
  assert.equal(ssoNextStep(plano), 'sso.next.install');
  assert.equal(ssoState({ ...plano, authelia_on: true }), 'pronto');
  assert.equal(ssoNextStep({ ...plano, authelia_on: true }), 'sso.next.enablePanel');
  assert.equal(ssoState({ ...plano, authelia_on: true, sso_on: true }), 'ligado');
  assert.equal(ssoNextStep({ ...plano, authelia_on: true, sso_on: true }), 'sso.next.protectApps');
});

test('sem usuário pronto o passo é entrar com a senha local, e aplicar fica fechado', () => {
  const sem = { ...plano, users_ready: [], users_missing: ['jef'] };
  assert.equal(ssoNextStep(sem), 'sso.next.loginFirst');
  assert.equal(canApply(sem), false);
  assert.equal(canApply(plano), true);
  assert.equal(canApply({ ...plano, apply_enabled: false }), false);
  assert.equal(ssoState(null), 'indisponivel');
});
