import { test } from 'node:test';
import assert from 'node:assert/strict';
import { diagnosisSummary, problemCount } from './diagnosis.js';

test('app sem causa diz que nada impede', () => {
  assert.equal(diagnosisSummary({ state: 'ok', causes: [] }), 'Nada impede o app de responder.');
});

test('conta só as causas de problema', () => {
  const d = { state: 'attention', causes: [{ level: 'info' }, { level: 'problem' }] };
  assert.equal(problemCount(d), 1);
  assert.equal(diagnosisSummary(d), '1 causa provável. A primeira é a mais provável.');
});

test('só aviso não fala em problema', () => {
  assert.equal(diagnosisSummary({ state: 'attention', causes: [{ level: 'info' }] }), 'Sem problema, só um aviso.');
});

test('sem dados não mostra nada', () => {
  assert.equal(diagnosisSummary(null), '');
});
