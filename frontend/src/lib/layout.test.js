import test from 'node:test';
import assert from 'node:assert/strict';
import { EMPTY_LAYOUT, sectionsFor, placeApp, nudgeInSection, addGroup, removeGroup, moveGroup, nudgeGroup, groupOf } from './layout.js';

const apps = ['a', 'b', 'c', 'd'].map((key) => ({ key, name: key.toUpperCase() }));
const keys = (list) => list.map((a) => a.key);

test('sectionsFor põe os apps soltos primeiro e cada grupo depois, na ordem salva', () => {
  const layout = { order: ['c', 'a'], groups: [{ id: 'g1', name: 'Casa', keys: ['d', 'b'] }] };
  const [loose, group] = sectionsFor(apps, layout);
  assert.equal(loose.name, null);
  assert.deepEqual(keys(loose.apps), ['c', 'a']);
  assert.equal(group.name, 'Casa');
  assert.deepEqual(keys(group.apps), ['d', 'b']);
});

test('placeApp tira o app de onde estava e o põe no grupo, antes do alvo', () => {
  const layout = { order: ['a', 'b'], groups: [{ id: 'g1', name: 'Casa', keys: ['c'] }] };
  const next = placeApp(layout, 'a', 'g1', 'c');
  assert.deepEqual(next.order, ['b']);
  assert.deepEqual(next.groups[0].keys, ['a', 'c']);
  assert.equal(groupOf(next, 'a'), 'g1');
  const back = placeApp(next, 'a', null, 'b');
  assert.deepEqual(back.order, ['a', 'b']);
  assert.equal(groupOf(back, 'a'), null);
});

test('nudgeInSection sobe e desce dentro da seção', () => {
  const layout = { order: ['a', 'b', 'c'], groups: [] };
  assert.deepEqual(nudgeInSection(layout, 'b', -1, ['a', 'b', 'c']).order, ['b', 'a', 'c']);
  assert.deepEqual(nudgeInSection(layout, 'b', 1, ['a', 'b', 'c']).order, ['a', 'c', 'b']);
  assert.equal(nudgeInSection(layout, 'a', -1, ['a', 'b', 'c']), layout);
});

test('removeGroup devolve os apps para a seção solta', () => {
  const layout = { order: ['a'], groups: [{ id: 'g1', name: 'Casa', keys: ['b', 'c'] }] };
  const next = removeGroup(layout, 'g1');
  assert.deepEqual(next.order, ['a', 'b', 'c']);
  assert.deepEqual(next.groups, []);
});

test('grupos podem ser criados e reordenados', () => {
  let layout = addGroup(EMPTY_LAYOUT, 'Um', 'g1');
  layout = addGroup(layout, 'Dois', 'g2');
  layout = addGroup(layout, 'Três', 'g3');
  assert.deepEqual(layout.groups.map((g) => g.id), ['g1', 'g2', 'g3']);
  assert.deepEqual(moveGroup(layout, 'g3', 'g1').groups.map((g) => g.id), ['g3', 'g1', 'g2']);
  assert.deepEqual(nudgeGroup(layout, 'g1', 1).groups.map((g) => g.id), ['g2', 'g1', 'g3']);
  assert.equal(nudgeGroup(layout, 'g1', -1), layout);
});
