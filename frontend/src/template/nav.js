// Cinco módulos: Início, Apps, Loja, Operação e Mais. Arquivos, Histórico, Aparência e Configurações ficam dentro de Mais.
// A barra lateral e a barra do celular leem esta lista. admin: só aparece para administradores.
import { Activity, FolderOpen, History, Home, LayoutGrid, MoreHorizontal, Palette, Settings, ShoppingBag } from 'lucide-svelte';

export const NAV_ITEMS = [
  { id: 'inicio', labelKey: 'nav.home', icon: Home },
  { id: 'gitops', labelKey: 'nav.gitops', icon: LayoutGrid, countKey: 'containers' },
  { id: 'loja', labelKey: 'nav.store', icon: ShoppingBag, admin: true },
  { id: 'operacao', labelKey: 'nav.ops', icon: Activity },
  { id: 'mais', labelKey: 'nav.more', icon: MoreHorizontal },
];

// Telas dentro de Mais, na ordem em que aparecem lá.
export const MORE_ITEMS = [
  { id: 'arquivos', labelKey: 'nav.files', icon: FolderOpen, admin: true },
  { id: 'historico', labelKey: 'nav.history', icon: History },
  { id: 'aparencia', labelKey: 'nav.appearance', icon: Palette },
  { id: 'configuracoes', labelKey: 'nav.settings', icon: Settings },
];

export const navFor = (role) => NAV_ITEMS.filter((i) => !i.admin || role === 'admin');
export const moreFor = (role) => MORE_ITEMS.filter((i) => !i.admin || role === 'admin');
