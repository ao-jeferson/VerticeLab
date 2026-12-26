import test from 'node:test';
import assert from 'node:assert/strict';
import { waitAddress, waitDeploy, deployResult } from './deploy.js';
import { publishTone } from './store-install.js';

const queue = (...items) => async () => {
  const item = items.length > 1 ? items.shift() : items[0];
  if (item instanceof Error) throw item;
  return item;
};
const fast = (fetcher) => ({ fetcher, interval: 1, limit: 200 });

test('espera até o deploy terminar', async () => {
  const r = await waitDeploy('x', undefined, fast(queue({ state: 'running' }, new Error('rede'), { state: 'failed', error: 'pull' })));
  assert.deepEqual(r, { state: 'failed', error: 'pull' });
});

test('desiste sem afirmar falha', async () => {
  assert.equal((await waitDeploy('x', undefined, fast(queue(new Error('rede'))))).state, 'unknown');
  assert.equal((await waitDeploy('x', () => false, fast(queue({ state: 'running' })))).state, 'running');
});

test('só é sucesso quando o Komodo termina sem erro', () => {
  const published = { message: 'm', url: 'http://ip:8080', komodo_warnings: [] };
  assert.equal(publishTone(deployResult(published, { state: 'ok' }, 'App')), 'ok');
  assert.equal(publishTone(deployResult(published, { state: 'failed', error: 'e' }, 'App')), 'error');
  assert.equal(publishTone(deployResult(published, { state: 'unknown' }, 'App')), 'warn');
});

test('o endereço fica fora da mensagem, para virar link sem o ponto final', () => {
  const r = deployResult({ url: 'http://192.168.1.5:8081' }, { state: 'ok' }, 'draw.io');
  assert.equal(r.message, 'draw.io instalado.');
  assert.equal(r.url, 'http://192.168.1.5:8081');
});

test('insiste no endereço até ele abrir, e devolve o motivo se o prazo acabar', async () => {
  const wrong = { state: 'wrong', message: 'leva a outro servidor' };
  assert.equal((await waitAddress('x', undefined, fast(queue(wrong, new Error('rede'), { state: 'ok' })))).state, 'ok');
  assert.deepEqual(await waitAddress('x', undefined, { fetcher: queue(wrong), limit: 0 }), wrong);
});
