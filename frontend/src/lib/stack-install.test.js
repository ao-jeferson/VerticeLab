import test from 'node:test';
import assert from 'node:assert/strict';
import { installStack } from './stack-install.js';
import { INTEGRATED_STACKS } from './integrated-stacks.js';

const catalog = {
  '/api/catalog/a': { id: 'a', name: 'A', image: 'x/a:1', port: 80, volumes: ['/data'], defaults: {} },
  '/api/catalog/b': { id: 'b', name: 'B', image: 'x/b:1', port: 81, volumes: [], defaults: {}, installed: true },
  '/api/catalog/c': { id: 'c', name: 'C', image: 'x/c:1', port: 82, volumes: [], defaults: { env: [{ name: 'SENHA', required: true }] } },
};
const fetch = async (path) => {
  if (!catalog[path]) throw new Error('404');
  return catalog[path];
};

test('instala as apps na ordem e pula as que já estão instaladas', async () => {
  const posted = [];
  const post = async (path, body) => {
    posted.push([path, body.app_id]);
    return path.endsWith('preview') ? { errors: [], risks: [], images: [] } : { update_id: '' };
  };
  const got = await installStack(['a', 'b'], { fetch, post, wait: async () => ({ state: 'ok' }) });
  assert.deepEqual(got.done, [{ id: 'a', state: 'instalado' }, { id: 'b', state: 'já instalado' }]);
  assert.equal(got.stopped, '');
  assert.deepEqual(posted, [['/api/publish/preview', 'a'], ['/api/publish', 'a']]);
});

test('para no app que precisa de variável obrigatória, sem publicar o resto', async () => {
  const calls = [];
  const post = async (path, body) => { calls.push(body.app_id); return { errors: [], risks: [], images: [] }; };
  const got = await installStack(['c', 'a'], { fetch, post, wait: async () => ({ state: 'ok' }) });
  assert.equal(got.at, 'c');
  assert.match(got.stopped, /variáveis obrigatórias/);
  assert.deepEqual(calls, []);
});

test('erro da API para a stack e diz o motivo, sem derrubar a tela', async () => {
  const got = await installStack(['a', 'a'], { fetch, post: async () => { throw new Error('Disco cheio'); }, wait: async () => ({ state: 'ok' }) });
  assert.equal(got.stopped, 'Disco cheio');
  assert.equal(got.at, 'a');
  assert.deepEqual(got.done, []);
});

test('para quando a conferência acusa risco ou falha no deploy', async () => {
  const risky = await installStack(['a'], { fetch, post: async () => ({ errors: [], risks: ['Controle do Docker'], images: [] }), wait: async () => ({ state: 'ok' }) });
  assert.match(risky.stopped, /confirmação/);
  const failed = await installStack(['a'], {
    fetch,
    post: async (p) => (p.endsWith('preview') ? { errors: [], risks: [], images: [] } : { update_id: 'u1' }),
    wait: async () => ({ state: 'failed', error: 'sem espaço' }),
  });
  assert.equal(failed.stopped, 'sem espaço');
});

test('lista de stacks: cada app e cada origem estão preenchidos', () => {
  for (const stack of INTEGRATED_STACKS) {
    assert.ok(stack.apps.length >= 2, stack.id);
    assert.ok(stack.sources.every((s) => s.label && /^https:\/\//.test(s.url)), stack.id);
  }
});
