import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isPinned, togglePinned, withPinnedSection } from './pinned.js';

test('pin alterna sem duplicar', () => {
  assert.deepEqual(togglePinned([], 'a'), ['a']);
  assert.deepEqual(togglePinned(['a', 'b'], 'a'), ['b']);
  assert.equal(isPinned(['a'], 'a'), true);
});

test('Fixados vem primeiro e o app não duplica na seção de origem', () => {
  const sections = [
    { id: null, name: null, apps: [{ key: 'a' }, { key: 'b' }], shown: [{ key: 'a' }, { key: 'b' }] },
    { id: 'g1', name: 'Casa', apps: [{ key: 'c' }], shown: [{ key: 'c' }] },
  ];
  const out = withPinnedSection(sections, ['c', 'a'], 'Fixados');
  assert.equal(out[0].name, 'Fixados');
  assert.deepEqual(out[0].shown.map((a) => a.key), ['a', 'c']);
  assert.deepEqual(out[1].shown.map((a) => a.key), ['b']);
  assert.deepEqual(out[2].shown, []);
  assert.equal(withPinnedSection(sections, []), sections);
});
