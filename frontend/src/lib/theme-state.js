// Aparência escolhida neste navegador. O que vier estragado do localStorage volta ao padrão.
import { isHex } from './contrast.js';
import { sanitizeShell, SHELL_DEFAULT } from './shell-layout.js';

export const THEME_KEY = 'vl-theme';
export const LAYOUT_VERSION = 'operacional-v1';
export const THEME_DEFAULTS = {
  // Padrão pedido pelo dono em 2026-12-30: painel operacional escuro e denso,
  // sem papel de parede. Quem trocar a aparência depois mantém a própria escolha.
  layout: LAYOUT_VERSION,
  shell: SHELL_DEFAULT, // 'redesenho' (padrao, 5 lugares) | 'atual' | 'modulos' (reserva em Aparencia)
  shellChosen: false, // true depois que a pessoa escolhe o shell em Aparencia
  mode: 'dark', // 'dark' | 'light'
  accent: '#E11D48',
  textColor: '', // vazio = automática
  wallpaperId: 'graphite',
  blur: 0,
  transparency: 95, // opacidade dos painéis em % (nome antigo); a tela mostra transparência = 100 - isto
  iconStyle: 'square', // 'round' (ícone pequeno e discreto) | 'square' (quadrado e maior)
};

const within = (v, min, max, fallback) => (Number.isFinite(v) && v >= min && v <= max ? v : fallback);

export function sanitizeTheme(raw) {
  const r = raw && typeof raw === 'object' ? raw : {};
  const d = THEME_DEFAULTS;
  // Migração única para o layout operacional: a aparência antiga (papel de parede,
  // vidro fosco) não pode esconder o padrão novo. Depois da migração, o marcador
  // fica salvo e qualquer troca feita em Aparência passa a valer.
  const migrated = r.layout !== LAYOUT_VERSION;
  return {
    layout: LAYOUT_VERSION,
    // Sem escolha registrada, o redesenho é o padrão mesmo para quem já tinha
    // o shell antigo salvo como padrão anterior; a escolha em Aparência grava
    // shellChosen e passa a valer (inclusive voltar para a reserva).
    shell: r.shellChosen === true ? sanitizeShell(r.shell) : SHELL_DEFAULT,
    shellChosen: r.shellChosen === true,
    mode: migrated ? d.mode : (['dark', 'light'].includes(r.mode) ? r.mode : d.mode),
    accent: isHex(r.accent) ? r.accent : d.accent,
    textColor: isHex(r.textColor) ? r.textColor : d.textColor,
    wallpaperId: migrated ? d.wallpaperId
      : (typeof r.wallpaperId === 'string' && /^[a-z0-9:-]{1,80}$/.test(r.wallpaperId) ? r.wallpaperId : d.wallpaperId),
    blur: migrated ? d.blur : within(r.blur, 0, 24, d.blur),
    transparency: migrated ? d.transparency : within(r.transparency, 35, 95, d.transparency),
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
