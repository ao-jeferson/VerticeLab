import test from 'node:test';
import assert from 'node:assert/strict';
import { AA_TEXT, AA_GRAPHIC, contrast, over, resolveTheme, toRgb, worst } from './contrast.js';

const COLORS = ['', '#000000', '#ffffff', '#808080', '#0f1115', '#eef1f5', '#ffff00', '#0000ff', '#E11D48'];
const ACCENTS = ['#E11D48', '#0D9488', '#D97706', '#2563EB', '#7C3AED', '#000000', '#ffffff', '#ffff00'];
const IMAGES = [[], null, [[255, 255, 255], [240, 240, 240]], [[0, 0, 0], [10, 10, 10]], [[255, 255, 0], [0, 0, 255]]];

test('contraste segue a fórmula da WCAG', () => {
  assert.equal(contrast([0, 0, 0], [255, 255, 255]).toFixed(1), '21.0');
  assert.equal(contrast([10, 10, 10], [10, 10, 10]), 1);
});

test('nenhuma combinação de tema, fundo, fonte e destaque fica ilegível', () => {
  for (const mode of ['dark', 'light'])
    for (const textColor of COLORS)
      for (const accent of ACCENTS)
        for (const extremes of IMAGES)
          for (const transparency of [35, 72, 95]) {
            const label = JSON.stringify({ mode, textColor, accent, extremes, transparency });
            const { vars, backgrounds } = resolveTheme({ mode, textColor, accent, extremes, transparency, blur: 0 });
            const { pages, panels, insets, hovers } = backgrounds;
            const all = [...pages, ...panels, ...insets, ...hovers];
            for (const k of ['text', 'text-muted', 'text-dim', 'accent-text', 'green', 'amber', 'red', 'blue'])
              assert.ok(worst(toRgb(vars[`--vl-${k}`]), all) >= AA_TEXT, `${k} ${label}`);
            for (const k of ['text', 'text-muted', 'text-dim'])
              assert.ok(worst(toRgb(vars[`--vl-${k}`]), backgrounds.tints) >= AA_TEXT, `${k} sobre aviso ${label}`);
            assert.ok(contrast(toRgb(vars['--vl-on-accent']), toRgb(vars['--vl-accent'])) >= AA_TEXT, `on-accent ${label}`);
            assert.ok(worst(toRgb(vars['--vl-accent']), panels) >= AA_GRAPHIC, `accent ${label}`);
            // Selo: texto de estado sobre o próprio fundo suave.
            const soft = panels.map((p) => over(toRgb('#f59e0b'), 0.16, p));
            assert.ok(worst(toRgb(vars['--vl-amber']), soft) >= AA_TEXT, `selo ${label}`);
          }
});

test('cor que já é legível não muda; a que some no fundo é ajustada e informada', () => {
  const base = { mode: 'dark', accent: '#E11D48', extremes: [], transparency: 72, blur: 0 };
  assert.equal(resolveTheme({ ...base, textColor: '#ffeeaa' }).vars['--vl-text'], '#ffeeaa');
  assert.equal(resolveTheme({ ...base, textColor: '#ffeeaa' }).adjusted.text, null);
  assert.equal(resolveTheme({ ...base, textColor: '#111111' }).adjusted.text.from, '#111111');
});

test('o véu do padrão operacional já nasce sólido, mesmo sobre imagem clara', () => {
  const base = { mode: 'dark', accent: '#E11D48', transparency: 95, blur: 0 };
  assert.ok(resolveTheme({ ...base, extremes: [[255, 255, 255], [5, 5, 5]] }).veil >= 0.88);
  assert.equal(resolveTheme({ ...base, extremes: [[40, 40, 40], [5, 5, 5]] }).veilRaised, false);
});

test('foto clara, escura e mista: o texto secundário passa também nos tons intermediários', () => {
  const photos = [
    [[250, 250, 250], [225, 228, 235]],
    [[12, 14, 18], [40, 44, 52]],
    [[255, 255, 0], [0, 0, 255], [128, 128, 128]],
  ];
  for (const mode of ['dark', 'light'])
    for (const extremes of photos)
      for (const transparency of [35, 72]) {
        const { vars, backgrounds } = resolveTheme({ mode, accent: '#E11D48', extremes, transparency, blur: 0 });
        const all = [...backgrounds.pages, ...backgrounds.panels, ...backgrounds.insets, ...backgrounds.hovers];
        for (const k of ['text', 'text-muted', 'text-dim'])
          assert.ok(worst(toRgb(vars[`--vl-${k}`]), all) >= AA_TEXT, `${k} ${mode} ${JSON.stringify(extremes)}`);
      }
});
