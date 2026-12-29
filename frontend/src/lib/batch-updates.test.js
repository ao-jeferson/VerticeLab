import { test } from 'node:test';
import assert from 'node:assert/strict';
import { batchBody, batchReview, defaultOn, selectable } from './batch-updates.js';

const ok = { app: 'affine', error: '', failed_before: false, unsafe: [] };
const risky = { app: 'bookstack', error: '', failed_before: false, unsafe: [{ service: 'b', files: ['/x'] }] };
const failed = { app: 'gitea', error: '', failed_before: true, unsafe: [] };

test('por padrão entra só quem não tem problema', () => {
  assert.equal(defaultOn(ok), true);
  assert.equal(defaultOn(risky), false);
  assert.equal(defaultOn(failed), false);
});

test('falha anterior não pode ser marcada', () => {
  assert.equal(selectable(failed), false);
  assert.equal(selectable(risky), true);
});

test('dados em risco só vão com aceite', () => {
  assert.deepEqual(batchBody([ok, risky], ['affine', 'bookstack'], []), { apps: ['affine', 'bookstack'], accept_data_loss: [] });
  assert.deepEqual(batchBody([ok, risky], ['affine', 'bookstack'], ['bookstack']), { apps: ['affine', 'bookstack'], accept_data_loss: ['bookstack'] });
});

test('o corpo só tem o que foi marcado', () => {
  assert.deepEqual(batchBody([ok, risky], ['affine'], ['bookstack']), { apps: ['affine'], accept_data_loss: [] });
});

test('revisão fala no número e no risco', () => {
  assert.equal(batchReview({ apps: [], accept_data_loss: [] }), 'Nenhum app marcado.');
  assert.match(batchReview({ apps: ['a'], accept_data_loss: [] }), /1 app vai ser/);
  assert.match(batchReview({ apps: ['a', 'b'], accept_data_loss: ['b'] }), /1 tem dados/);
});
