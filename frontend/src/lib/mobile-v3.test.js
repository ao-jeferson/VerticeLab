import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  favoriteApps, groupMobileApps, resolveMobileView, toggleFavoriteKey,
  topConsumers, usageByApp, withMobileView,
} from './mobile-v3.js';

const app = (key, state, extra = {}) => ({
  key, id: key.split(':')[1], name: key, state, containers: [{}], links: [], routes: [], ...extra,
});

test('mobile v3: lista densa é o padrão e grade é preferência salva', () => {
  assert.equal(resolveMobileView({}), 'lista');
  assert.equal(resolveMobileView({ mobileAppsView: 'grade' }), 'grade');
  assert.equal(resolveMobileView({ mobileAppsView: 'cards' }), 'lista');
  assert.equal(withMobileView({}, 'mobileAppsView', 'grade').mobileAppsView, 'grade');
  assert.equal(withMobileView({}, 'mobileStoreView', 'x').mobileStoreView, 'lista');
});

test('mobile v3: Apps agrupa rodando, paradas, acessórios e escondidos', () => {
  const apps = [
    app('p:jellyfin', 'running'),
    app('p:booklore', 'stopped'),
    app('p:postgres', 'running', { accessory: { kind: 'db', parent: 'jellyfin' } }),
    app('p:oculto', 'running'),
    app('p:alerta', 'unresponsive'),
  ];
  const groups = groupMobileApps(apps, ['p:oculto']);
  assert.deepEqual(groups.running.map((a) => a.id), ['jellyfin', 'alerta']);
  assert.deepEqual(groups.stopped.map((a) => a.id), ['booklore']);
  assert.deepEqual(groups.accessories.map((a) => a.id), ['postgres']);
  assert.deepEqual(groups.hidden.map((a) => a.id), ['oculto']);
});

test('mobile v3: maior consumo ordena por CPU e casa com o app instalado', () => {
  const installed = [app('p:a', 'running'), app('p:b', 'running')];
  const rows = [
    { app: 'a', cpu: { avg: 2 }, memory: { avg: 100 } },
    { app: 'b', cpu: { avg: 9 }, memory: { avg: 50 } },
    { app: 'sem-leitura', cpu: {}, memory: {} },
  ];
  const top = topConsumers(rows, installed);
  assert.deepEqual(top.map((x) => x.row.app), ['b', 'a']);
  assert.equal(top[0].app.id, 'b');
  assert.equal(usageByApp(rows).get('a').memory, 100);
  assert.equal(usageByApp(rows).get('sem-leitura').cpu, null);
});

test('mobile v3: favoritos salvos mandam; sem escolha, rodando com endereço', () => {
  const apps = [
    app('p:a', 'running', { url: 'https://a.local' }),
    app('p:b', 'stopped', { url: 'https://b.local' }),
    app('p:c', 'running', { url: 'https://c.local' }),
  ];
  assert.deepEqual(favoriteApps(apps, ['p:c']).map((a) => a.id), ['c']);
  assert.deepEqual(favoriteApps(apps, []).map((a) => a.id), ['a', 'c']);
  assert.deepEqual(toggleFavoriteKey(['p:a'], 'p:a'), []);
  assert.deepEqual(toggleFavoriteKey([], 'p:a'), ['p:a']);
});
