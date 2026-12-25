import test from 'node:test';
import assert from 'node:assert/strict';
import { fitSize, uploadUrl } from './wallpaper-upload.js';

test('reduz a imagem mantendo a proporção e nunca amplia', () => {
  assert.deepEqual(fitSize(5120, 2880), [2560, 1440]);
  assert.deepEqual(fitSize(3000, 6000), [1280, 2560]);
  assert.deepEqual(fitSize(800, 600), [800, 600]);
});

test('só fundos enviados apontam para a API', () => {
  assert.equal(uploadUrl('upload:abc'), '/api/wallpapers/abc');
  assert.equal(uploadUrl('graphite'), null);
});
