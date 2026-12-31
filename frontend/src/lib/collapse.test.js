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

import { countBadge, searchForcesOpen } from './collapse.js';

test('busca ativa força lista aberta', () => {
  assert.equal(searchForcesOpen('vikunja'), true);
  assert.equal(searchForcesOpen('  '), false);
  assert.equal(searchForcesOpen(''), false);
  assert.equal(searchForcesOpen(undefined), false);
});

test('contador da lista recolhida', () => {
  assert.equal(countBadge(64), '64');
  assert.equal(countBadge(3, 64), '3 de 64');
  assert.equal(countBadge(0, 0), '0');
});
