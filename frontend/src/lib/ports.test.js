import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sortPorts, filterPorts, ownerName, exposureKey } from './ports.js';

const items = [
  { porta: 8000, protocolo: 'tcp', endereco: '0.0.0.0', exposicao: 'todas', container: 'verticelab-ui', processo: '', servico_conhecido: '' },
  { porta: 22, protocolo: 'tcp', endereco: '0.0.0.0', exposicao: 'todas', container: '', processo: 'sshd', pid: 900, servico_conhecido: 'SSH' },
  { porta: 5355, protocolo: 'udp', endereco: '0.0.0.0', exposicao: 'todas', container: '', processo: '', servico_conhecido: 'LLMNR' },
  { porta: 43097, protocolo: 'tcp', endereco: '127.0.0.1', exposicao: 'local', container: '', processo: '', servico_conhecido: '' },
];

test('ordena por porta e protocolo', () => {
  assert.deepEqual(sortPorts(items).map((p) => p.porta), [22, 5355, 8000, 43097]);
});

test('busca por dono, serviço conhecido e número', () => {
  assert.deepEqual(filterPorts(items, 'ssh').map((p) => p.porta), [22]);
  assert.deepEqual(filterPorts(items, 'vertice').map((p) => p.porta), [8000]);
  assert.deepEqual(filterPorts(items, '5355').map((p) => p.protocolo), ['udp']);
  assert.equal(filterPorts(items, '').length, 4);
});

test('dono: app, container, processo ou vazio honesto', () => {
  assert.equal(ownerName(items[0], () => 'VerticeLab'), 'VerticeLab');
  assert.equal(ownerName(items[0], () => null), 'verticelab-ui');
  assert.equal(ownerName(items[1], () => null), 'sshd');
  assert.equal(ownerName(items[2], () => null), '');
});

test('exposição vira chave de tradução', () => {
  assert.equal(exposureKey(items[0]), 'certs.exposure.all');
  assert.equal(exposureKey(items[3]), 'certs.exposure.local');
  assert.equal(exposureKey({ exposicao: 'endereco' }), 'certs.exposure.address');
});
