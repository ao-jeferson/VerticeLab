// Telas do painel. A barra lateral e a aba Mais do celular leem esta lista: uma tela nova entra aqui e em Screen.svelte.
// admin: só aparece para administradores.
import { Activity, Component, FolderOpen, History, Home, LayoutGrid, Palette, Settings, ShoppingBag } from 'lucide-svelte';

export const NAV_ITEMS = [
  { id: 'inicio', labelKey: 'nav.home', icon: Home },
  { id: 'gitops', labelKey: 'nav.gitops', icon: LayoutGrid, countKey: 'containers' },
  { id: 'loja', labelKey: 'nav.store', icon: ShoppingBag, admin: true },
  { id: 'arquivos', labelKey: 'nav.files', icon: FolderOpen, admin: true },
  { id: 'operacao', labelKey: 'nav.ops', icon: Activity },
  { id: 'historico', labelKey: 'nav.history', icon: History },
  { id: 'aparencia', labelKey: 'nav.appearance', icon: Palette },
  { id: 'uikit', labelKey: 'nav.uikit', icon: Component, admin: true },
  { id: 'configuracoes', labelKey: 'nav.settings', icon: Settings },
];

export const navFor = (role) => NAV_ITEMS.filter((i) => !i.admin || role === 'admin');
