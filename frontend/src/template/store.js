import { writable } from 'svelte/store';
import { resolveTheme } from '../lib/contrast.js';
import { loadTheme, saveTheme } from '../lib/theme-state.js';
import { initialRoute } from '../lib/pwa.js';

export const ACCENT_COLORS = [
  { id: 'rose', nameKey: 'ap2.colorRose', hex: '#E11D48' },
  { id: 'teal', nameKey: 'ap2.colorTeal', hex: '#0D9488' },
  { id: 'amber', nameKey: 'ap2.colorAmber', hex: '#D97706' },
  { id: 'blue', nameKey: 'ap2.colorBlue', hex: '#2563EB' },
  { id: 'violet', nameKey: 'ap2.colorViolet', hex: '#7C3AED' },
];

// Cores de fonte prontas. Qualquer outra pode ser escolhida; lib/contrast.js ajusta a que não der leitura.
export const TEXT_COLORS = [
  { id: 'auto', nameKey: 'ap2.colorAuto', hex: '' },
  { id: 'cream', nameKey: 'ap2.colorCream', hex: '#F5E6C8' },
  { id: 'ice', nameKey: 'ap2.colorIce', hex: '#DBEAFE' },
  { id: 'mint', nameKey: 'ap2.colorMint', hex: '#D1FAE5' },
  { id: 'graphite', nameKey: 'ap2.colorGraphite', hex: '#1F2937' },
  { id: 'navy', nameKey: 'ap2.colorNavy', hex: '#1E3A8A' },
];

export const WALLPAPERS = [
  {
    id: 'green-coupe',
    nameKey: 'ap2.wpPorsche',
    subtitle: 'Panamera Turbo',
    url: 'https://images.unsplash.com/photo-1503376780353-7e6692767b70?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'red-ferrari',
    nameKey: 'ap2.wpFerrari',
    subtitleKey: 'ap2.wpSportsCar',
    url: 'https://images.unsplash.com/photo-1583121274602-3e2820c69888?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'blue-rally',
    nameKey: 'ap2.wpLambo',
    subtitleKey: 'ap2.wpSportsCar',
    url: 'https://images.unsplash.com/photo-1544829099-b9a0c07fad1a?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'sunset-wing',
    nameKey: 'ap2.wpSunsetWing',
    subtitleKey: 'ap2.wpFlight',
    url: 'https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'mountain-road',
    nameKey: 'ap2.wpMountain',
    subtitleKey: 'ap2.wpNature',
    url: 'https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'graphite',
    nameKey: 'ap2.wpGraphite',
    subtitleKey: 'ap2.wpSolid',
    url: '',
  },
];

export const themeState = writable({ ...loadTheme(), mobilePreview: false });
themeState.subscribe(saveTheme);
// Cores finais e razões de contraste, calculadas pelo AdminTemplate.
export const resolvedTheme = writable(resolveTheme({ ...loadTheme(), extremes: null }));

// Rota atual, a mesma no computador e no celular: as telas de nav.js e, só no celular, 'apps' e 'mais'.
// Atalho da PWA instalada (/?tela=apps) abre direto na tela pedida.
export const activeRoute = writable(
  typeof window === 'undefined' ? 'inicio' : initialRoute(window.location.search, window.matchMedia('(max-width: 768px)').matches),
);
export const gitopsApp = writable(null); // app a abrir em Apps & GitOps, quando se chega lá por outra tela
// Detalhe do host aberto por cima da tela: 'sensors', 'storage' ou null.
export const hostDetail = writable(null);
// Painel lateral do app aberto por cima da tela: { key, tab, action } ou null. Abra com openAppPanel.
// action (start, stop ou restart) já começa executada, para quem escolheu a ação fora do painel.
export const appPanel = writable(null);
export const openAppPanel = (app, tab = 'geral', action = '') => appPanel.set({ key: app.key, tab, action });
export const searchOpen = writable(false); // busca geral (Ctrl+K)
export const shortcutForm = writable(false); // formulário de atalho externo
// Janela dos widgets do Início: {} para organizar, { city: id } para trocar a cidade, ou null.
export const widgetsDialog = writable(null);
export const settingsSection = writable('geral');
export const storeApp = writable(null); // app escolhido fora da Loja, para abrir direto na instalação

// Onde a pessoa parou na Loja. Só em memória: recarregar a página começa do início.
export const storePlace = writable({ q: '', category: '', sort: '', page: 1, anchor: null });
// Arquivo aberto no editor: { path, content, original, crlf, version } ou null.
// Fica aqui para o texto não se perder se a tela for trocada com o editor aberto.
export const fileDraft = writable(null);
export const filesPath = writable(''); // última pasta aberta em Arquivos
