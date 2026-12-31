// Mecanismo de contraste: tema, papel de parede e cor de fonte entram; saem cores que continuam legíveis.
// Referência: WCAG 2.x AA, 4,5:1 para texto e 3:1 para elementos gráficos.
export const AA_TEXT = 4.5;
export const AA_GRAPHIC = 3;

// veilTarget: folga entre o fundo e a cor de texto mais forte (branco ou preto), para o texto
// secundário e as cores de estado também caberem. O claro pede mais, senão verde e vermelho viram quase preto.
// inset: quanto uma caixa interna escurece o painel; igual a --vl-inset no template.css.
const BASE = {
  dark: {
    bg: [7, 9, 13], surface: [13, 17, 23], hover: [27, 34, 45], hoverAlpha: 0.96,
    veil: 0.88, veilTarget: 7, inset: 0.35, limit: [255, 255, 255],
    text: '#f4f6f8', muted: '#9aa7b4', dim: '#687586',
  },
  light: {
    bg: [238, 241, 245], surface: [255, 255, 255], hover: [255, 255, 255], hoverAlpha: 0.9,
    veil: 0.35, veilTarget: 9, inset: 0.05, limit: [0, 0, 0],
    text: '#111827', muted: '#4b5563', dim: '#6b7280',
  },
};
const STATUS = { green: '#10b981', amber: '#f59e0b', red: '#ef4444', blue: '#3b82f6' };
const SOFT = 0.16;

export const isHex = (v) => typeof v === 'string' && /^#[0-9a-fA-F]{6}$/.test(v);
export const toRgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
export const toHex = (rgb) => '#' + rgb.map((c) => Math.round(c).toString(16).padStart(2, '0')).join('');

export function luminance(rgb) {
  const [r, g, b] = rgb.map((c) => {
    const s = c / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a, b) {
  const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
}

/** Pinta `top` com opacidade `alpha` sobre `under`. */
export const over = (top, alpha, under) => top.map((c, i) => c * alpha + under[i] * (1 - alpha));
export const worst = (rgb, backgrounds) => Math.min(...backgrounds.map((b) => contrast(rgb, b)));

/** Aproxima a cor de `limit` (branco ou preto) só o necessário para atingir `min` em todos os fundos. */
export function ensureContrast(hex, backgrounds, min, limit) {
  const from = toRgb(hex);
  for (let i = 0; i <= 50; i++) {
    const candidate = toRgb(toHex(over(limit, i / 50, from)));
    if (worst(candidate, backgrounds) >= min) return toHex(candidate);
  }
  return toHex(limit);
}

/** Texto sobre uma cor cheia, como o botão primário: branco se der leitura, senão quase preto. */
export function readableOn(hex) {
  return contrast([255, 255, 255], toRgb(hex)) >= AA_TEXT ? '#ffffff' : '#0b0d11';
}

// Ajuste imperceptível não vira aviso na tela.
const differs = (a, b) => toRgb(a).some((c, i) => Math.abs(c - toRgb(b)[i]) > 16);
const rgba = (rgb, a) => `rgba(${rgb.map(Math.round).join(', ')}, ${a})`;

/**
 * Resolve as cores do painel.
 * `extremes`: ponto mais claro e mais escuro do papel de parede ([rgb, rgb]).
 * null = imagem não medida (supõe branco e preto); [] = sem imagem.
 */
export function resolveTheme({ mode, accent, textColor = '', transparency, blur, extremes = [] }) {
  const base = BASE[mode] ?? BASE.dark;
  const alpha = transparency / 100;
  // Foto real tem tons intermediários: além dos extremos, mede o ponto médio de cada par
  // (claro-escuro, mistura) para que o texto secundário não caia num tom de meio.
  const ends = extremes === null ? [[0, 0, 0], [255, 255, 255]] : extremes.length ? extremes : [base.bg];
  const mids = ends.flatMap((a, i) => ends.slice(i + 1).map((b) => a.map((c, k) => (c + b[k]) / 2)));
  const pixels = [...ends, ...mids];

  // O véu entre a imagem e o painel só escurece (ou clareia) mais quando a imagem exige.
  let veil = base.veil;
  while (veil < 1 && worst(base.limit, pixels.map((p) => over(base.bg, veil, p))) < base.veilTarget) {
    veil = Math.min(1, Math.round((veil + 0.01) * 100) / 100);
  }

  const pages = pixels.map((p) => over(base.bg, veil, p));
  const panels = pages.map((p) => over(base.surface, alpha, p));
  const insets = panels.map((p) => over([0, 0, 0], base.inset, p));
  const hovers = pages.map((p) => over(base.hover, base.hoverAlpha, p));
  const all = [...pages, ...panels, ...insets, ...hovers];
  const fix = (hex, bgs, min) => ensureContrast(hex, bgs, min, base.limit);
  const softOf = (hex) => [...panels, ...insets].map((p) => over(toRgb(hex), SOFT, p));

  const accentFill = fix(accent, [...panels, ...insets], AA_GRAPHIC);
  // Avisos e itens selecionados pintam o painel de leve: o texto comum também precisa caber ali.
  const tints = [accentFill, ...Object.values(STATUS)].flatMap(softOf);
  const everywhere = [...all, ...tints];

  const custom = isHex(textColor) ? textColor : '';
  const text = fix(custom || base.text, everywhere, AA_TEXT);
  // Com cor de fonte própria, os textos secundários são versões mais suaves dela.
  const softer = (amount) => toHex(over(base.surface, amount, toRgb(text)));
  // Texto secundário é o mais fraco: ganha folga sobre o 4,5:1 para tons que a amostra não pega (foto real).
  const SECONDARY = AA_TEXT + 0.5;
  const muted = fix(custom ? softer(0.25) : base.muted, everywhere, SECONDARY);
  const dim = fix(custom ? softer(0.4) : base.dim, everywhere, SECONDARY);

  const accentText = fix(accent, [...all, ...softOf(accentFill)], AA_TEXT);

  const vars = {
    '--vl-accent': accentFill,
    '--vl-accent-soft': rgba(toRgb(accentFill), SOFT),
    '--vl-accent-text': accentText,
    '--vl-on-accent': readableOn(accentFill),
    '--vl-text': text,
    '--vl-text-muted': muted,
    '--vl-text-dim': dim,
    '--vl-surface': rgba(base.surface, alpha),
    '--vl-raised': rgba(base.surface, Math.min(0.97, Math.max(alpha, 0.72))), // barra parada: vidro, mas legível rolando por baixo
    '--vl-panel-alpha': String(alpha),
    '--vl-blur': `${blur}px`,
    '--vl-veil': rgba(base.bg, veil),
  };
  for (const [name, hex] of Object.entries(STATUS)) {
    const color = fix(hex, [...all, ...softOf(hex)], AA_TEXT);
    vars[`--vl-${name}`] = color;
    vars[`--vl-${name}-soft`] = rgba(toRgb(hex), SOFT);
    vars[`--vl-on-${name}`] = readableOn(color);
  }

  return {
    vars,
    veil,
    veilRaised: veil > base.veil,
    backgrounds: { pages, panels, insets, hovers, tints },
    ratios: {
      text: worst(toRgb(text), everywhere),
      muted: worst(toRgb(muted), everywhere),
      dim: worst(toRgb(dim), everywhere),
      accent: worst(toRgb(accentText), all),
    },
    adjusted: {
      text: custom && differs(custom, text) ? { from: custom, to: text } : null,
      accent: differs(accent, accentFill) ? { from: accent, to: accentFill } : null,
    },
  };
}
