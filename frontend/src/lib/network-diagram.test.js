import { test } from 'node:test';
import assert from 'node:assert/strict';
import { layoutDiagram } from './network-diagram.js';

const dev = (id, parent = '', kind = 'computer') => ({ id, name: id, kind, ip: '', parent, note: '' });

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

test('pai inexistente ou ciclo não somem da tela', () => {
  const { nodes } = layoutDiagram([dev('solto', 'nada'), dev('a', 'b'), dev('b', 'a')]);
  assert.equal(nodes.find((n) => n.id === 'solto').y, 0);
  assert.equal(nodes.length, 1);
});

test('lista vazia tem uma coluna e um nível', () => {
  assert.deepEqual(layoutDiagram([]), { nodes: [], edges: [], columns: 1, levels: 1 });
});
