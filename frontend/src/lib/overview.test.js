import assert from 'node:assert/strict';
import test from 'node:test';
import {
  areaPath, clampPercent, deploymentItems, networkRates, nextBackupSlot,
  percentOf, resolvedLastWeek, sparkline,
} from './overview.js';

test('percentual ausente continua ausente, sem número inventado', () => {
  assert.equal(percentOf(1, 4), 25);
  assert.equal(percentOf(null, 4), null);
  assert.equal(percentOf(1, 0), null);
  assert.equal(clampPercent(120), 100);
  assert.equal(clampPercent(undefined), null);
});

test('gráfico só existe com pelo menos dois pontos reais', () => {
  assert.equal(sparkline([]), '');
  assert.equal(sparkline([[1, 10]]), '');
  assert.match(sparkline([[1, 10], [2, 20]], 100, 40, 100), /^M0\.0,/);
  assert.match(areaPath([[1, 10], [2, 20]], 100, 40, 100), /Z$/);
});

test('taxa de rede usa as amostras reais do servidor', () => {
  assert.deepEqual(networkRates([
    { t: 10, rx: 1000, tx: 500 },
    { t: 12, rx: 3000, tx: 900 },
  ]), [{ t: 10, rx: 1000, tx: 500 }, { t: 12, rx: 3000, tx: 900 }]);
  assert.deepEqual(networkRates([]), []);
});

test('deploy do Git não ganha selo de sucesso sem prova', () => {
  const items = deploymentItems(
    [{ id: 1, action: 'publicar', detail: 'sonarr enviado ao Git e ao Komodo', time: '2026-12-30T10:00:00Z' }],
    [{ hash: 'abc1234', message: 'Atualiza jellyfin', date: '2026-12-30T09:00:00Z' }],
  );
  assert.equal(items[0].label, 'Sucesso');
  assert.equal(items[1].label, 'Registrado');
  assert.deepEqual(deploymentItems([], []), []);
});

test('próximo backup só existe com agenda real', () => {
  const now = new Date('2026-12-30T12:00:00Z');
  assert.equal(nextBackupSlot([{ frequency: 'off' }], { hour: 3, timezone: 'UTC' }, now), null);
  assert.equal(
    nextBackupSlot([{ frequency: 'daily' }], { hour: 3, timezone: 'UTC' }, now).toISOString(),
    '2026-12-31T03:00:00.000Z',
  );
});

test('alertas resolvidos contam só os encerrados da última semana', () => {
  const now = Date.parse('2026-12-30T12:00:00Z');
  assert.equal(resolvedLastWeek([
    { ended: '2026-12-29T12:00:00Z' },
    { ended: '2026-12-20T12:00:00Z' },
    { ended: null },
  ], now), 1);
});
