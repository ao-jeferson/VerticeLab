import { test } from 'node:test';
import assert from 'node:assert/strict';
import { layoutDiagram, groupColors, NODE_H } from './network-diagram.js';

const dev = (id, parent = '', kind = 'computer', extra = {}) => ({ id, name: id, kind, ip: '', parent, note: '', group: '', speed: '', ...extra });

test('pai fica centrado sobre os filhos e os níveis seguem a dependência', () => {
  const { nodes, levels } = layoutDiagram([
    dev('modem', '', 'modem'),
    dev('router', 'modem', 'router'),
    dev('pca', 'router'),
    dev('pcb', 'router'),
  ]);
  const pos = Object.fromEntries(nodes.map((n) => [n.id, n]));
  assert.equal(pos.pca.y, 2);
  assert.equal(pos.router.x, (pos.pca.x + pos.pcb.x) / 2);
  assert.equal(levels, 3);
});

test('VMs e containers dentro de um servidor ficam na caixa dele', () => {
  const { nodes, edges, levelHeights } = layoutDiagram([
    dev('router', '', 'router'),
    dev('srvaaa', 'router', 'server'),
    dev('vmaaaa', 'srvaaa', 'vm'),
    dev('ctaaaa', 'srvaaa', 'container'),
    dev('ctbbbb', 'srvaaa', 'container'),
  ]);
  assert.deepEqual(nodes.map((n) => n.id).sort(), ['router', 'srvaaa']);
  const server = nodes.find((n) => n.id === 'srvaaa');
  assert.equal(server.inside.length, 3);
  assert.ok(server.height > NODE_H);
  assert.equal(levelHeights[1], server.height);
  assert.deepEqual(edges.map((e) => e.to), ['srvaaa']);
});

test('cores de grupo seguem a ordem dos nomes e grupo vazio não ganha cor', () => {
  const colors = groupColors([dev('aaaaaa', '', 'other', { group: 'LAN' }), dev('bbbbbb', '', 'other', { group: 'DMZ' }), dev('cccccc')]);
  assert.equal([...colors.keys()].join(','), 'DMZ,LAN');
  assert.equal(colors.has(''), false);
});

test('pai inexistente ou ciclo não somem da tela', () => {
  const { nodes } = layoutDiagram([dev('solto', 'nada'), dev('a', 'b'), dev('b', 'a')]);
  assert.equal(nodes.find((n) => n.id === 'solto').y, 0);
  assert.equal(nodes.length, 1);
});

test('lista vazia tem uma coluna e um nível', () => {
  const r = layoutDiagram([]);
  assert.deepEqual([r.nodes, r.edges, r.columns, r.levels], [[], [], 1, 1]);
});

import { duplicateIps } from './network-diagram.js';

test('IP repetido aparece como duplicado; IP vazio não conta', () => {
  const dups = duplicateIps([
    { ...dev('aaaaaa'), ip: '192.168.0.10' },
    { ...dev('bbbbbb'), ip: '192.168.0.10' },
    { ...dev('cccccc'), ip: '192.168.0.11' },
    { ...dev('dddddd'), ip: '' },
    { ...dev('eeeeee'), ip: '' },
  ]);
  assert.deepEqual([...dups], ['192.168.0.10']);
});

import { portCount } from './network-diagram.js';

test('fileira de portas tem 8, 16 ou 24 conforme a maior porta usada', () => {
  const sw = dev('switch', '', 'switch');
  assert.equal(portCount([sw], sw), 8);
  assert.equal(portCount([sw, { ...dev('aaaaaa', 'switch'), port: 9 }], sw), 16);
  assert.equal(portCount([sw, { ...dev('aaaaaa', 'switch'), port: 40 }], sw), 24);
});
