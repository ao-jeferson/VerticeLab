import test from 'node:test';
import assert from 'node:assert/strict';
import { agentHealthKey, agentUpdateAvailable, isTailnetAddress, licenseView, validHostName } from './hosts.js';

test('cadastro só aceita endereço da tailnet', () => {
  assert.equal(isTailnetAddress('100.73.59.108'), true);
  assert.equal(isTailnetAddress('orfeu.exemplo.ts.net'), true);
  assert.equal(isTailnetAddress('fd7a:115c:a1e0::1'), true);
  assert.equal(isTailnetAddress('192.168.1.20'), false);
  assert.equal(isTailnetAddress('100.200.0.1'), false);
  assert.equal(isTailnetAddress('https://100.64.0.1:8120'), false);
  assert.equal(isTailnetAddress('orfeu.local'), false);
});

test('nome do host segue a regra do servidor', () => {
  assert.equal(validHostName('orfeu'), true);
  assert.equal(validHostName('Orfeu 2'), true);
  assert.equal(validHostName('-orfeu'), false);
  assert.equal(validHostName(''), false);
});

test('licença: grátis até o limite, acima só bloqueia novo', () => {
  assert.deepEqual(
    licenseView({ host_count: 2, effective_limit: 3, can_add: true, over_limit: false, plan: 'free' }),
    { count: 2, limit: 3, unlimited: false, canAdd: true, overLimit: false, plan: 'free' },
  );
  const over = licenseView({ host_count: 5, effective_limit: 3, can_add: false, over_limit: true, plan: 'free' });
  assert.equal(over.canAdd, false);
  assert.equal(over.overLimit, true);
  assert.equal(licenseView({ host_count: 50, effective_limit: null, plan: 'paid' }).unlimited, true);
});

test('saúde do agente sem leitura nunca é ok', () => {
  assert.equal(agentHealthKey({ agent: { health: 'ok' } }), 'hosts.agentOk');
  assert.equal(agentHealthKey({ agent: { health: 'down' } }), 'hosts.agentDown');
  assert.equal(agentHealthKey({}), 'hosts.agentUnknown');
  assert.equal(agentUpdateAvailable({ agent: { update_available: true } }), true);
  assert.equal(agentUpdateAvailable({ agent: { update_available: null } }), false);
});
