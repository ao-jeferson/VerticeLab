// Telas do painel. A barra lateral e a aba Mais do celular leem esta lista: uma tela nova entra aqui e em Screen.svelte.
import { Activity, Component, Home, LayoutGrid, Palette, Settings, ShoppingBag } from 'lucide-svelte';

export const NAV_ITEMS = [
  { id: 'inicio', labelKey: 'nav.home', icon: Home },
  { id: 'gitops', labelKey: 'nav.gitops', icon: LayoutGrid, countKey: 'containers' },
  { id: 'loja', labelKey: 'nav.store', icon: ShoppingBag },
  { id: 'operacao', labelKey: 'nav.ops', icon: Activity },
  { id: 'aparencia', labelKey: 'nav.appearance', icon: Palette },
  { id: 'uikit', labelKey: 'nav.uikit', icon: Component },
  { id: 'configuracoes', labelKey: 'nav.settings', icon: Settings },
];
