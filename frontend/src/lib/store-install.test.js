import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { installDefaults, installPayload, publishTone, catalogQuery } from './store-install.js';

const app = { id: 'uptime-kuma', image: 'louislam/uptime-kuma:1', port: 3001 };

test('formulário começa com os dados do catálogo e acesso protegido', () => {
  const f = installDefaults(app);
  assert.deepEqual([f.image, f.port, f.subdomain, f.auth_mode], ['louislam/uptime-kuma:1', 3001, 'uptime-kuma', 'auth']);
});

test('corpo da publicação normaliza porta, imagem e subdomínio', () => {
  const body = installPayload(app, { ...installDefaults(app), port: '8081', image: ' x:1 ', subdomain: ' Status ' });
  assert.equal(body.app_id, 'uptime-kuma');
  assert.equal(body.port, 8081);
  assert.equal(body.image, 'x:1');
  assert.equal(body.subdomain, 'status');
  assert.equal(installPayload(app, { ...installDefaults(app), subdomain: ' ' }).subdomain, 'uptime-kuma');
});

test('pastas de dados vêm do catálogo e podem ser editadas, uma por linha', () => {
  const f = installDefaults({ ...app, volumes: ['/config', '/downloads'] });
  assert.deepEqual(installPayload(app, f).volumes, ['/config', '/downloads']);
  assert.deepEqual(installPayload(app, { ...f, volumes: ' /config \n\n' }).volumes, ['/config']);
  assert.deepEqual(installPayload(app, installDefaults({ ...app, volumes: [] })).volumes, []);
  assert.deepEqual(installPayload(app, installDefaults(app)).volumes, ['/data']);
  assert.equal(installPayload(app, f).accept_data_loss, false);
});

test('Komodo sem confirmação vira aviso', () => {
  assert.equal(publishTone({ komodo_warnings: ['sem credenciais'] }), 'warn');
  assert.equal(publishTone({ komodo_warnings: [] }), 'ok');
  assert.equal(publishTone({ status: 'unchanged' }), 'ok');
});

test('consulta do catálogo escapa busca e categoria', () => {
  assert.equal(catalogQuery({ q: 'a&b', category: 'Rede/DNS', page: 2 }), '/api/catalog?q=a%26b&category=Rede%2FDNS&page=2&per_page=24');
});

test('painel /legado não usa as rotas /api/stacks renomeadas para /api/apps', () => {
  const html = readFileSync(new URL('../../../app/static/index.html', import.meta.url), 'utf8');
  assert.doesNotMatch(html, /\/api\/stacks\//);
  assert.match(html, /\/api\/apps\/\$\{encodeURIComponent\(app\)\}\/ratelimit/);
  assert.match(html, /\/api\/apps\/\$\{encodeURIComponent\(app\)\}\/geoblock/);
});
