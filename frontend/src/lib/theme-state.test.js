import test from 'node:test';
import assert from 'node:assert/strict';
import { sanitizeTheme, THEME_DEFAULTS } from './theme-state.js';
import { extremesOf } from './wallpaper.js';

test('preferência estragada volta ao padrão, campo a campo', () => {
  assert.deepEqual(sanitizeTheme(null), THEME_DEFAULTS);
  const t = sanitizeTheme({ mode: 'light', accent: 'red;}', textColor: '#ABCDEF', blur: 999, transparency: 50, wallpaperId: '");x' });
  assert.deepEqual(t, { ...THEME_DEFAULTS, mode: 'light', textColor: '#ABCDEF', transparency: 50 });
});

test('mede o ponto mais claro e o mais escuro da imagem', () => {
  const px = [[10, 10, 10], [200, 200, 200], [90, 90, 90]].flatMap((p) => [...p, 255]);
  assert.deepEqual(extremesOf(px), [[200, 200, 200], [10, 10, 10]]);
});
