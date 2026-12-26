import test from 'node:test';
import assert from 'node:assert/strict';
import { backupState, backupSummary, formatSize, isOtherVersion } from './backup.js';

test('uma falha não esconde a data do último backup bom', () => {
  const s = backupState({ last: { state: 'failed', at: '2026-12-26T06:00:00Z', message: 'sem espaço' }, last_ok: { at: '2026-12-25T06:00:00Z' } });
  assert.equal(s.tone, 'red');
  assert.match(s.detail, /sem espaço/);
  assert.match(s.detail, /Último bom: 25\/12\/2026/);
});

test('backup com aviso não aparece como em dia', () => {
  assert.equal(backupState({ last: { state: 'warning', at: '2026-12-26T06:00:00Z', message: 'incompleto' } }).tone, 'amber');
  assert.equal(backupState({}).label, 'Nunca feito');
});

test('o resumo só fica verde com todos os apps', () => {
  const ok = { app: 'a', last: { state: 'ok' }, last_ok: { at: '2026-12-26T06:00:00Z' } };
  assert.equal(backupSummary([ok]).tone, 'green');
  assert.equal(backupSummary([ok, { app: 'b' }]).tone, 'amber');
  assert.equal(backupSummary([ok, { app: 'b', last: { state: 'failed' } }]).text, 'Falhou em b');
  const warned = backupSummary([ok, { app: 'c', last: { state: 'warning' }, last_ok: ok.last_ok }]);
  assert.deepEqual([warned.title, warned.text, warned.tone], ['2 de 2 apps com backup', 'Com aviso em c', 'amber']);
  assert.equal(backupSummary([]).title, 'Nenhum app com backup');
});

test('tamanhos', () => {
  assert.equal(formatSize(0), '0 KB');
  assert.equal(formatSize(1.5e9), '1,5 GB');
  assert.equal(formatSize(null), 'tamanho não calculado');
});

test('latest que mudou de imagem conta como outra versão', () => {
  const now = { version: 'a', images: { web: 'x:latest@sha256:2' } };
  assert.equal(isOtherVersion({ version: 'a', images: { web: 'x:latest@sha256:1' } }, now), true);
  assert.equal(isOtherVersion({ version: 'a', images: { web: 'x:latest@sha256:2' } }, now), false);
  assert.equal(isOtherVersion({ version: 'a', images: { web: 'x:latest' } }, now), false);
  assert.equal(isOtherVersion({ version: 'b' }, now), true);
  assert.equal(isOtherVersion({}, now), false);
});
