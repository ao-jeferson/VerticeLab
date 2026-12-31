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

import { compareDiagnoses, formatBytes } from './diagnosis.js';

test('re-diagnóstico diz resolveu, continua ou piorou', () => {
  const before = { causes: [{ id: 'stopped' }] };
  assert.equal(compareDiagnoses(before, { causes: [] }, 'stopped'), 'resolved');
  assert.equal(compareDiagnoses(before, { causes: [{ id: 'stopped' }] }, 'stopped'), 'still');
  assert.equal(compareDiagnoses(before, { causes: [{ id: 'oom' }] }, 'stopped'), 'worse');
  assert.equal(compareDiagnoses(null, before, 'stopped'), null);
});

test('formatBytes sem leitura devolve null', () => {
  assert.equal(formatBytes(null), null);
  assert.equal(formatBytes(1536), '1.5 KB');
});
