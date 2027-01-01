import test from 'node:test';
import assert from 'node:assert/strict';
import { buildCanvasItems, moveHomeItem, nudgeHomeItem, removeHomeItem, addHomeItem, toggleHomeItemSpan, normalizeHomeItems, itemId } from './home-canvas.js';

const apps = ['a', 'b', 'c'].map((key) => ({ key, name: key.toUpperCase() }));
const layout = { order: ['b', 'a'], groups: [{ id: 'g1abc', name: 'Casa', keys: ['c'] }], home: { items: [] } };
const widgets = [{ id: 'w1', kind: 'clock' }, { id: 'w2', kind: 'notes', span: 2 }];

test('[C23] sem grade salva: widgets, apps soltos e pasta, sem repetir app de pasta', () => {
  const items = buildCanvasItems({ apps, widgets, layout, saved: [] });
  assert.deepEqual(items.map(itemId), ['widget:w1', 'widget:w2', 'app:b', 'app:a', 'group:g1abc']);
  assert.equal(items[1].span, 2);
});

test('[C23] grade salva manda; item sumido sai e item novo entra no fim', () => {
  const saved = [
    { kind: 'app', key: 'a', span: 2 },
    { kind: 'app', key: 'sumiu', span: 1 },
    { kind: 'app', key: 'c', span: 1 },
  ];
  const items = buildCanvasItems({ apps, widgets, layout, saved });
  assert.deepEqual(items.map(itemId), ['app:a', 'widget:w1', 'widget:w2', 'app:b', 'group:g1abc']);
  assert.equal(items[0].span, 2);
});

test('[C23] mover, empurrar pelo teclado, remover, adicionar e largura', () => {
  let items = buildCanvasItems({ apps, widgets, layout, saved: [] });
  items = moveHomeItem(items, 'group:g1abc', 'widget:w1');
  assert.equal(itemId(items[0]), 'group:g1abc');
  items = nudgeHomeItem(items, 'group:g1abc', 1);
  assert.equal(itemId(items[1]), 'group:g1abc');
  assert.equal(nudgeHomeItem(items, itemId(items[0]), -1), items);
  items = toggleHomeItemSpan(items, 'app:a');
  assert.equal(items.find((i) => i.key === 'a').span, 2);
  items = removeHomeItem(items, 'app:a');
  assert.ok(!items.some((i) => i.key === 'a'));
  items = addHomeItem(items, { kind: 'app', key: 'a', span: 1 });
  assert.equal(itemId(items.at(-1)), 'app:a');
  assert.equal(addHomeItem(items, { kind: 'app', key: 'a' }), items);
});

test('[C23] normalize recusa tipo inválido e repetido', () => {
  assert.deepEqual(normalizeHomeItems([
    { kind: 'outro', key: 'x' }, { kind: 'app', key: 'a', span: 9 },
    { kind: 'app', key: 'a' }, { kind: 'widget', key: '' }, null,
  ]), [{ kind: 'app', key: 'a', span: 1, board: 'casa' }]);
  assert.deepEqual(normalizeHomeItems('nada'), []);
});
