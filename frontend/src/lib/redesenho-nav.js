// Redesenho aprovado em 02/01/2027 (fatia 1): navegação única com 5 lugares.
// Regra pura, sem ícones, para testar no Node; os itens com ícone moram em
// template/nav.js. As telas atuais continuam sendo o conteúdo de cada lugar:
// aqui só mora o mapa lugar/aba -> rota interna + hash real da URL.
//
// Início = HomeView (inicio-apps) · Apps = grade · Contêineres = vista da
// mesma lista (gitops) · Loja · Arquivos · Sistema = abas sobre
// Overview/Operation/Settings. Deploys, Ajuda e Versões/Git não são destino:
// log é do app, ajuda morta sai e o Ctrl+K só lista destino que existe.

export const PLACE_IDS = ['inicio', 'apps', 'loja', 'arquivos', 'sistema'];

export const PLACES = [
  { id: 'inicio', labelKey: 'nav.home', route: 'inicio-apps', hash: '#/inicio' },
  { id: 'apps', labelKey: 'nav.gitops', route: 'apps', hash: '#/apps' },
  { id: 'loja', labelKey: 'nav.store', route: 'loja', hash: '#/loja', admin: true },
  { id: 'arquivos', labelKey: 'nav.files', route: 'arquivos', hash: '#/arquivos', admin: true },
  { id: 'sistema', labelKey: 'nav.group.system', route: 'inicio', hash: '#/sistema/resumo' },
];

// Abas do Sistema: tarefa mora em aba com URL própria, não em item de menu.
// IA, Backups e Rede só existem aqui (e no Ctrl+K apontando para cá).
export const SYSTEM_TABS = [
  { id: 'resumo', labelKey: 'rd.tab.resumo', route: 'inicio', hash: '#/sistema/resumo' },
  { id: 'operacao', labelKey: 'nav.ops', route: 'operacao', hash: '#/sistema/operacao' },
  { id: 'hosts', labelKey: 'nav.hosts', route: 'sistema-hosts', hash: '#/sistema/hosts', admin: true },
  { id: 'backups', labelKey: 'nav.backups', route: 'configuracoes', section: 'backup', hash: '#/sistema/backups', admin: true },
  { id: 'rede', labelKey: 'nav.networkDomain', route: 'configuracoes', section: 'rede', hash: '#/sistema/rede', admin: true },
  { id: 'ia', labelKey: 'nav.aiHades', route: 'configuracoes', section: 'ia', hash: '#/sistema/ia', admin: true },
  { id: 'configuracoes', labelKey: 'nav.settings', route: 'configuracoes', section: 'geral', hash: '#/sistema/configuracoes' },
];

export const placesFor = (role) => PLACES.filter((p) => !p.admin || role === 'admin');
export const systemTabsFor = (role) => SYSTEM_TABS.filter((t) => !t.admin || role === 'admin');

// Seções de Configurações que viraram aba do Sistema com hash curto.
const SECTION_HASH = {
  backup: '#/sistema/backups',
  rede: '#/sistema/rede',
  ia: '#/sistema/ia',
  hosts: '#/sistema/hosts',
  geral: '#/sistema/configuracoes',
};

export function placeForRoute(route, section = '') {
  if (route === 'inicio-apps' || route === 'mais') return 'inicio';
  if (route === 'apps' || route === 'gitops') return 'apps';
  if (route === 'loja') return 'loja';
  if (route === 'arquivos') return 'arquivos';
  if (route === 'alertas') return '';
  return 'sistema';
}

export function systemTabFor(route, section = '') {
  if (route === 'inicio') return 'resumo';
  if (route === 'operacao') return 'operacao';
  if (route === 'sistema-hosts') return 'hosts';
  if (route === 'configuracoes') {
    if (section === 'backup') return 'backups';
    if (section === 'rede') return 'rede';
    if (section === 'ia') return 'ia';
    if (section === 'hosts') return 'hosts';
    return 'configuracoes';
  }
  return '';
}

// Rota interna (+ seção) -> hash real, visível e favoritado.
export function hashForRoute(route, section = '') {
  switch (route) {
    case 'inicio-apps':
    case 'mais':
      return '#/inicio';
    case 'apps':
      return '#/apps';
    case 'gitops':
      return '#/apps/conteineres';
    case 'loja':
      return '#/loja';
    case 'arquivos':
      return '#/arquivos';
    case 'alertas':
      return '#/alertas';
    case 'inicio':
      return '#/sistema/resumo';
    case 'operacao':
      return '#/sistema/operacao';
    case 'sistema-hosts':
      return '#/sistema/hosts';
    case 'historico':
      return '#/sistema/historico';
    case 'aparencia':
      return '#/sistema/configuracoes/aparencia';
    case 'configuracoes':
      return SECTION_HASH[section] ?? `#/sistema/configuracoes/${section || 'geral'}`;
    default:
      return '#/inicio';
  }
}

const HASH_ROUTES = {
  '/inicio': { route: 'inicio-apps' },
  '/apps': { route: 'apps' },
  '/apps/conteineres': { route: 'gitops' },
  '/loja': { route: 'loja' },
  '/arquivos': { route: 'arquivos' },
  '/alertas': { route: 'alertas' },
  '/sistema': { route: 'inicio' },
  '/sistema/resumo': { route: 'inicio' },
  '/sistema/operacao': { route: 'operacao' },
  '/sistema/hosts': { route: 'sistema-hosts' },
  '/sistema/backups': { route: 'configuracoes', section: 'backup' },
  '/sistema/rede': { route: 'configuracoes', section: 'rede' },
  '/sistema/ia': { route: 'configuracoes', section: 'ia' },
  '/sistema/configuracoes': { route: 'configuracoes', section: 'geral' },
  '/sistema/historico': { route: 'historico' },
};

// Hash -> rota interna. Hash desconhecido ou morto (deploys/ajuda/versoes)
// devolve null: quem chama cai no Início, nunca numa tela que não promete.
export function routeForHash(hash = '') {
  const path = String(hash).replace(/^#/, '').replace(/\/+$/, '') || '/inicio';
  if (HASH_ROUTES[path]) return { ...HASH_ROUTES[path] };
  const cfg = path.match(/^\/sistema\/configuracoes\/([a-z0-9-]+)$/);
  if (cfg) return { route: 'configuracoes', section: cfg[1] };
  return null;
}

// Destinos mortos do redesenho: não entram em menu nem no Ctrl+K.
export const DEAD_DESTINATIONS = ['deploys', 'ajuda', 'versoes', 'versoes-git', 'git'];

// Contagem de apps derivada de uma lista só (installedApps): app principal,
// sem acessório (Postgres/Redis moram no app dono). Sidebar, topo da tela
// Apps e qualquer número que a shell mostrar leem daqui — nada de 64/66/73/80.
export function appCount(apps = []) {
  return (apps ?? []).filter((a) => a && !a.accessory).length;
}

// Erro cru de host ("Não encontrado.", HTTP 404) não é mensagem para gente:
// a tela mostra o motivo honesto + próximo passo (chave rd.hosts.unavailable).
export function isRawNotFound(message = '') {
  return /não encontrado|nao encontrado|not found|http 404/i.test(String(message));
}
