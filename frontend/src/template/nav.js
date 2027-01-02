// Navegação do layout operacional padrão (pedido do dono em 2026-12-30).
// As abas do topo e a barra lateral leem esta lista. Cada item aponta para uma
// tela real já existente. Apps, Loja, Arquivos e Operação ficam visíveis na
// lateral do computador ([C13]: escondidos no menu do avatar, pareciam ter sumido).
import {
  Activity, Archive, Bell, Boxes, CalendarDays, Clock, Cpu, DatabaseBackup, FolderOpen, FolderTree,
  Gamepad2, Globe2, HardDrive, FolderGit2, History, KeyRound, Layers, LayoutDashboard, LayoutGrid,
  ListTree, MoreHorizontal, Network, Palette, Pin, Rocket, Server, Settings, ShieldCheck,
  ShoppingBag, SlidersHorizontal, CircleHelp, SquareTerminal, TerminalSquare, Sparkles, Users, Wrench,
} from 'lucide-svelte';
import { visibleGroups, visibleItems } from '../lib/nav-rules.js';
import { PLACES, SYSTEM_TABS, placesFor, systemTabsFor } from '../lib/redesenho-nav.js';
import { Home } from 'lucide-svelte';
export { activeNavId } from '../lib/nav-rules.js';

// route: tela do Screen.svelte. section: seção de Configurações. detail: detalhe do host.
export const TOP_TABS = [
  { id: 'home', labelKey: 'nav.home', route: 'inicio-apps' },
  { id: 'visao-geral', labelKey: 'nav.overview', route: 'inicio' },
  { id: 'hosts', labelKey: 'nav.hosts', route: 'operacao' },
  { id: 'apps', labelKey: 'nav.gitops', route: 'apps' },
  { id: 'loja', labelKey: 'nav.store', route: 'loja', admin: true },
  { id: 'conteineres', labelKey: 'nav.containers', route: 'gitops' },
  { id: 'backups', labelKey: 'nav.backups', route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio' },
  { id: 'deploys', labelKey: 'nav.deploys', route: 'historico' },
  { id: 'logs', labelKey: 'nav.logs', route: 'historico' },
  { id: 'configuracoes', labelKey: 'nav.settings', route: 'configuracoes', section: 'geral' },
];

export const SIDEBAR_GROUPS = [
  {
    titleKey: 'nav.group.main',
    items: [
      { id: 'home', labelKey: 'nav.home', icon: LayoutGrid, route: 'inicio-apps' },
      { id: 'visao-geral', labelKey: 'nav.overview', icon: LayoutDashboard, route: 'inicio' },
      { id: 'hosts', labelKey: 'nav.hosts', icon: Server, route: 'operacao', countKey: 'hosts' },
      { id: 'apps', labelKey: 'nav.gitops', icon: LayoutGrid, route: 'apps' },
      { id: 'loja', labelKey: 'nav.store', icon: ShoppingBag, route: 'loja', admin: true },
      { id: 'ia', labelKey: 'nav.ai', icon: Sparkles, route: 'configuracoes', section: 'ia', admin: true, fallback: 'inicio' },
      { id: 'arquivos', labelKey: 'nav.files', icon: FolderOpen, route: 'arquivos', admin: true },
      { id: 'operacao', labelKey: 'nav.ops', icon: Activity, route: 'operacao' },
      { id: 'conteineres', labelKey: 'nav.containers', icon: Boxes, route: 'gitops', countKey: 'containers' },
      { id: 'armazenamento', labelKey: 'nav.storage', icon: HardDrive, route: 'operacao', detail: 'storage' },
      { id: 'backups', labelKey: 'nav.backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio', alertKey: 'backup' },
      { id: 'deploys', labelKey: 'nav.deploys', icon: Rocket, route: 'historico' },
      { id: 'logs', labelKey: 'nav.logs', icon: ListTree, route: 'historico' },
    ],
  },
  {
    titleKey: 'nav.group.hostsNetwork',
    items: [
      { id: 'hosts-ligados', labelKey: 'nav.hostsLinked', icon: Server, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao', countKey: 'hosts' },
      { id: 'terminal-ssh', labelKey: 'nav.terminalSsh', icon: TerminalSquare, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao' },
      { id: 'rede', labelKey: 'nav.networkDomain', icon: Globe2, route: 'configuracoes', section: 'rede', admin: true, fallback: 'operacao' },
    ],
  },
  {
    titleKey: 'nav.group.system',
    items: [
      { id: 'sistema', labelKey: 'nav.group.system', icon: SlidersHorizontal, route: 'configuracoes', section: 'servidor', admin: true, fallback: 'operacao' },
      { id: 'configuracoes', labelKey: 'nav.settings', icon: Settings, route: 'configuracoes', section: 'geral' },
      { id: 'ajuda', labelKey: 'nav.help', icon: CircleHelp, route: 'mais' },
    ],
  },
];

// Telas dentro de Mais, na ordem em que aparecem lá.
export const MORE_ITEMS = [
  { id: 'inicio-apps', labelKey: 'nav.homeApps', icon: LayoutGrid },
  { id: 'arquivos', labelKey: 'nav.files', icon: FolderOpen, admin: true },
  { id: 'historico', labelKey: 'nav.history', icon: History },
  { id: 'aparencia', labelKey: 'nav.appearance', icon: Palette },
  { id: 'configuracoes', labelKey: 'nav.settings', icon: Settings },
];

// Menu do avatar: atalhos repetidos de propósito, além da lateral.
export const ACCOUNT_ITEMS = [
  { id: 'apps', labelKey: 'nav.gitops', icon: LayoutGrid },
  { id: 'loja', labelKey: 'nav.store', icon: ShoppingBag, admin: true },
  { id: 'operacao', labelKey: 'nav.ops', icon: Activity },
  { id: 'inicio-apps', labelKey: 'nav.homeWidgets', icon: Archive },
  { id: 'mais', labelKey: 'nav.more', icon: MoreHorizontal },
  { id: 'configuracoes', labelKey: 'nav.accountSession', icon: Settings, section: 'geral' },
];

export const moreFor = (role) => MORE_ITEMS.filter((i) => !i.admin || role === 'admin');
export const accountFor = (role) => ACCOUNT_ITEMS.filter((i) => !i.admin || role === 'admin');


// Busca geral: telas pelo nome que a pessoa procura, incluindo o Início antigo.
export const SEARCH_SCREENS = [
  { id: 'inicio', labelKey: 'nav.overview', icon: LayoutDashboard },
  { id: 'inicio-apps', labelKey: 'nav.homeApps', icon: LayoutGrid },
  { id: 'apps', labelKey: 'nav.gitops', icon: LayoutGrid },
  { id: 'gitops', labelKey: 'nav.versionsGit', icon: FolderGit2 },
  { id: 'loja', labelKey: 'nav.store', icon: ShoppingBag, admin: true },
  { id: 'operacao', labelKey: 'nav.ops', icon: Activity },
  { id: 'mais', labelKey: 'nav.more', icon: MoreHorizontal },
];
export const navFor = (role) => SEARCH_SCREENS.filter((i) => !i.admin || role === 'admin');


export const sidebarFor = (role) => visibleGroups(SIDEBAR_GROUPS, role);
export const topTabsFor = (role) => visibleItems(TOP_TABS, role);

// ---- Layout opcional "módulos" (Aparência > Layout do painel) ----
// O atual continua o padrão. No modo opcional, o topo guarda so as opções
// principais e a lateral troca com o módulo aberto: clicou Hosts no topo, a
// lateral mostra as opções do host. Ícone (glyphicon) sempre a esquerda do
// rótulo, mesmo tamanho; ícones reais dos apps continuam nos tiles.
export const MODULE_TABS = [
  { id: 'home', labelKey: 'nav.home', icon: LayoutGrid, route: 'inicio-apps' },
  { id: 'visao-geral', labelKey: 'nav.overview', icon: LayoutDashboard, route: 'inicio' },
  { id: 'hosts', labelKey: 'nav.hosts', icon: Server, route: 'operacao' },
  { id: 'apps', labelKey: 'nav.gitops', icon: Boxes, route: 'apps' },
  { id: 'loja', labelKey: 'nav.store', icon: ShoppingBag, route: 'loja', admin: true },
  { id: 'arquivos', labelKey: 'nav.files', icon: FolderOpen, route: 'arquivos', admin: true },
  { id: 'sistema', labelKey: 'nav.group.system', icon: SlidersHorizontal, route: 'configuracoes', section: 'geral' },
];

export const MODULE_SIDEBARS = {
  home: [
    { titleKey: 'nav.group.boards', items: [
      { id: 'home', labelKey: 'nav.boardHome', icon: LayoutGrid, route: 'inicio-apps' },
      { id: 'home-midia', labelKey: 'nav.boardMedia', icon: Archive, route: 'inicio-apps' },
      { id: 'home-monitoramento', labelKey: 'nav.boardMonitoring', icon: Activity, route: 'inicio-apps' },
      { id: 'home-jogos', labelKey: 'nav.boardGames', icon: Gamepad2, route: 'inicio-apps' },
    ] },
    { titleKey: 'nav.group.widgets', items: [
      { id: 'home-widgets', labelKey: 'settings.item.homeWidgets', icon: Layers, route: 'configuracoes', section: 'widgets' },
      { id: 'home-integracoes', labelKey: 'home.integrations', icon: Sparkles, route: 'inicio-apps' },
      { id: 'home-fixados', labelKey: 'nav.pinned', icon: Pin, route: 'inicio-apps' },
      { id: 'home-calendario', labelKey: 'nav.calendarRss', icon: CalendarDays, route: 'inicio-apps' },
    ] },
  ],
  'visao-geral': [
    { titleKey: 'nav.overview', items: [
      { id: 'visao-geral', labelKey: 'nav.hostSummary', icon: LayoutDashboard, route: 'inicio' },
      { id: 'operacao', labelKey: 'nav.ops', icon: Activity, route: 'operacao' },
      { id: 'armazenamento', labelKey: 'nav.storage', icon: HardDrive, route: 'operacao', detail: 'storage' },
      { id: 'backups', labelKey: 'nav.backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio', alertKey: 'backup' },
    ] },
  ],
  hosts: [
    { titleKey: 'nav.hosts', items: [
      { id: 'operacao', labelKey: 'nav.hostView', icon: Server, route: 'operacao', countKey: 'hosts' },
      { id: 'hosts-ligados', labelKey: 'nav.hostsLinked', icon: Network, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao', countKey: 'hosts' },
      { id: 'conteineres', labelKey: 'nav.containers', icon: Boxes, route: 'gitops', countKey: 'containers' },
      { id: 'armazenamento', labelKey: 'nav.storage', icon: HardDrive, route: 'operacao', detail: 'storage' },
      { id: 'backups', labelKey: 'nav.backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio', alertKey: 'backup' },
      { id: 'deploys', labelKey: 'nav.deploys', icon: Rocket, route: 'historico' },
      { id: 'logs', labelKey: 'nav.logs', icon: ListTree, route: 'historico' },
    ] },
    { titleKey: 'nav.group.network', items: [
      { id: 'terminal-ssh', labelKey: 'nav.terminalSsh', icon: TerminalSquare, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao' },
      { id: 'rede', labelKey: 'nav.networkDomain', icon: Globe2, route: 'configuracoes', section: 'rede', admin: true, fallback: 'operacao' },
    ] },
  ],
  apps: [
    { titleKey: 'nav.group.apps', items: [
      { id: 'apps', labelKey: 'nav.allApps', icon: LayoutGrid, route: 'apps' },
      { id: 'apps-fixados', labelKey: 'nav.pinned', icon: Pin, route: 'apps' },
      { id: 'apps-grupos', labelKey: 'nav.groups', icon: Layers, route: 'apps' },
      { id: 'conteineres', labelKey: 'nav.versionsGit', icon: FolderGit2, route: 'gitops', countKey: 'containers' },
      { id: 'apps-atualizar', labelKey: 'nav.updateApps', icon: Rocket, route: 'configuracoes', section: 'atualizar-apps', admin: true, fallback: 'apps' },
    ] },
  ],
  loja: [
    { titleKey: 'nav.group.store', items: [
      { id: 'loja', labelKey: 'nav.catalog', icon: ShoppingBag, route: 'loja', admin: true },
      { id: 'loja-stacks', labelKey: 'nav.readyStacks', icon: Layers, route: 'loja', admin: true },
      { id: 'apps', labelKey: 'nav.installed', icon: Boxes, route: 'apps' },
    ] },
  ],
  arquivos: [
    { titleKey: 'nav.group.files', items: [
      { id: 'arquivos', labelKey: 'nav.places', icon: FolderTree, route: 'arquivos', admin: true },
      { id: 'arquivos-compartilhar', labelKey: 'nav.share', icon: Network, route: 'arquivos', admin: true },
      { id: 'backups', labelKey: 'nav.backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio', alertKey: 'backup' },
    ] },
  ],
  sistema: [
    { titleKey: 'nav.group.server', items: [
      { id: 'sistema', labelKey: 'nav.server', icon: Server, route: 'configuracoes', section: 'servidor', admin: true, fallback: 'operacao' },
      { id: 'ia', labelKey: 'nav.aiHades', icon: Cpu, route: 'configuracoes', section: 'ia', admin: true, fallback: 'inicio' },
      { id: 'sistema-armazenamento', labelKey: 'nav.diskCleanup', icon: HardDrive, route: 'configuracoes', section: 'armazenamento', admin: true, fallback: 'operacao' },
      { id: 'sistema-ferramentas', labelKey: 'nav.toolbox', icon: Wrench, route: 'configuracoes', section: 'ferramentas', admin: true, fallback: 'operacao' },
    ] },
    { titleKey: 'nav.group.access', items: [
      { id: 'sistema-sso', labelKey: 'nav.sso', icon: ShieldCheck, route: 'configuracoes', section: 'sso', admin: true, fallback: 'inicio' },
      { id: 'sistema-usuarios', labelKey: 'nav.users', icon: Users, route: 'configuracoes', section: 'usuarios', admin: true, fallback: 'inicio' },
      { id: 'sistema-chaves', labelKey: 'nav.keysCredentials', icon: KeyRound, route: 'configuracoes', section: 'chaves', admin: true, fallback: 'inicio' },
      { id: 'sistema-terminal', labelKey: 'nav.terminal', icon: SquareTerminal, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao' },
    ] },
    { titleKey: 'nav.group.panel', items: [
      { id: 'configuracoes', labelKey: 'nav.settings', icon: Settings, route: 'configuracoes', section: 'geral' },
      { id: 'sistema-aparencia', labelKey: 'nav.appearanceLayout', icon: Palette, route: 'configuracoes', section: 'aparencia' },
      { id: 'sistema-notificacoes', labelKey: 'nav.notifications', icon: Bell, route: 'configuracoes', section: 'notificacoes' },
      { id: 'ajuda', labelKey: 'nav.help', icon: CircleHelp, route: 'mais' },
    ] },
  ],
};

export const moduleTabsFor = (role) => visibleItems(MODULE_TABS, role);
export const moduleSidebarFor = (moduleId, role) =>
  visibleGroups(MODULE_SIDEBARS[moduleId] ?? MODULE_SIDEBARS.sistema, role);

// ---- Redesenho (padrao desde 02/01/2027): 5 lugares, uma navegacao ----
// Icone (glyphicon/lucide) sempre a esquerda do rotulo. O mapa lugar/aba ->
// rota/hash mora em lib/redesenho-nav.js; aqui so o icone de cada um.
const PLACE_ICONS = {
  inicio: Home, apps: LayoutGrid, loja: ShoppingBag, arquivos: FolderOpen, sistema: Server,
};
export const placeItemsFor = (role) => placesFor(role).map((place) => ({ ...place, icon: PLACE_ICONS[place.id] }));

const SYSTEM_TAB_ICONS = {
  resumo: LayoutDashboard, operacao: Activity, hosts: Server, backups: DatabaseBackup,
  rede: Globe2, ia: Sparkles, configuracoes: Settings,
};
export const systemTabItemsFor = (role) =>
  systemTabsFor(role).map((tab) => ({ ...tab, icon: SYSTEM_TAB_ICONS[tab.id] }));

// Ctrl+K no redesenho: so destino que existe e abre o que promete, com a URL
// de cada um. Deploys/Ajuda/Versoes/Git morreram como destino; IA/Backups/
// Rede/Hosts apontam para a aba do Sistema.
export const SEARCH_SCREENS_RD = [
  { id: 'inicio', labelKey: 'nav.home', icon: Home, route: 'inicio-apps', hash: '#/inicio', words: 'inicio home favoritos widgets' },
  { id: 'apps', labelKey: 'nav.gitops', icon: LayoutGrid, route: 'apps', hash: '#/apps', words: 'apps instalados' },
  { id: 'conteineres', labelKey: 'nav.containers', icon: Boxes, route: 'gitops', hash: '#/apps/conteineres', words: 'conteineres containers docker vista apps' },
  { id: 'loja', labelKey: 'nav.store', icon: ShoppingBag, route: 'loja', hash: '#/loja', admin: true, words: 'loja instalar catalogo' },
  { id: 'arquivos', labelKey: 'nav.files', icon: FolderOpen, route: 'arquivos', hash: '#/arquivos', admin: true, words: 'arquivos pastas' },
  { id: 'sistema-resumo', labelKey: 'rd.tab.resumo', icon: LayoutDashboard, route: 'inicio', hash: '#/sistema/resumo', words: 'sistema resumo saude host cpu memoria disco' },
  { id: 'sistema-operacao', labelKey: 'nav.ops', icon: Activity, route: 'operacao', hash: '#/sistema/operacao', words: 'sistema operacao host' },
  { id: 'sistema-hosts', labelKey: 'nav.hosts', icon: Server, route: 'sistema-hosts', hash: '#/sistema/hosts', admin: true, words: 'hosts terminal ssh tailnet orfeu' },
  { id: 'sistema-backups', labelKey: 'nav.backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', hash: '#/sistema/backups', admin: true, words: 'backup copia restaurar' },
  { id: 'sistema-rede', labelKey: 'nav.networkDomain', icon: Globe2, route: 'configuracoes', section: 'rede', hash: '#/sistema/rede', admin: true, words: 'rede dominio cloudflare dns' },
  { id: 'sistema-ia', labelKey: 'nav.aiHades', icon: Sparkles, route: 'configuracoes', section: 'ia', hash: '#/sistema/ia', admin: true, words: 'ia hades modelo gateway' },
  { id: 'sistema-configuracoes', labelKey: 'nav.settings', icon: Settings, route: 'configuracoes', section: 'geral', hash: '#/sistema/configuracoes', words: 'configuracoes segredos conta sessao aparencia' },
  { id: 'alertas', labelKey: 'rd.alerts.title', icon: Bell, route: 'alertas', hash: '#/alertas', words: 'alertas notificacoes sino' },
  { id: 'historico', labelKey: 'nav.history', icon: History, route: 'historico', hash: '#/sistema/historico', words: 'historico atividade registro' },
];
export const searchScreensRdFor = (role) => SEARCH_SCREENS_RD.filter((i) => !i.admin || role === 'admin');
