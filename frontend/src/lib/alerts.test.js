import test from 'node:test';
import assert from 'node:assert/strict';
import { duration, groupAlerts } from './alerts.js';

test('duração do alerta em texto curto', () => {
  const at = (min) => new Date(min * 60000).toISOString();
  assert.equal(duration(at(0), at(0.2)), 'menos de 1 min');
  assert.equal(duration(at(0), at(12)), '12 min');
  assert.equal(duration(at(0), at(120)), '2 h');
  assert.equal(duration(at(0), at(26 * 60)), '1 d 2 h');
});

test('alertas repetidos agrupam por assunto com contagem e última ocorrência', () => {
  const g = groupAlerts([
    { id: 3, kind: 'temp', app: '', text: 'Processador a 98 °C', started: '2026-12-29T23:31:00', ended: null },
    { id: 2, kind: 'service', app: 'booklore', text: 'booklore não responde em booklore.cerbero.top', started: '2026-12-29T23:31:00', ended: null },
    { id: 1, kind: 'temp', app: '', text: 'Processador a 93 °C', started: '2026-12-29T22:50:00', ended: '2026-12-29T23:00:00' },
    { id: 0, kind: 'service', app: 'booklore', text: 'booklore não responde em booklore.cerbero.top', started: '2026-12-29T22:51:00', ended: '2026-12-29T23:10:00' },
  ]);
  assert.equal(g.length, 2);
  const temp = g.find((x) => x.kind === 'temp');
  assert.equal(temp.count, 2);
  assert.equal(temp.text, 'Processador a 98 °C');
  assert.equal(temp.open, true);
  assert.equal(g.find((x) => x.app === 'booklore').count, 2);
});
