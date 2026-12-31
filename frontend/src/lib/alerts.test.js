import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ALERT_BANNER_MS, alertBannerSignature, duration, groupAlerts, hasNewBannerAlerts, pruneBannerSignature,
} from './alerts.js';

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

test('banner some em 10 segundos e o mesmo assunto não volta', () => {
  assert.equal(ALERT_BANNER_MS, 10000);
  const grouped = groupAlerts([
    { kind: 'temp', app: '', text: 'Processador a 98 °C', started: '2026-12-30T21:48:00', ended: null },
  ]);
  const seen = alertBannerSignature(grouped);
  assert.equal(hasNewBannerAlerts(seen, grouped), false);
  // Temperatura oscilando é o mesmo assunto: não reaparece.
  const oscila = groupAlerts([
    { kind: 'temp', app: '', text: 'Processador a 99 °C', started: '2026-12-30T21:49:00', ended: null },
    { kind: 'temp', app: '', text: 'Processador a 98 °C', started: '2026-12-30T21:48:00', ended: null },
  ]);
  assert.equal(hasNewBannerAlerts(seen, oscila), false);
});

test('banner reaparece com assunto novo, severidade maior ou contagem material', () => {
  const base = groupAlerts([
    { kind: 'temp', app: '', text: 'Processador a 98 °C', started: '2026-12-30T21:48:00', ended: null },
  ]);
  const seen = alertBannerSignature(base);
  const novo = groupAlerts([
    { kind: 'app', app: 'booklore', text: 'booklore parado', started: '2026-12-30T21:50:00', ended: null },
    ...base,
  ]);
  assert.equal(hasNewBannerAlerts(seen, novo), true);
  const pior = [{ ...base[0], severity: 'critical' }];
  assert.equal(hasNewBannerAlerts(seen, pior), true);
  const muitos = [{ ...base[0], count: base[0].count + 3 }];
  assert.equal(hasNewBannerAlerts(seen, muitos), true);
  const poucos = [{ ...base[0], count: base[0].count + 2 }];
  assert.equal(hasNewBannerAlerts(seen, poucos), false);
});

test('assunto que sumiu sai do visto e volta como episódio novo', () => {
  const grouped = groupAlerts([
    { kind: 'temp', app: '', text: 'Processador a 98 °C', started: '2026-12-30T21:48:00', ended: null },
  ]);
  const seen = alertBannerSignature(grouped);
  const pruned = pruneBannerSignature(seen, []);
  assert.deepEqual(pruned, {});
  assert.equal(hasNewBannerAlerts(pruned, grouped), true);
});
