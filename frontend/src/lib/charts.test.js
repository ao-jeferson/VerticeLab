import test from 'node:test';
import assert from 'node:assert/strict';
import { nearest, niceScale, segments, timeTicks } from './charts.js';

test('eixo em números redondos que cobrem o máximo', () => {
  assert.deepEqual(niceScale(100).ticks, [0, 25, 50, 75, 100]);
  assert.deepEqual(niceScale(0.7).ticks, [0, 0.2, 0.4, 0.6, 0.8]);
  assert.deepEqual(niceScale(0).ticks, [0, 1]);
  const bytes = niceScale(3.3 * 1024 ** 2, 4, 1024);
  assert.deepEqual(bytes.ticks.map((t) => t / 1024 ** 2), [0, 1, 2, 3, 4]);
});

test('marcas do tempo ficam dentro do período', () => {
  const start = Date.UTC(2026, 0, 10, 13, 20) / 1000;
  const day = timeTicks(start, start + 86400);
  assert.equal(day.length, 4);
  assert.ok(day.every((x) => x.t > start && x.t <= start + 86400));
  assert.equal(timeTicks(start, start + 7 * 86400).length, 7);
});

test('buraco nas leituras quebra a linha', () => {
  const pts = [[0, 1], [300, 1], [1200, 1]];
  assert.deepEqual(segments(pts, 300).map((s) => s.length), [2, 1]);
  assert.equal(nearest(pts, 280, 300)[0], 300);
  assert.equal(nearest(pts, 5000, 300), null);
});
