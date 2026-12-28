import { test } from 'node:test';
import assert from 'node:assert/strict';
import { activityType, alertType } from './notifications.js';

test('alertas de app e backup são erro; os de recurso são alerta', () => {
  assert.equal(alertType('app'), 'erro');
  assert.equal(alertType('backup'), 'erro');
  assert.equal(alertType('disk'), 'alerta');
  assert.equal(alertType('temp'), 'alerta');
});

test('atividades viram auth, setup, aviso, erro ou info', () => {
  assert.equal(activityType({ action: 'autenticação', detail: 'senha redefinida' }), 'auth');
  assert.equal(activityType({ action: 'configuração', detail: 'variável X alterada' }), 'setup');
  assert.equal(activityType({ action: 'histórico', detail: 'sem espaço' }), 'aviso');
  assert.equal(activityType({ action: 'app', detail: 'Nginx reiniciado' }), 'info');
  assert.equal(activityType({ action: 'backup', detail: 'falha ao copiar' }), 'erro');
});
