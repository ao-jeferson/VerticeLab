import test from 'node:test';
import assert from 'node:assert/strict';
import { sanitizeTheme, THEME_DEFAULTS, LAYOUT_VERSION } from './theme-state.js';
import { extremesOf } from './wallpaper.js';

test('preferência estragada volta ao padrão, campo a campo', () => {
  assert.deepEqual(sanitizeTheme(null), THEME_DEFAULTS);
  const t = sanitizeTheme({ layout: LAYOUT_VERSION, mode: 'light', accent: 'red;}', textColor: '#ABCDEF', blur: 999, transparency: 50, wallpaperId: '");x' });
  assert.deepEqual(t, { ...THEME_DEFAULTS, mode: 'light', textColor: '#ABCDEF', transparency: 50 });
});

test('mede o ponto mais claro e o mais escuro da imagem', () => {
  const px = [[10, 10, 10], [200, 200, 200], [90, 90, 90]].flatMap((p) => [...p, 255]);
  assert.deepEqual(extremesOf(px), [[200, 200, 200], [10, 10, 10]]);
});

test('sem escolha de shell registrada, o redesenho é o padrão; escolha vale', () => {
  assert.equal(sanitizeTheme({ layout: LAYOUT_VERSION, shell: 'atual' }).shell, 'redesenho');
  assert.equal(sanitizeTheme({ layout: LAYOUT_VERSION, shell: 'atual', shellChosen: true }).shell, 'atual');
  assert.equal(sanitizeTheme({ layout: LAYOUT_VERSION, shell: 'modulos', shellChosen: true }).shell, 'modulos');
  assert.equal(sanitizeTheme(null).shell, 'redesenho');
});

test('aparência antiga migra uma vez para o padrão operacional escuro', () => {
  const old = sanitizeTheme({ mode: 'light', wallpaperId: 'green-coupe', blur: 14, transparency: 72 });
  assert.deepEqual(old, THEME_DEFAULTS);
  const chosen = sanitizeTheme({ ...old, mode: 'light', wallpaperId: 'green-coupe', blur: 14, transparency: 72 });
  assert.equal(chosen.mode, 'light');
  assert.equal(chosen.wallpaperId, 'green-coupe');
});
