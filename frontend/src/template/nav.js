// Navegação do layout operacional padrão (pedido do dono em 2026-12-30).
// As abas do topo e a barra lateral leem esta lista. Cada item aponta para uma
// tela real já existente; Apps, Loja, Operação e Mais continuam acessíveis pelo
// menu do avatar, pela busca e pelos atalhos da Visão Geral.
import {
  Activity, Archive, Boxes, DatabaseBackup, FolderOpen, Globe2, HardDrive,
  History, LayoutDashboard, LayoutGrid, ListTree, MoreHorizontal, Palette,
  Rocket, Server, Settings, ShoppingBag, SlidersHorizontal, CircleHelp,
} from 'lucide-svelte';

// route: tela do Screen.svelte. section: seção de Configurações. detail: detalhe do host.
export const TOP_TABS = [
  { id: 'visao-geral', label: 'Visão Geral', route: 'inicio' },
  { id: 'hosts', label: 'Hosts', route: 'operacao' },
  { id: 'conteineres', label: 'Contêineres', route: 'gitops' },
  { id: 'armazenamento', label: 'Armazenamento', route: 'operacao', detail: 'storage' },
  { id: 'backups', label: 'Backups', route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio' },
  { id: 'deploys', label: 'Deploys', route: 'historico' },
  { id: 'logs', label: 'Logs', route: 'historico' },
  { id: 'configuracoes', label: 'Configurações', route: 'configuracoes', section: 'geral' },
];

export const SIDEBAR_GROUPS = [
  {
    title: 'Principal',
    items: [
      { id: 'visao-geral', label: 'Visão Geral', icon: LayoutDashboard, route: 'inicio' },
      { id: 'hosts', label: 'Hosts', icon: Server, route: 'operacao', countKey: 'hosts' },
      { id: 'conteineres', label: 'Contêineres', icon: Boxes, route: 'gitops', countKey: 'containers' },
      { id: 'armazenamento', label: 'Armazenamento', icon: HardDrive, route: 'operacao', detail: 'storage' },
      { id: 'backups', label: 'Backups', icon: DatabaseBackup, route: 'configuracoes', section: 'backup', admin: true, fallback: 'inicio', alertKey: 'backup' },
      { id: 'deploys', label: 'Deploys', icon: Rocket, route: 'historico' },
      { id: 'rede', label: 'Rede', icon: Globe2, route: 'configuracoes', section: 'rede', admin: true, fallback: 'operacao' },
      { id: 'logs', label: 'Logs', icon: ListTree, route: 'historico' },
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

// Menu do avatar: mantém Apps, Loja, Operação e Mais a um clique, sem poluir o layout.
export const ACCOUNT_ITEMS = [
  { id: 'gitops', label: 'Apps', icon: LayoutGrid },
  { id: 'loja', label: 'Loja', icon: ShoppingBag, admin: true },
  { id: 'operacao', label: 'Operação', icon: Activity },
  { id: 'inicio-apps', label: 'Início e widgets', icon: Archive },
  { id: 'mais', label: 'Mais', icon: MoreHorizontal },
  { id: 'configuracoes', label: 'Conta e sessão', icon: Settings, section: 'geral' },
];

export const moreFor = (role) => MORE_ITEMS.filter((i) => !i.admin || role === 'admin');
export const accountFor = (role) => ACCOUNT_ITEMS.filter((i) => !i.admin || role === 'admin');

// Qual item acende para a rota atual. Configurações acende pela seção aberta.
export function activeNavId(route, section = '') {
  if (route === 'inicio') return 'visao-geral';
  if (route === 'gitops' || route === 'apps') return 'conteineres';
  if (route === 'historico') return 'logs';
  if (route === 'configuracoes') {
    if (section === 'backup') return 'backups';
    if (section === 'rede') return 'rede';
    if (section === 'servidor' || section === 'administracao') return 'sistema';
    return 'configuracoes';
  }
  if (route === 'operacao') return 'hosts';
  if (route === 'mais') return 'ajuda';
  return '';
}

// Busca geral: telas pelo nome que a pessoa procura, incluindo o Início antigo.
export const SEARCH_SCREENS = [
  { id: 'inicio', labelKey: 'nav.overview', icon: LayoutDashboard },
  { id: 'inicio-apps', labelKey: 'nav.homeApps', icon: LayoutGrid },
  { id: 'gitops', labelKey: 'nav.gitops', icon: LayoutGrid },
  { id: 'loja', labelKey: 'nav.store', icon: ShoppingBag, admin: true },
  { id: 'operacao', labelKey: 'nav.ops', icon: Activity },
  { id: 'mais', labelKey: 'nav.more', icon: MoreHorizontal },
];
export const navFor = (role) => SEARCH_SCREENS.filter((i) => !i.admin || role === 'admin');
