import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { compareVersions, dismissUpdate, dismissedUpdateVersion, initialRoute, isStandalone, shouldShowInstall, shouldShowUpdate, installDismissed, dismissInstall } from './pwa.js';

test('atalho do manifest abre a tela pedida', () => {
  assert.equal(initialRoute('?tela=apps', true), 'apps');
  assert.equal(initialRoute('?tela=apps', false), 'apps');
  assert.equal(initialRoute('?tela=operacao'), 'operacao');
  assert.equal(initialRoute('?tela=home'), 'inicio-apps');
  assert.equal(initialRoute(''), 'inicio');
  assert.equal(initialRoute('?tela=qualquer'), 'inicio');
});

test('instalada é standalone ou navigator.standalone no iOS', () => {
  assert.equal(isStandalone({ matchMedia: () => ({ matches: true }), navigator: {} }), true);
  assert.equal(isStandalone({ matchMedia: () => ({ matches: false }), navigator: { standalone: true } }), true);
  assert.equal(isStandalone({ matchMedia: () => ({ matches: false }), navigator: {} }), false);
});

test('convite de instalação some instalada, dispensada ou sem prompt', () => {
  assert.equal(shouldShowInstall({ hasPrompt: true }), true);
  assert.equal(shouldShowInstall({ hasPrompt: true, standalone: true }), false);
  assert.equal(shouldShowInstall({ hasPrompt: true, dismissed: true }), false);
  assert.equal(shouldShowInstall({}), false);
});

test('dispensa do convite fica lembrada', () => {
  const store = new Map();
  const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
  assert.equal(installDismissed(storage), false);
  dismissInstall(storage);
  assert.equal(installDismissed(storage), true);
});

test('manifest é instalável, com atalhos e ícones any/maskable', () => {
  const manifest = JSON.parse(readFileSync(new URL('../../public/manifest.webmanifest', import.meta.url), 'utf8'));
  assert.equal(manifest.id, '/');
  assert.equal(manifest.scope, '/');
  assert.equal(manifest.display, 'standalone');
  assert.ok(manifest.categories.length);
  assert.ok(manifest.icons.some((i) => i.sizes === '192x192' && i.purpose === 'any'));
  assert.ok(manifest.icons.some((i) => i.sizes === '512x512' && i.purpose === 'maskable'));
  assert.deepEqual(manifest.shortcuts.map((s) => s.url), ['/?tela=apps', '/?tela=operacao']);
});

test('service worker não cacheia a API e preserva o push', () => {
  const sw = readFileSync(new URL('../../sw.js', import.meta.url), 'utf8');
  assert.match(sw, /startsWith\('\/api\/'\)/);
  assert.match(sw, /offline: true/);
  assert.match(sw, /addEventListener\('push'/);
  assert.match(sw, /SKIP_WAITING/);
});

test('banner de nova versão dispensado não volta na mesma versão', () => {
  const store = new Map();
  const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
  assert.equal(shouldShowUpdate('4.24.0', dismissedUpdateVersion(storage)), true);
  dismissUpdate('4.24.0', storage);
  assert.equal(dismissedUpdateVersion(storage), '4.24.0');
  assert.equal(shouldShowUpdate('4.24.0', dismissedUpdateVersion(storage)), false);
  assert.equal(shouldShowUpdate('4.23.0', dismissedUpdateVersion(storage)), false);
  assert.equal(shouldShowUpdate('4.25.0', dismissedUpdateVersion(storage)), true);
  // Hash de build diferente é build nova, mesmo sem ordem entre hashes.
  assert.equal(shouldShowUpdate('abc123def456', 'abc123def456'), false);
  assert.equal(shouldShowUpdate('000000000001', 'abc123def456'), true);
  assert.equal(compareVersions('v4.24.0', '4.23.9'), 1);
});
