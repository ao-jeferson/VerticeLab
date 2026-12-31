import assert from 'node:assert/strict';
import test from 'node:test';
import { sectionOpen, toggleSectionMap } from './collapse.js';

test('sem registro vale o padrão da tela', () => {
  assert.equal(sectionOpen({}, 'a', true), true);
  assert.equal(sectionOpen({}, 'a', false), false);
  assert.equal(sectionOpen(undefined, 'a'), true);
});

test('registro lembrado vence o padrão', () => {
  assert.equal(sectionOpen({ a: false }, 'a', true), false);
  assert.equal(sectionOpen({ a: true }, 'a', false), true);
});

test('alternar guarda só o desvio do padrão', () => {
  assert.deepEqual(toggleSectionMap({}, 'a', true), { a: false });
  assert.deepEqual(toggleSectionMap({ a: false }, 'a', true), {});
  assert.deepEqual(toggleSectionMap({}, 'a', false), { a: true });
  assert.deepEqual(toggleSectionMap({ a: true, b: false }, 'a', false), { b: false });
});
