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
export { activeNavId } from '../lib/nav-rules.js';

// route: tela do Screen.svelte. section: seção de Configurações. detail: detalhe do host.
export const TOP_TABS = [
  { id: 'home', label: 'Home', route: 'inicio-apps' },
  { id: 'visao-geral', label: 'Visão Geral', route: 'inicio' },
  { id: 'hosts', label: 'Hosts', route: 'operacao' },
  { id: 'apps', label: 'Apps', route: 'apps' },
  { id: 'loja', label: 'Loja', route: 'loja', admin: true },
  { id: 'conteineres', label: 'Contêineres', route: 'gitops' },
  { id: 'backups', label: 'Backups', route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio' },
  { id: 'deploys', label: 'Deploys', route: 'historico' },
  { id: 'logs', label: 'Logs', route: 'historico' },
  { id: 'configuracoes', label: 'Configurações', route: 'configuracoes', section: 'geral' },
];

export const SIDEBAR_GROUPS = [
  {
    title: 'Principal',
    items: [
      { id: 'home', label: 'Home', icon: LayoutGrid, route: 'inicio-apps' },
      { id: 'visao-geral', label: 'Visão Geral', icon: LayoutDashboard, route: 'inicio' },
      { id: 'hosts', label: 'Hosts', icon: Server, route: 'operacao', countKey: 'hosts' },
      { id: 'apps', label: 'Apps', icon: LayoutGrid, route: 'apps' },
      { id: 'loja', label: 'Loja', icon: ShoppingBag, route: 'loja', admin: true },
      { id: 'ia', label: 'IA', icon: Sparkles, route: 'configuracoes', section: 'ia', admin: true, fallback: 'inicio' },
      { id: 'arquivos', label: 'Arquivos', icon: FolderOpen, route: 'arquivos', admin: true },
      { id: 'operacao', label: 'Operação', icon: Activity, route: 'operacao' },
      { id: 'conteineres', label: 'Contêineres', icon: Boxes, route: 'gitops', countKey: 'containers' },
      { id: 'armazenamento', label: 'Armazenamento', icon: HardDrive, route: 'operacao', detail: 'storage' },
      { id: 'backups', label: 'Backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio', alertKey: 'backup' },
      { id: 'deploys', label: 'Deploys', icon: Rocket, route: 'historico' },
      { id: 'logs', label: 'Logs', icon: ListTree, route: 'historico' },
    ],
  },
  {
    title: 'Hosts e rede',
    items: [
      { id: 'hosts-ligados', label: 'Hosts ligados', icon: Server, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao', countKey: 'hosts' },
      { id: 'terminal-ssh', label: 'Terminal SSH', icon: TerminalSquare, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao' },
      { id: 'rede', label: 'Rede e domínio', icon: Globe2, route: 'configuracoes', section: 'rede', admin: true, fallback: 'operacao' },
    ],
  },
  {
    title: 'Sistema',
    items: [
      { id: 'sistema', label: 'Sistema', icon: SlidersHorizontal, route: 'configuracoes', section: 'servidor', admin: true, fallback: 'operacao' },
      { id: 'configuracoes', label: 'Configurações', icon: Settings, route: 'configuracoes', section: 'geral' },
      { id: 'ajuda', label: 'Ajuda', icon: CircleHelp, route: 'mais' },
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
  { id: 'apps', label: 'Apps', icon: LayoutGrid },
  { id: 'loja', label: 'Loja', icon: ShoppingBag, admin: true },
  { id: 'operacao', label: 'Operação', icon: Activity },
  { id: 'inicio-apps', label: 'Home e widgets', icon: Archive },
  { id: 'mais', label: 'Mais', icon: MoreHorizontal },
  { id: 'configuracoes', label: 'Conta e sessão', icon: Settings, section: 'geral' },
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
  { id: 'home', label: 'Home', icon: LayoutGrid, route: 'inicio-apps' },
  { id: 'visao-geral', label: 'Visão Geral', icon: LayoutDashboard, route: 'inicio' },
  { id: 'hosts', label: 'Hosts', icon: Server, route: 'operacao' },
  { id: 'apps', label: 'Apps', icon: Boxes, route: 'apps' },
  { id: 'loja', label: 'Loja', icon: ShoppingBag, route: 'loja', admin: true },
  { id: 'arquivos', label: 'Arquivos', icon: FolderOpen, route: 'arquivos', admin: true },
  { id: 'sistema', label: 'Sistema', icon: SlidersHorizontal, route: 'configuracoes', section: 'geral' },
];

export const MODULE_SIDEBARS = {
  home: [
    { title: 'Quadros', items: [
      { id: 'home', label: 'Casa', icon: LayoutGrid, route: 'inicio-apps' },
      { id: 'home-midia', label: 'Mídia', icon: Archive, route: 'inicio-apps' },
      { id: 'home-monitoramento', label: 'Monitoramento', icon: Activity, route: 'inicio-apps' },
      { id: 'home-jogos', label: 'Jogos', icon: Gamepad2, route: 'inicio-apps' },
    ] },
    { title: 'Widgets', items: [
      { id: 'home-widgets', label: 'Widgets do Início', icon: Layers, route: 'configuracoes', section: 'widgets' },
      { id: 'home-integracoes', label: 'Integrações', icon: Sparkles, route: 'inicio-apps' },
      { id: 'home-fixados', label: 'Fixados', icon: Pin, route: 'inicio-apps' },
      { id: 'home-calendario', label: 'Calendário e RSS', icon: CalendarDays, route: 'inicio-apps' },
    ] },
  ],
  'visao-geral': [
    { title: 'Visão Geral', items: [
      { id: 'visao-geral', label: 'Resumo do host', icon: LayoutDashboard, route: 'inicio' },
      { id: 'operacao', label: 'Operação', icon: Activity, route: 'operacao' },
      { id: 'armazenamento', label: 'Armazenamento', icon: HardDrive, route: 'operacao', detail: 'storage' },
      { id: 'backups', label: 'Backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio', alertKey: 'backup' },
    ] },
  ],
  hosts: [
    { title: 'Hosts', items: [
      { id: 'operacao', label: 'Visão do host', icon: Server, route: 'operacao', countKey: 'hosts' },
      { id: 'hosts-ligados', label: 'Hosts ligados', icon: Network, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao', countKey: 'hosts' },
      { id: 'conteineres', label: 'Contêineres', icon: Boxes, route: 'gitops', countKey: 'containers' },
      { id: 'armazenamento', label: 'Armazenamento', icon: HardDrive, route: 'operacao', detail: 'storage' },
      { id: 'backups', label: 'Backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio', alertKey: 'backup' },
      { id: 'deploys', label: 'Deploys', icon: Rocket, route: 'historico' },
      { id: 'logs', label: 'Logs', icon: ListTree, route: 'historico' },
    ] },
    { title: 'Rede', items: [
      { id: 'terminal-ssh', label: 'Terminal SSH', icon: TerminalSquare, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao' },
      { id: 'rede', label: 'Rede e domínio', icon: Globe2, route: 'configuracoes', section: 'rede', admin: true, fallback: 'operacao' },
    ] },
  ],
  apps: [
    { title: 'Apps', items: [
      { id: 'apps', label: 'Todos os apps', icon: LayoutGrid, route: 'apps' },
      { id: 'apps-fixados', label: 'Fixados', icon: Pin, route: 'apps' },
      { id: 'apps-grupos', label: 'Grupos', icon: Layers, route: 'apps' },
      { id: 'conteineres', label: 'Versões e Git', icon: FolderGit2, route: 'gitops', countKey: 'containers' },
      { id: 'apps-atualizar', label: 'Atualizar apps', icon: Rocket, route: 'configuracoes', section: 'atualizar-apps', admin: true, fallback: 'apps' },
    ] },
  ],
  loja: [
    { title: 'Loja', items: [
      { id: 'loja', label: 'Catálogo', icon: ShoppingBag, route: 'loja', admin: true },
      { id: 'loja-stacks', label: 'Stacks prontas', icon: Layers, route: 'loja', admin: true },
      { id: 'apps', label: 'Instalados', icon: Boxes, route: 'apps' },
    ] },
  ],
  arquivos: [
    { title: 'Arquivos', items: [
      { id: 'arquivos', label: 'Lugares', icon: FolderTree, route: 'arquivos', admin: true },
      { id: 'arquivos-compartilhar', label: 'Compartilhar', icon: Network, route: 'arquivos', admin: true },
      { id: 'backups', label: 'Backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio', alertKey: 'backup' },
    ] },
  ],
  sistema: [
    { title: 'Servidor', items: [
      { id: 'sistema', label: 'Servidor', icon: Server, route: 'configuracoes', section: 'servidor', admin: true, fallback: 'operacao' },
      { id: 'ia', label: 'IA do Hades', icon: Cpu, route: 'configuracoes', section: 'ia', admin: true, fallback: 'inicio' },
      { id: 'sistema-armazenamento', label: 'Discos e limpeza', icon: HardDrive, route: 'configuracoes', section: 'armazenamento', admin: true, fallback: 'operacao' },
      { id: 'sistema-ferramentas', label: 'Toolbox', icon: Wrench, route: 'configuracoes', section: 'ferramentas', admin: true, fallback: 'operacao' },
    ] },
    { title: 'Acesso', items: [
      { id: 'sistema-sso', label: 'Login único (SSO)', icon: ShieldCheck, route: 'configuracoes', section: 'sso', admin: true, fallback: 'inicio' },
      { id: 'sistema-usuarios', label: 'Usuários', icon: Users, route: 'configuracoes', section: 'usuarios', admin: true, fallback: 'inicio' },
      { id: 'sistema-chaves', label: 'Chaves e credenciais', icon: KeyRound, route: 'configuracoes', section: 'chaves', admin: true, fallback: 'inicio' },
      { id: 'sistema-terminal', label: 'Terminal', icon: SquareTerminal, route: 'configuracoes', section: 'hosts', admin: true, fallback: 'operacao' },
    ] },
    { title: 'Painel', items: [
      { id: 'configuracoes', label: 'Configurações', icon: Settings, route: 'configuracoes', section: 'geral' },
      { id: 'sistema-aparencia', label: 'Aparência e layout', icon: Palette, route: 'configuracoes', section: 'aparencia' },
      { id: 'sistema-notificacoes', label: 'Notificações', icon: Bell, route: 'configuracoes', section: 'notificacoes' },
      { id: 'ajuda', label: 'Ajuda', icon: CircleHelp, route: 'mais' },
    ] },
  ],
};

export const moduleTabsFor = (role) => visibleItems(MODULE_TABS, role);
export const moduleSidebarFor = (moduleId, role) =>
  visibleGroups(MODULE_SIDEBARS[moduleId] ?? MODULE_SIDEBARS.sistema, role);
