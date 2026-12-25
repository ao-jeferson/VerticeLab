import test from 'node:test';
import assert from 'node:assert/strict';
import { formatUptime, groupSensors, tempLevel, sensorLabel } from './host.js';

test('uptime mostra a unidade que muda', () => {
  assert.equal(formatUptime(0), '—');
  assert.equal(formatUptime(65), '1min 5s');
  assert.equal(formatUptime(3 * 3600 + 120), '3h 2min');
  assert.equal(formatUptime(2 * 86400 + 3600), '2d 1h 0min');
});

test('sensores agrupados por tipo e origem, sem grupos vazios', () => {
  const groups = groupSensors([
    { kind: 'disk', source: 'WDC', device: 'sda', temp_c: 34 },
    { kind: 'cpu', source: 'coretemp', device: '', temp_c: 50 },
    { kind: 'cpu', source: 'coretemp', device: '', temp_c: 51 },
  ]);
  assert.deepEqual(groups.map((g) => g.kind), ['cpu', 'disk']);
  assert.equal(groups[0].sources[0].items.length, 2);
  assert.equal(groups[1].sources[0].name, 'WDC · sda');
});

test('nível usa o limite do próprio sensor', () => {
  assert.equal(tempLevel({ temp_c: 62, crit_c: 70 }), 'amber');
  assert.equal(tempLevel({ temp_c: 62, crit_c: 100 }), 'green');
  assert.equal(tempLevel({ temp_c: 95, crit_c: null, max_c: null }), 'red');
});

test('sensor sem rótulo recebe nome legível', () => {
  assert.equal(sensorLabel({ label: 'temp1' }, 1), 'Temperatura');
  assert.equal(sensorLabel({ label: 'temp2' }, 3), 'Sensor 2');
  assert.equal(sensorLabel({ label: 'Composite' }, 1), 'Composite');
});
