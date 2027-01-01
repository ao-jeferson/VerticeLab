// Navegação do layout operacional padrão (pedido do dono em 2026-12-30).
// As abas do topo e a barra lateral leem esta lista. Cada item aponta para uma
// tela real já existente. Apps, Loja, Arquivos e Operação ficam visíveis na
// lateral do computador ([C13]: escondidos no menu do avatar, pareciam ter sumido).
import {
  Activity, Archive, Boxes, DatabaseBackup, FolderOpen, Globe2, HardDrive,
  FolderGit2, History, LayoutDashboard, LayoutGrid, ListTree, MoreHorizontal, Palette,
  Rocket, Server, Settings, ShoppingBag, SlidersHorizontal, CircleHelp, TerminalSquare, Sparkles,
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
