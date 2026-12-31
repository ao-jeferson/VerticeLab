import test from 'node:test';
import assert from 'node:assert/strict';
import { classifyContainers, infraKind } from './accessories.js';
import { buildApps, homeApps, isHidden } from './apps.js';

const c = (name, extra = {}) => ({
  name, image: `x/${name}:1`, status: 'running', project: name, url: '', port: null, networks: [], ...extra,
});

test('Postgres da plataforma é acessório do VerticeLab, não app principal', () => {
  const apps = buildApps([
    c('verticelab-ui', { project: 'verticelab', url: 'https://vertice.casa.com' }),
    c('verticelab-postgres', { project: 'verticelab', image: 'postgres:16', service: 'postgres' }),
    c('tv', { url: 'https://tv.casa.com' }),
  ]);
  const pg = apps.find((a) => a.name === 'postgres');
  assert.deepEqual(pg.accessory, { kind: 'database', parent: 'VerticeLab' });
  assert.deepEqual(homeApps(apps).map((a) => a.name), ['tv']);
});

test('banco no mesmo projeto fica dentro do app, marcado como acessório', () => {
  const [app] = buildApps([
    c('wiki', { project: 'wiki', url: 'https://wiki.casa.com' }),
    c('wiki-db', { project: 'wiki', image: 'postgres:16', service: 'db' }),
    c('wiki-cache', { project: 'wiki', image: 'redis:7', service: 'cache' }),
  ]);
  assert.equal(app.accessory, null);
  assert.deepEqual(app.containers.filter((x) => x.accessory).map((x) => x.name), ['wiki-db', 'wiki-cache']);
  assert.equal(app.containers[1].parent, 'wiki');
});

test('banco avulso acha o pai pelo prefixo e pela rede compartilhada', () => {
  const byPrefix = classifyContainers([
    c('immich-server', { project: 'immich', url: 'https://fotos.casa.com' }),
    c('immich-postgres', { project: 'avulso', image: 'tensorchord/pgvecto-rs:pg16' }),
  ]);
  assert.deepEqual(byPrefix.get('immich-postgres'), { accessory: true, kind: 'database', parent: 'immich' });
  const known = classifyContainers([
    c('immich-server', { project: 'immich', url: 'https://fotos.casa.com', networks: ['immich_default'] }),
    c('immich-redis', { project: 'avulso', image: 'redis:7', networks: ['immich_default'] }),
  ]);
  assert.deepEqual(known.get('immich-redis'), { accessory: true, kind: 'cache', parent: 'immich' });
});

test('domínio próprio salva da classificação: pgAdmin e banco publicado são app', () => {
  const classified = classifyContainers([
    c('pgadmin', { image: 'dpage/pgadmin4:8', url: 'https://pg.casa.com' }),
    c('postgres', { image: 'postgres:16', url: 'https://db.casa.com' }),
    c('redis', { image: 'redis:7', url: 'http://192.168.0.5:6379', port: 6379 }),
  ]);
  assert.equal(classified.get('pgadmin').accessory, false);
  assert.equal(classified.get('postgres').accessory, false);
  // Porta publicada por IP não é domínio: continua acessório.
  assert.equal(classified.get('redis').accessory, true);
});

test('worker só é acessório com irmão principal; sozinho continua app', () => {
  const withMain = classifyContainers([
    c('loja', { project: 'loja', url: 'https://loja.casa.com' }),
    c('loja-worker', { project: 'loja', image: 'x/loja:1', service: 'worker' }),
  ]);
  assert.equal(withMain.get('loja-worker').kind, 'worker');
  const alone = classifyContainers([c('worker', { image: 'x/worker:1', service: 'worker' })]);
  assert.equal(alone.get('worker').accessory, false);
});

test('imagem conhecida com variante e registro é reconhecida', () => {
  assert.equal(infraKind({ image: 'docker.io/library/redis:7' }), 'cache');
  assert.equal(infraKind({ image: 'supabase/postgres:15' }), 'database');
  assert.equal(infraKind({ image: 'jellyfin/jellyfin:10' }), null);
});

test('[C16] esconder pela chave do app vale, e as chaves antigas continuam valendo', () => {
  const [app] = buildApps([c('wiki', { project: 'wiki', url: 'https://wiki.casa.com' })]);
  assert.equal(isHidden(app, ['p:wiki']), true);
  assert.equal(isHidden(app, ['c:wiki']), true);
  assert.equal(isHidden(app, []), false);
  assert.deepEqual(homeApps([app], ['p:wiki']), []);
});
