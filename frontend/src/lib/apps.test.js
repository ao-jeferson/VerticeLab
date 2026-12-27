import test from 'node:test';
import assert from 'node:assert/strict';
import { buildApps, markUpdates, shortImage, filterApps, homeApps, iconSlug, reachableUrl, appOfContainer } from './apps.js';

const c = (name, extra = {}) => ({ name, image: `x/${name}:1`, status: 'running', project: name, url: '', port: null, health: null, ...extra });

test('app com banco vira um item, com o endereço do container principal', () => {
  const [app, ...rest] = buildApps([c('wiki-db', { project: 'wiki' }), c('wiki', { url: 'http://10.0.0.2:3000', port: 3000 })]);
  assert.equal(rest.length, 0);
  assert.equal(app.main.name, 'wiki');
  assert.equal(app.containers.length, 2);
  assert.equal(app.url, 'http://10.0.0.2:3000');
});

test('conjunto com vários endereços não escolhe um sozinho', () => {
  const [app] = buildApps([c('sonarr', { project: 'arr', url: 'http://10.0.0.2:8989' }), c('radarr', { project: 'arr', url: 'http://10.0.0.2:7878' })]);
  assert.equal(app.url, '');
  assert.equal(app.links.length, 2);
  assert.equal(homeApps([app]).length, 1);
});

test('por IP, o link usa o IP em que o painel foi aberto', () => {
  const app = { url: 'http://192.168.0.5:8096', port: 8096 };
  assert.equal(reachableUrl(app, '100.64.0.9'), 'http://100.64.0.9:8096');
  assert.equal(reachableUrl({ url: '', port: 8096 }, '192.168.0.5'), 'http://192.168.0.5:8096');
  assert.equal(reachableUrl(app, 'vertice.casa.com'), 'http://192.168.0.5:8096');
  assert.equal(reachableUrl({ url: 'https://tv.casa.com', port: 8096 }, '192.168.0.5'), 'https://tv.casa.com');
});

test('estado vem do container principal, da saúde e da rota', () => {
  const state = (extra, routes) => buildApps([c('tv', { url: 'https://tv.casa.com', ...extra })], routes)[0].state;
  const route = (ok) => [{ name: 'tv', host: 'tv.casa.com', url: 'https://tv.casa.com', ok }];
  assert.equal(state({}, route(true)), 'running');
  assert.equal(state({}, route(false)), 'unresponsive');
  assert.equal(state({ health: 'unhealthy' }), 'unresponsive');
  assert.equal(state({ status: 'exited' }, route(false)), 'stopped');
});

test('app que por IP só abre em HTTPS mantém o https no IP de quem abriu o painel', () => {
  assert.equal(reachableUrl({ url: 'https://10.0.0.5:8080', port: 8080 }, '100.64.0.2'), 'https://100.64.0.2:8080');
  assert.equal(reachableUrl({ url: 'https://tv.casa.com', port: 8080 }, '100.64.0.2'), 'https://tv.casa.com');
});

test('rota sem container aparece e não duplica a que tem', () => {
  const routes = [{ name: 'tv', host: 'tv.casa.com', url: 'https://tv.casa.com', ok: true }, { name: 'nas', host: 'nas.casa.com', url: 'https://nas.casa.com', ok: true }];
  const apps = buildApps([c('tv', { url: 'https://tv.casa.com' })], routes);
  assert.deepEqual(apps.map((a) => a.name), ['nas', 'tv']);
});

test('Início deixa de fora o próprio painel, os ocultos e o que não abre', () => {
  const p = { project: 'verticelab', url: 'https://k.casa.com' };
  const apps = buildApps([c('verticelab-ui', p), c('verticelab-kopia', p), c('redis'), c('tv', { url: 'https://tv.casa.com' })]);
  assert.deepEqual(homeApps(apps).map((a) => a.name), ['kopia', 'tv']);
  assert.deepEqual(homeApps(apps, ['c:tv', 'p:verticelab']), []);
  assert.equal(appOfContainer(apps, 'redis').id, 'redis');
});

test('ícone vem do catálogo pela API e, sem ela, da imagem ou do nome', () => {
  const [a, b, link] = buildApps([c('adguard', { icon: 'adguard-home' }), c('b', { image: 'x/b-img:1' })], [], '', [{ id: '1', name: 'NAS', url: 'http://10.0.0.9' }]);
  assert.deepEqual([a.icon, b.icon, link.icon], ['adguard-home', 'b-img', 'nas']);
});

test('ícone sai da imagem, com registro, porta, versão ou digest', () => {
  assert.equal(iconSlug('registry.local:5000/jellyfin/jellyfin:10'), 'jellyfin');
  assert.equal(iconSlug('redis@sha256:abc'), 'redis');
  assert.equal(iconSlug(''), 'docker');
});

test('filtro acha pelo container do conjunto e respeita o estado', () => {
  const apps = buildApps([c('sonarr', { project: 'arr' }), c('radarr', { project: 'arr' }), c('tv', { status: 'exited' })]);
  assert.deepEqual(filterApps(apps, ' SONÁRR ').map((a) => a.id), ['arr']);
  assert.deepEqual(filterApps(apps, '', 'stopped').map((a) => a.id), ['tv']);
});

test('atalho externo entra no Início sem estado de container', () => {
  const [app] = homeApps(buildApps([], [], '', [{ id: 'a1', name: 'NAS', url: 'http://192.168.0.20:8080/ui' }]));
  assert.deepEqual([app.key, app.host, app.state], ['x:a1', '192.168.0.20:8080', 'external']);
});

test('versão nova marca o app e tem filtro próprio', () => {
  const apps = markUpdates(buildApps([c('wiki'), c('foto')]), [{ app: 'wiki', available: true }, { app: 'foto', available: false }]);
  assert.deepEqual(filterApps(apps, '', 'update').map((a) => a.name), ['wiki']);
  assert.equal(shortImage('x/wiki:1@sha256:abc'), 'x/wiki:1');
});

test('sortByOrder põe os apps da ordem salva primeiro e mantém o resto na ordem original', async () => {
  const { sortByOrder } = await import('./apps.js');
  const apps = [{ key: 'a' }, { key: 'b' }, { key: 'c' }];
  assert.deepEqual(sortByOrder(apps, ['c', 'a']).map((x) => x.key), ['c', 'a', 'b']);
  assert.deepEqual(sortByOrder(apps, []).map((x) => x.key), ['a', 'b', 'c']);
});

test('moveInOrder troca com o vizinho visível e respeita os apps filtrados', async () => {
  const { moveInOrder } = await import('./apps.js');
  const all = [{ key: 'a' }, { key: 'x' }, { key: 'b' }];
  const shown = [{ key: 'a' }, { key: 'b' }];
  assert.deepEqual(moveInOrder(all, shown, 'a', 1), ['b', 'x', 'a']);
  assert.equal(moveInOrder(all, shown, 'a', -1), null);
  assert.equal(moveInOrder(all, shown, 'z', 1), null);
});

test('moveBefore leva o app arrastado para o lugar do alvo', async () => {
  const { moveBefore } = await import('./apps.js');
  const all = [{ key: 'a' }, { key: 'b' }, { key: 'c' }];
  assert.deepEqual(moveBefore(all, 'c', 'a'), ['c', 'a', 'b']);
  assert.deepEqual(moveBefore(all, 'a', 'c'), ['b', 'a', 'c']);
  assert.equal(moveBefore(all, 'a', 'a'), null);
});
