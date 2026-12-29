// Aparência escolhida neste navegador. O que vier estragado do localStorage volta ao padrão.
import { isHex } from './contrast.js';

export const THEME_KEY = 'vl-theme';
export const THEME_DEFAULTS = {
  mode: 'dark', // 'dark' | 'light'
  accent: '#E11D48',
  textColor: '', // vazio = automática
  wallpaperId: 'green-coupe',
  blur: 14,
  transparency: 72,
  iconStyle: 'square', // 'round' (ícone pequeno e discreto) | 'square' (quadrado e maior)
};

const within = (v, min, max, fallback) => (Number.isFinite(v) && v >= min && v <= max ? v : fallback);

export function sanitizeTheme(raw) {
  const r = raw && typeof raw === 'object' ? raw : {};
  const d = THEME_DEFAULTS;
  return {
    mode: ['dark', 'light'].includes(r.mode) ? r.mode : d.mode,
    accent: isHex(r.accent) ? r.accent : d.accent,
    textColor: isHex(r.textColor) ? r.textColor : d.textColor,
    wallpaperId: typeof r.wallpaperId === 'string' && /^[a-z0-9:-]{1,80}$/.test(r.wallpaperId) ? r.wallpaperId : d.wallpaperId,
    blur: within(r.blur, 0, 24, d.blur),
    transparency: within(r.transparency, 35, 95, d.transparency),
    iconStyle: ['round', 'square'].includes(r.iconStyle) ? r.iconStyle : d.iconStyle,
  };
}

export function loadTheme() {
  try {
    return sanitizeTheme(JSON.parse(localStorage.getItem(THEME_KEY) || '{}'));
  } catch {
    return { ...THEME_DEFAULTS };
  }
}

export function saveTheme(state) {
  try {
    localStorage.setItem(THEME_KEY, JSON.stringify(sanitizeTheme(state)));
  } catch {
    // Navegador sem armazenamento: a escolha vale só nesta aba.
  }
}
