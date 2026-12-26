import test from 'node:test';
import assert from 'node:assert/strict';
import { diffLines, neighbors, resultTone, historyError, formatWhen } from './versions.js';

const v = (sha, current = false) => ({ sha, at: '2026-12-25T17:15:00-03:00', subject: `publica ${sha}`, current });

test('voltar aponta para a versão mais antiga e avançar para a mais nova', () => {
  const h = { versions: [v('c'), v('b', true), v('a')], can_back: true, can_forward: true };
  const { back, forward } = neighbors(h);
  assert.equal(back.sha, 'a');
  assert.equal(forward.sha, 'c');
});

test('com a imagem fixa, voltar e avançar partem da versão de origem', () => {
  const { back, forward } = neighbors({ versions: [v('c'), { ...v('b'), pinned: true }, v('a')], can_back: true, can_forward: true });
  assert.deepEqual([back.sha, forward.sha], ['a', 'c']);
});

test('sem destino nas pontas do histórico', () => {
  assert.equal(neighbors({ versions: [v('b', true), v('a')], can_back: true, can_forward: false }).forward, null);
  assert.equal(neighbors({ versions: [v('b'), v('a', true)], can_back: false, can_forward: true }).back, null);
  assert.deepEqual(neighbors({ versions: [], can_back: false, can_forward: false }), { back: null, forward: null });
});

test('Komodo sem confirmar o deploy é aviso, não sucesso', () => {
  assert.equal(resultTone({ status: 'ok' }), 'ok');
  assert.equal(resultTone({ status: 'unchanged' }), 'ok');
  assert.equal(resultTone({ status: 'committed' }), 'warn');
});

test('explica app sem histórico e repositório não configurado', () => {
  assert.match(historyError({ status: 404, message: 'x' }), /ainda não tem versões/);
  assert.match(historyError({ status: 409, message: 'x' }), /repositório/i);
  assert.equal(historyError({ status: 500, message: '/api/x: HTTP 500' }), 'Não foi possível ler as versões: /api/x: HTTP 500');
});

test('data do commit aparece no fuso de quem olha', () => {
  assert.equal(formatWhen('2026-12-25T20:15:00+00:00', 'America/Sao_Paulo'), '25/12/2026, 17:15');
  assert.equal(formatWhen('inválida'), 'inválida');
});

test('diferença sem os cabeçalhos do Git', () => {
  const diff = 'diff --git a/x b/x\nindex 1..2\n--- a/x\n+++ b/x\n@@ -1,2 +1,2 @@ services\n igual\n---- a\n+novo\n\\ No newline at end of file';
  assert.deepEqual(diffLines(diff).map((l) => l.kind), ['gap', 'same', 'del', 'add']);
  assert.deepEqual(diffLines(''), []);
});
