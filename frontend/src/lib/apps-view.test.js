import assert from 'node:assert/strict';
import test from 'node:test';
import { resolveAppsView, withAppsView, resolveAppsLayout, withAppsLayout, variantForMode, flattenSections, DEFAULT_APPS_LAYOUT } from './apps-view.js';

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

test('[C22] sem escolha salva, o padrão atual é preservado', () => {
  assert.deepEqual(resolveAppsLayout({}), DEFAULT_APPS_LAYOUT);
  assert.deepEqual(resolveAppsLayout(), DEFAULT_APPS_LAYOUT);
});

test('[C22] preferência antiga vira o modo equivalente', () => {
  assert.equal(resolveAppsLayout({ appsView: 'lista' }).mode, 'lista');
  assert.equal(resolveAppsLayout({ appsView: 'cards' }).mode, 'cards');
  assert.equal(resolveAppsLayout({ compactApps: true }).mode, 'lista');
});

test('[C22] layout salvo é validado campo a campo', () => {
  const layout = resolveAppsLayout({ appsLayout: { mode: 'atrio', size: 'grande', showDomain: false, showState: 'sim', grouped: false } });
  assert.equal(layout.mode, 'atrio');
  assert.equal(layout.size, 'grande');
  assert.equal(layout.showDomain, false);
  assert.equal(layout.showState, true); // valor inválido volta ao padrão
  assert.equal(layout.grouped, false);
  assert.equal(resolveAppsLayout({ appsLayout: { mode: 'outro', size: 'enorme' } }).mode, 'cards');
});

test('[C22] trocar um campo preserva os outros e sincroniza o antigo', () => {
  const prefs = withAppsLayout({}, { mode: 'compacto', size: 'pequeno' });
  assert.equal(prefs.appsLayout.mode, 'compacto');
  assert.equal(prefs.appsLayout.size, 'pequeno');
  assert.equal(prefs.appsLayout.showDomain, true);
  const lista = withAppsLayout(prefs, { mode: 'lista', showDescription: true });
  assert.equal(lista.appsView, 'lista');
  assert.equal(lista.appsLayout.size, 'pequeno');
  assert.equal(lista.appsLayout.showDescription, true);
});

test('[C22] variante do card e tudo junto sem perder ordem', () => {
  assert.equal(variantForMode('atrio'), 'atrio');
  assert.equal(variantForMode('cards'), 'tile');
  assert.equal(variantForMode('lista'), 'list');
  assert.equal(variantForMode('compacto'), 'compact');
  const sections = [
    { id: null, name: null, apps: [{ key: 'a' }], shown: [{ key: 'a' }] },
    { id: 'g1', name: 'Casa', apps: [{ key: 'b' }, { key: 'c' }], shown: [{ key: 'c' }] },
  ];
  const [all] = flattenSections(sections);
  assert.deepEqual(all.apps.map((a) => a.key), ['a', 'b', 'c']);
  assert.deepEqual(all.shown.map((a) => a.key), ['a', 'c']);
});
