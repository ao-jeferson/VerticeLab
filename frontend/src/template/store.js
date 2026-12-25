import { writable } from 'svelte/store';

export const ACCENT_COLORS = [
  { id: 'rose', name: 'Romã', hex: '#E11D48' },
  { id: 'teal', name: 'Turquesa', hex: '#0D9488' },
  { id: 'amber', name: 'Âmbar', hex: '#D97706' },
  { id: 'blue', name: 'Azul', hex: '#2563EB' },
  { id: 'violet', name: 'Violeta', hex: '#7C3AED' },
];

export const WALLPAPERS = [
  {
    id: 'green-coupe',
    name: 'Coupe verde clássico',
    subtitle: 'Vintage · 1972',
    url: 'https://images.unsplash.com/photo-1503376780353-7e6692767b70?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'red-ferrari',
    name: 'Ferrari vermelho',
    subtitle: 'Ferrari 458 · Itália',
    url: 'https://images.unsplash.com/photo-1583121274602-3e2820c69888?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'blue-rally',
    name: 'Rally azul',
    subtitle: 'Subaru WRX STI',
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
    name: 'Estrada nas montanhas',
    subtitle: 'Alpes suíços',
    url: 'https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=1920&q=80',
  },
  {
    id: 'graphite',
    name: 'Grafite simples',
    subtitle: 'Cor sólida',
    url: '',
  },
];

export const themeState = writable({
  mode: 'dark', // 'dark' | 'light'
  accent: '#E11D48',
  wallpaperId: 'green-coupe',
  blur: 14,
  transparency: 72,
  mobilePreview: false,
});

export const activeRoute = writable('inicio'); // 'inicio' | 'gitops' | 'loja' | 'operacao' | 'aparencia'
export const settingsSection = writable('geral');
export const storeApp = writable(null); // app escolhido fora da Loja, para abrir direto na instalação
export const mobileTab = writable('inicio'); // 'inicio' | 'apps' | 'loja' | 'alertas' | 'mais'
