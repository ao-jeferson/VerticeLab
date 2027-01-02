import test from 'node:test';
import assert from 'node:assert/strict';
import { classifyError, friendlyError, hasChartData, usageState } from './app-detail.js';

const tr = (key) => key;

test('HTTP cru vira código pequeno, nunca a mensagem principal', () => {
  const e = new Error('/api/apps/x/diagnosis: HTTP 500');
  e.status = 500;
  const out = friendlyError(e, tr, 'diag.failed');
  assert.equal(out.message, 'diag.failed');
  assert.equal(out.next, 'ap.err.nextServer');
  assert.equal(out.detail, 'HTTP 500');
  assert.doesNotMatch(out.message, /HTTP/);
});

test('explicação do servidor fica como detalhe, com próximo passo por tipo', () => {
  const notFound = Object.assign(new Error('App não encontrado no Git.'), { status: 404 });
  assert.deepEqual(
    (({ kind, detail }) => ({ kind, detail }))(classifyError(notFound)),
    { kind: 'notFound', detail: 'App não encontrado no Git.' },
  );
  assert.equal(friendlyError(notFound, tr, 'diag.failed').next, 'ap.err.nextNotFound');
  assert.equal(classifyError(new TypeError('Failed to fetch')).kind, 'network');
  assert.equal(classifyError('Não foi possível ler as métricas: HTTP 502').kind, 'server');
  assert.equal(classifyError(Object.assign(new Error('sem permissão'), { status: 403 })).kind, 'permission');
});

test('uso: parado, carregando, erro, vazio e pronto são estados diferentes', () => {
  assert.equal(usageState({ appState: 'stopped', data: null }), 'stopped');
  assert.equal(usageState({ appState: 'running', data: null }), 'loading');
  assert.equal(usageState({ appState: 'running', data: null, error: 'x' }), 'error');
  assert.equal(usageState({ appState: 'running', data: { total: {}, containers: [] } }), 'empty');
  assert.equal(usageState({ appState: 'running', data: { total: { cpu_percent: 0 }, containers: [] } }), 'ready');
  // Parado ganha de qualquer leitura velha: sem métrica enquanto não roda.
  assert.equal(usageState({ appState: 'stopped', data: { total: { cpu_percent: 3 }, containers: [] } }), 'stopped');
});

test('gráfico sem série é estado vazio, não três quadros em branco', () => {
  assert.equal(hasChartData(null), false);
  assert.equal(hasChartData({}), false);
  assert.equal(hasChartData({ cpu: { points: [] } }), true);
});
