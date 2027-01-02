// Ícones do catálogo vêm em qualquer cor. Quando boa parte do desenho some no fundo do painel,
// ele ganha uma base clara ou escura. As cores do ícone nunca mudam.
import { contrast, toRgb, worst } from './contrast.js';

const PLATES = ['#ffffff', '#0f1115'];
const MIN_CONTRAST = 2; // abaixo disso o traço praticamente some
const MIN_VISIBLE = 0.6; // parte do desenho que precisa aparecer sem base
const MIN_GAIN = 0.15; // sem ganho claro, a base só polui

/** `data`: pixels RGBA (getImageData). `backgrounds`: fundos [r, g, b] onde o ícone aparece. */
export function iconPlate(data, backgrounds) {
  const pixels = [];
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] >= 128) pixels.push([data[i], data[i + 1], data[i + 2]]);
  }
  if (!pixels.length) return '';
  const share = (ratio) => pixels.filter((p) => ratio(p) >= MIN_CONTRAST).length / pixels.length;
  const current = share((p) => worst(p, backgrounds));
  if (current >= MIN_VISIBLE) return '';
  const [best] = PLATES
    .map((hex) => ({ hex, visible: share((p) => contrast(p, toRgb(hex))) }))
    .sort((a, b) => b.visible - a.visible);
  return best.visible - current >= MIN_GAIN ? best.hex : '';
}

/** Sem ícone: inicial do nome (ou do slug) sobre cor estável derivada do slug. Nunca tile preto. */
export function fallbackInitial(name, slug) {
  const letter = (String(name || slug || '?').trim().match(/\p{L}|\p{N}/u)?.[0] || '?').toUpperCase();
  let hash = 0;
  for (const ch of String(slug || name || '')) hash = (hash * 31 + ch.codePointAt(0)) % 360;
  return { letter, hue: hash };
}
