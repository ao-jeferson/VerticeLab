import { writable } from 'svelte/store';
import { resolveTheme } from '../lib/contrast.js';
import { loadTheme, saveTheme } from '../lib/theme-state.js';
import { initialRoute } from '../lib/pwa.js';

export const ACCENT_COLORS = [
  { id: 'rose', name: 'Romã', hex: '#E11D48' },
  { id: 'teal', name: 'Turquesa', hex: '#0D9488' },
  { id: 'amber', name: 'Âmbar', hex: '#D97706' },
  { id: 'blue', name: 'Azul', hex: '#2563EB' },
  { id: 'violet', name: 'Violeta', hex: '#7C3AED' },
];

// Cores de fonte prontas. Qualquer outra pode ser escolhida; lib/contrast.js ajusta a que não der leitura.
export const TEXT_COLORS = [
  { id: 'auto', name: 'Automática', hex: '' },
  { id: 'cream', name: 'Creme', hex: '#F5E6C8' },
  { id: 'ice', name: 'Gelo', hex: '#DBEAFE' },
  { id: 'mint', name: 'Menta', hex: '#D1FAE5' },
  { id: 'graphite', name: 'Grafite', hex: '#1F2937' },
  { id: 'navy', name: 'Marinho', hex: '#1E3A8A' },
];

export const WALLPAPERS = [
  {
    id: 'green-coupe',
    name: 'Porsche preto',
    subtitle: 'Panamera Turbo',
    url: 'https://images.unsplash.com/photo-1503376780353-7e6692767b70?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'red-ferrari',
    name: 'Ferrari vermelha',
    subtitle: 'Carro esportivo',
    url: 'https://images.unsplash.com/photo-1583121274602-3e2820c69888?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'blue-rally',
    name: 'Lamborghini branca',
    subtitle: 'Carro esportivo',
    url: 'https://images.unsplash.com/photo-1544829099-b9a0c07fad1a?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'sunset-wing',
    name: 'Asa ao pôr do sol',
    subtitle: 'Vista de voo',
    url: 'https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'mountain-road',
    name: 'Vale nas montanhas',
    subtitle: 'Natureza',
    url: 'https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'graphite',
    name: 'Grafite simples',
    subtitle: 'Cor sólida',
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
