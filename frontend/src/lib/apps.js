// Apps do painel: junta os containers do Docker e as rotas do Traefik. Um app com vários containers é um item só.
import { PLATFORM_PROJECT } from './stacks.js';

const IP = /^(\d{1,3}\.){3}\d{1,3}$/;

// Endereço que funciona de onde o painel foi aberto. Por IP (rede local, VPN ou público), a porta do app
// é a mesma em todos eles: usa o IP que a pessoa já está usando.
export function reachableUrl(container, pageHost = '') {
  const { url = '', port } = container;
  // Com domínio o endereço não tem porta. Há app que por IP abre em HTTPS, na porta dele.
  const byIp = /^https?:\/\/(\d{1,3}\.){3}\d{1,3}:/.test(url);
  if (url.startsWith('https://') && !byIp) return url;
  if (port && IP.test(pageHost)) return `${url.startsWith('https://') ? 'https' : 'http'}://${pageHost}:${port}`;
  return url;
}

// Nome do ícone. A API manda o id do app no catálogo (app/app_icons.py) em icon; sem ele, vale o nome da imagem.
export function iconSlug(image = '') {
  return image.split('@')[0].split('/').pop().split(':')[0].toLowerCase() || 'docker';
}

// Estado do Docker em português, para textos e etiquetas.
const STATUS = {
  running: 'Rodando', exited: 'Parado', created: 'Criado, não iniciado', paused: 'Pausado',
  restarting: 'Reiniciando', removing: 'Sendo removido', dead: 'Com falha',
};
export const statusLabel = (status) => STATUS[status] ?? status;

// A imagem publicada pelo painel leva o digest, que não ajuda quem lê.
export const shortImage = (image = '') => image.split('@')[0];

export function containerState(c) {
  if (c.status === 'restarting' || c.health === 'unhealthy') return 'unresponsive';
  return c.status === 'running' ? 'running' : 'stopped';
}

function stateOf(main, route) {
  if (!main) return route?.ok ? 'running' : 'unresponsive';
  const state = containerState(main);
  return state === 'running' && route && !route.ok ? 'unresponsive' : state;
}

export const STATES = {
  running: { label: 'Rodando', tone: 'green' },
  stopped: { label: 'Parado', tone: 'red' },
  unresponsive: { label: 'Não responde', tone: 'amber' },
  external: { label: 'Atalho', tone: 'blue' },
};

const hostOf = (url) => url.replace(/^https?:\/\//, '').replace(/\/.*$/, '');

// Cada app: { key, id, name, url, host, image, state, main, containers, links, platform, route, routes }.
// Atalho externo tem shortcut: true e nenhum container.
// id é o projeto do Compose ou, sem projeto, o nome do container.
export function buildApps(containers = [], routes = [], pageHost = '', shortcuts = []) {
  const groups = new Map();
  for (const c of containers) {
    const platform = c.project === PLATFORM_PROJECT;
    const alone = platform || !c.project || c.project === 'avulso';
    const id = alone ? c.name : c.project;
    // Chave própria: um container avulso pode ter o mesmo nome de um projeto.
    const key = `${alone ? 'c' : 'p'}:${id}`;
    if (!groups.has(key)) groups.set(key, { key, id, platform, containers: [] });
    groups.get(key).containers.push({ ...c, url: reachableUrl(c, pageHost) });
  }

  const used = new Set();
  const apps = [...groups.values()].map((g) => {
    const links = g.containers.filter((c) => c.url);
    const named = g.containers.find((c) => c.name === g.id);
    const main = named ?? links[0] ?? g.containers[0];
    // Vários endereços e nenhum principal: quem escolhe o que abrir é a pessoa, no painel do app.
    const url = named?.url || (links.length === 1 ? links[0].url : '');
    const mine = routes.filter((r) => g.containers.some((c) => hostOf(c.url) === r.host));
    mine.forEach((r) => used.add(r.name));
    const route = mine.find((r) => r.host === hostOf(url || main.url));
    return {
      ...g,
      name: g.platform ? g.id.replace(`${PLATFORM_PROJECT}-`, '') : g.id,
      main, links, url, route, routes: mine,
      host: url ? hostOf(url) : links.length ? `${links.length} endereços` : '',
      image: main.image,
      icon: main.icon || iconSlug(main.image),
      state: stateOf(main, route),
    };
  });

  // Rotas sem container conhecido ainda abrem, mas não têm o que controlar.
  for (const r of routes) {
    if (used.has(r.name)) continue;
    apps.push({
      key: `r:${r.name}`, id: r.name, name: r.name, platform: false, containers: [], links: [], main: null,
      url: r.url, host: r.host, image: '', icon: iconSlug(r.name), route: r, routes: [r], state: stateOf(null, r),
    });
  }
  for (const x of shortcuts) {
    apps.push({
      key: `x:${x.id}`, id: x.id, name: x.name, platform: false, containers: [], links: [], main: null,
      url: x.url, host: hostOf(x.url), image: '', icon: iconSlug(x.name), routes: [], state: 'external', shortcut: true,
    });
  }
  return apps.sort((a, b) => a.name.localeCompare(b.name));
}

// Ocultos em Configurações → Serviços: por container (c:) ou por rota (s:).
export function isHidden(app, hidden) {
  if (app.platform && hidden.includes(`p:${PLATFORM_PROJECT}`)) return true;
  if (app.main && hidden.includes(`c:${app.main.name}`)) return true;
  return app.routes.some((r) => hidden.includes(`s:${r.name}`));
}

// O Início mostra o que dá para abrir. O próprio painel fica de fora.
export function homeApps(apps, hidden = []) {
  return apps.filter((a) => (a.url || a.links.length) && a.id !== `${PLATFORM_PROJECT}-ui` && !isHidden(a, hidden));
}

// App dono de um container, para abrir o painel a partir de uma lista de containers.
export const appOfContainer = (apps, name) => apps.find((a) => a.containers.some((c) => c.name === name));

const plain = (text) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

// Marca os apps com versão nova, lida de /api/app-updates.
export function markUpdates(apps, updates = []) {
  const names = new Set(updates.filter((u) => u.available).map((u) => u.app));
  return apps.map((a) => (names.has(a.id) && a.containers.length && !a.platform ? { ...a, update: true } : a));
}

// Busca por nome, endereço ou container, sem diferenciar acento nem maiúscula.
export function filterApps(apps, query, state = 'todos') {
  const q = plain(query.trim());
  return apps.filter((a) => (state === 'todos' || (state === 'update' ? a.update : a.state === state))
    && (!q || plain([a.name, a.host, ...a.containers.map((c) => c.name)].join(' ')).includes(q)));
}

// Ordem escolhida pela pessoa: `order` é a lista de keys. Apps fora dela seguem a ordem original, no fim.
export function sortByOrder(apps, order = []) {
  const rank = (a) => (order.includes(a.key) ? order.indexOf(a.key) : order.length);
  return apps
    .map((a, i) => ({ a, i }))
    .sort((x, y) => rank(x.a) - rank(y.a) || x.i - y.i)
    .map(({ a }) => a);
}

// Nova ordem de `all` com o app `key` trocado pelo vizinho `step` dentro de `shown` (a lista filtrada).
// Devolve null quando não há vizinho. Assim o filtro não muda o que a pessoa escolheu para os apps escondidos.
export function moveInOrder(all, shown, key, step) {
  const i = shown.findIndex((a) => a.key === key);
  const j = i + step;
  if (i < 0 || j < 0 || j >= shown.length) return null;
  const keys = all.map((a) => a.key);
  const ia = keys.indexOf(shown[i].key);
  const ib = keys.indexOf(shown[j].key);
  [keys[ia], keys[ib]] = [keys[ib], keys[ia]];
  return keys;
}

// Nova ordem de `all` com `dragKey` posto no lugar de `targetKey` (arrastar e soltar).
export function moveBefore(all, dragKey, targetKey) {
  if (dragKey === targetKey) return null;
  const keys = all.map((a) => a.key).filter((k) => k !== dragKey);
  const at = keys.indexOf(targetKey);
  if (at < 0) return null;
  keys.splice(at, 0, dragKey);
  return keys;
}
