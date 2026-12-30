import assert from 'node:assert/strict';
import test from 'node:test';
import { resolveAppsView, withAppsView } from './apps-view.js';

test('sem escolha salva, a tela Apps abre em cards', () => {
  assert.equal(resolveAppsView({}), 'cards');
  assert.equal(resolveAppsView(), 'cards');
  assert.equal(resolveAppsView({ appsView: 'outra' }), 'cards');
});

test('escolha salva é respeitada', () => {
  assert.equal(resolveAppsView({ appsView: 'lista' }), 'lista');
  assert.equal(resolveAppsView({ appsView: 'cards', compactApps: true }), 'cards');
});

test('preferência antiga compacta vira lista', () => {
  assert.equal(resolveAppsView({ compactApps: true }), 'lista');
  assert.equal(resolveAppsView({ compactApps: false }), 'cards');
});

test('trocar a visualização preserva o resto das preferências', () => {
  const prefs = { hidden: ['x'], compactApps: true };
  assert.deepEqual(withAppsView(prefs, 'cards'), { hidden: ['x'], compactApps: true, appsView: 'cards' });
  assert.equal(withAppsView(prefs, 'invalida').appsView, 'cards');
});
