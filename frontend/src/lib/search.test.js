import test from 'node:test';
import assert from 'node:assert/strict';
import { matchesText, plain, search } from './search.js';

const items = [
  { id: 'tela', label: 'Loja', start: true },
  { id: 'app', label: 'jellyfin', hint: '192.168.0.5:8096' },
  { id: 'parar', label: 'Parar jellyfin' },
  { id: 'fuso', label: 'Servidor', words: 'fuso horário' },
];
const ids = (q) => search(items, q).map((i) => i.id);

test('nome que começa igual vem antes da ação', () => assert.deepEqual(ids('jelly'), ['app', 'parar']));
test('palavras em qualquer ordem, sem acento', () => {
  assert.deepEqual(ids('jellyfin parar'), ['parar']);
  assert.deepEqual(ids('HORARIO'), ['fuso']);
});
test('acha pelo endereço e não inventa resultado', () => {
  assert.deepEqual(ids('8096'), ['app']);
  assert.deepEqual(ids('xyz'), []);
});
test('sem texto mostra só os iniciais', () => assert.deepEqual(ids('  '), ['tela']));

test('filtro digitado ignora acento e caixa (Loja, Apps, env)', () => {
  assert.equal(plain('Música Vídeo'), 'musica video');
  assert.equal(matchesText('Biblioteca de Musica', 'música'), true);
  assert.equal(matchesText('Vídeos da família', 'videos familia'), true);
  assert.equal(matchesText('Fotos', 'música'), false);
  assert.equal(matchesText('Fotos', ''), true);
});
