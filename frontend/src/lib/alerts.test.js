import test from 'node:test';
import assert from 'node:assert/strict';
import { duration } from './alerts.js';

test('duração do alerta em texto curto', () => {
  const at = (min) => new Date(min * 60000).toISOString();
  assert.equal(duration(at(0), at(0.2)), 'menos de 1 min');
  assert.equal(duration(at(0), at(12)), '12 min');
  assert.equal(duration(at(0), at(120)), '2 h');
  assert.equal(duration(at(0), at(26 * 60)), '1 d 2 h');
});
