import assert from 'node:assert/strict';
import test from 'node:test';
import { canOpenTerminal, hostAddress, sortHosts, validSshPort, validSshUser } from './tailscale-terminal.js';

test('usuário e porta SSH seguem a regra do servidor', () => {
  assert.equal(validSshUser('jao'), true);
  assert.equal(validSshUser('_admin-1'), true);
  assert.equal(validSshUser('root;rm'), false);
  assert.equal(validSshUser('-oProxyCommand=x'), false);
  assert.equal(validSshPort(22), true);
  assert.equal(validSshPort(0), false);
  assert.equal(validSshPort(70000), false);
});

test('terminal só abre online, configurado e com chave', () => {
  const host = { online: true, ssh_configured: true, addresses: ['fd7a:115c:a1e0::1', '100.64.0.9'] };
  assert.equal(canOpenTerminal(host, { configured: true }), true);
  assert.equal(canOpenTerminal({ ...host, online: false }, { configured: true }), false);
  assert.equal(canOpenTerminal(host, { configured: false }), false);
  assert.equal(hostAddress(host), '100.64.0.9');
});

test('online primeiro, depois nome', () => {
  const hosts = sortHosts([
    { name: 'zzz', online: false },
    { name: 'bbb', online: true },
    { name: 'aaa', online: true },
  ]);
  assert.deepEqual(hosts.map((h) => h.name), ['aaa', 'bbb', 'zzz']);
});
