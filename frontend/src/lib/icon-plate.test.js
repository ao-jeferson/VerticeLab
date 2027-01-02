import test from 'node:test';
import assert from 'node:assert/strict';
import { fallbackInitial, iconPlate } from './icon-plate.js';

// Pixels RGBA, como em getImageData.
const px = (...groups) => groups.flatMap(([rgb, n, a = 255]) => Array(n).fill([...rgb, a]).flat());
const BLACK = [0, 0, 0], WHITE = [255, 255, 255], CLEAR = [0, 0, 0];
const dark = [[24, 27, 34]], light = [[255, 255, 255]];

test('ícone preto ganha base clara só no tema escuro', () => {
  const icon = px([BLACK, 40], [CLEAR, 60, 0]);
  assert.equal(iconPlate(icon, dark), '#ffffff');
  assert.equal(iconPlate(icon, light), '');
});

test('ícone branco ganha base escura só no tema claro', () => {
  const icon = px([WHITE, 40], [CLEAR, 60, 0]);
  assert.equal(iconPlate(icon, light), '#0f1115');
  assert.equal(iconPlate(icon, dark), '');
});

test('ícone colorido e legível fica sem base nos dois temas', () => {
  const icon = px([[220, 40, 40], 40], [CLEAR, 60, 0]);
  assert.equal(iconPlate(icon, dark), '');
  assert.equal(iconPlate(icon, light), '');
});

test('nome escrito em preto ao lado de um símbolo colorido também conta', () => {
  assert.equal(iconPlate(px([BLACK, 60], [[220, 40, 40], 40]), dark), '#ffffff');
});

test('considera o pior dos fundos medidos', () => {
  assert.equal(iconPlate(px([BLACK, 10]), [[200, 200, 200], [20, 20, 20]]), '#ffffff');
});

test('sem pixels visíveis não inventa base', () => {
  assert.equal(iconPlate(px([CLEAR, 100, 0]), dark), '');
  assert.equal(iconPlate([], dark), '');
});

test('não põe base quando ela quase não melhora a leitura', () => {
  // Rosa claro sobre painel quase branco: base branca daria no mesmo.
  assert.equal(iconPlate(px([[250, 200, 210], 10], [[234, 115, 140], 90]), [[251, 252, 253]]), '');
});

test('quase metade do desenho sumindo pede base, um quinto não', () => {
  assert.equal(iconPlate(px([BLACK, 45], [[30, 160, 90], 55]), dark), '#ffffff');
  assert.equal(iconPlate(px([BLACK, 20], [[30, 160, 90], 80]), dark), '');
});

test('ícone faltando vira inicial colorida estável', () => {
  const a = fallbackInitial('PhotoPrism', 'photoprism');
  assert.equal(a.letter, 'P');
  assert.deepEqual(a, fallbackInitial('PhotoPrism', 'photoprism'));
  assert.ok(a.hue >= 0 && a.hue < 360);
  assert.equal(fallbackInitial('', 'jellyfin').letter, 'J');
  assert.equal(fallbackInitial('', '').letter, '?');
});
