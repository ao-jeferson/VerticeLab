import test from 'node:test';
import assert from 'node:assert/strict';
import {
  PLACE_IDS, PLACES, SYSTEM_TABS, placesFor, systemTabsFor,
  placeForRoute, systemTabFor, hashForRoute, routeForHash,
  DEAD_DESTINATIONS, appCount, isRawNotFound,
} from './redesenho-nav.js';

test('redesenho: exatamente 5 lugares, na ordem aprovada', () => {
  assert.deepEqual(PLACE_IDS, ['inicio', 'apps', 'loja', 'arquivos', 'sistema']);
  assert.deepEqual(PLACES.map((p) => p.id), PLACE_IDS);
  assert.deepEqual(placesFor('admin').map((p) => p.id), PLACE_IDS);
  // Loja/Arquivos seguem só de admin, como hoje; o resto não some.
  assert.deepEqual(placesFor('user').map((p) => p.id), ['inicio', 'apps', 'sistema']);
});

test('redesenho: IA, Backups e Rede só como aba do Sistema', () => {
  const tabs = SYSTEM_TABS.map((t) => t.id);
  for (const id of ['resumo', 'hosts', 'backups', 'rede', 'ia', 'configuracoes']) {
    assert.ok(tabs.includes(id), `aba ${id} falta no Sistema`);
  }
  assert.ok(!PLACE_IDS.includes('ia') && !PLACE_IDS.includes('backups') && !PLACE_IDS.includes('rede'));
  assert.deepEqual(systemTabsFor('user').map((t) => t.id), ['resumo', 'operacao', 'configuracoes']);
});

test('redesenho: hash real de cada lugar, vista e aba', () => {
  assert.equal(hashForRoute('inicio-apps'), '#/inicio');
  assert.equal(hashForRoute('apps'), '#/apps');
  assert.equal(hashForRoute('gitops'), '#/apps/conteineres');
  assert.equal(hashForRoute('loja'), '#/loja');
  assert.equal(hashForRoute('arquivos'), '#/arquivos');
  assert.equal(hashForRoute('alertas'), '#/alertas');
  assert.equal(hashForRoute('inicio'), '#/sistema/resumo');
  assert.equal(hashForRoute('operacao'), '#/sistema/operacao');
  assert.equal(hashForRoute('sistema-hosts'), '#/sistema/hosts');
  assert.equal(hashForRoute('configuracoes', 'backup'), '#/sistema/backups');
  assert.equal(hashForRoute('configuracoes', 'rede'), '#/sistema/rede');
  assert.equal(hashForRoute('configuracoes', 'ia'), '#/sistema/ia');
  assert.equal(hashForRoute('configuracoes', 'hosts'), '#/sistema/hosts');
  assert.equal(hashForRoute('configuracoes', 'geral'), '#/sistema/configuracoes');
  assert.equal(hashForRoute('configuracoes', 'usuarios'), '#/sistema/configuracoes/usuarios');
});

test('redesenho: hash volta para a rota certa (ida e volta)', () => {
  for (const [route, section] of [
    ['inicio-apps', ''], ['apps', ''], ['gitops', ''], ['loja', ''], ['arquivos', ''],
    ['alertas', ''], ['inicio', ''], ['operacao', ''], ['sistema-hosts', ''],
    ['configuracoes', 'backup'], ['configuracoes', 'ia'], ['configuracoes', 'geral'],
    ['configuracoes', 'usuarios'], ['historico', ''],
  ]) {
    const back = routeForHash(hashForRoute(route, section));
    assert.equal(back.route, route, `${route} não voltou do hash`);
    if (section) assert.equal(back.section, section);
  }
  assert.deepEqual(routeForHash('#/sistema'), { route: 'inicio' });
  assert.deepEqual(routeForHash(''), { route: 'inicio-apps' });
});

test('redesenho: destino morto não tem hash nem rota', () => {
  for (const dead of DEAD_DESTINATIONS) {
    assert.equal(routeForHash(`#/${dead}`), null, `${dead} ainda abre alguma tela`);
    assert.ok(!PLACES.some((p) => p.id === dead));
    assert.ok(!SYSTEM_TABS.some((t) => t.id === dead));
  }
  assert.equal(routeForHash('#/qualquer-coisa'), null);
});

test('redesenho: lugar e aba acendem pela rota atual', () => {
  assert.equal(placeForRoute('inicio-apps'), 'inicio');
  assert.equal(placeForRoute('gitops'), 'apps');
  assert.equal(placeForRoute('configuracoes', 'ia'), 'sistema');
  assert.equal(placeForRoute('sistema-hosts'), 'sistema');
  assert.equal(placeForRoute('alertas'), '');
  assert.equal(systemTabFor('inicio'), 'resumo');
  assert.equal(systemTabFor('sistema-hosts'), 'hosts');
  assert.equal(systemTabFor('configuracoes', 'backup'), 'backups');
  assert.equal(systemTabFor('configuracoes', 'aparencia'), 'configuracoes');
  assert.equal(systemTabFor('apps'), '');
});

test('redesenho: contagem de apps sai de uma lista só, sem acessório', () => {
  const apps = [
    { id: 'jellyfin' }, { id: 'immich' },
    { id: 'postgres', accessory: { kind: 'banco' } },
    { id: 'redis', accessory: { kind: 'cache' } },
  ];
  assert.equal(appCount(apps), 2);
  assert.equal(appCount([]), 0);
  assert.equal(appCount(null), 0);
});

test('redesenho: erro cru de host é reconhecido para virar mensagem de gente', () => {
  assert.equal(isRawNotFound('Não encontrado.'), true);
  assert.equal(isRawNotFound('/api/hosts: HTTP 404'), true);
  assert.equal(isRawNotFound('Not Found'), true);
  assert.equal(isRawNotFound('Host sem resposta há 3 min'), false);
  assert.equal(isRawNotFound(''), false);
});

test('redesenho: Ctrl+K e lateral sem destino morto (fonte)', async () => {
  const { readFileSync } = await import('node:fs');
  const { join } = await import('node:path');
  const { fileURLToPath } = await import('node:url');
  const src = fileURLToPath(new URL('..', import.meta.url));
  const read = (f) => readFileSync(join(src, f), 'utf8');
  const nav = read('template/nav.js');
  const rd = nav.slice(nav.indexOf('SEARCH_SCREENS_RD'));
  for (const dead of ['nav.versionsGit', 'nav.deploys', 'nav.help']) {
    assert.ok(!rd.includes(dead), `${dead} voltou ao Ctrl+K do redesenho`);
  }
  // Sair visivel no menu da conta e no Ctrl+K; contador de alerta so no sino:
  // a lateral do redesenho nao mostra badge de alerta nem contagem divergente.
  assert.match(read('template/components/AccountMenu.svelte'), /rd\.account\.signOut/);
  assert.match(read('components/SearchDialog.svelte'), /act:sign-out/);
  const sidebar = read('template/components/Sidebar.svelte');
  assert.match(sidebar, /appCount\(\$installedApps\.data\)/);
});
