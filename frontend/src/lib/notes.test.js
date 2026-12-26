import test from 'node:test';
import assert from 'node:assert/strict';
import { get } from 'svelte/store';
import { createNote } from './notes.js';

const widget = { id: 'n', title: '', text: 'a', rev: 1 };
const conflict = Object.assign(new Error('mudou'), { code: 'conflict' });

test('o que foi digitado durante a gravação também é salvo', async () => {
  const sent = [];
  let release;
  const note = createNote(widget, { save: (_, b) => { sent.push(b); return new Promise((r) => { release = () => r({ rev: b.rev + 1 }); }); } }, 0);
  note.edit({ text: 'ab' });
  const first = note.flush();
  note.edit({ text: 'abc' });
  release();
  await first;
  assert.equal(get(note).status, 'dirty');
  const second = note.flush();
  release();
  await second;
  assert.deepEqual(sent.map((b) => [b.rev, b.text]), [[1, 'ab'], [2, 'abc']]);
  assert.equal(get(note).status, 'saved');
});

test('leitura nova só entra quando não há nada por salvar', () => {
  const note = createNote(widget, {}, 1e6);
  note.sync({ ...widget, text: 'outro', rev: 2 });
  assert.equal(get(note).text, 'outro');
  note.edit({ text: 'meu' });
  note.sync({ ...widget, text: 'de lá', rev: 3 });
  assert.equal(get(note).text, 'meu');
  note.flush().catch(() => {});
});

test('conflito guarda as duas versões até a pessoa escolher', async () => {
  let rev = 5;
  const save = async (_, b) => { if (b.rev !== rev) throw conflict; return { rev: ++rev }; };
  const load = async () => ({ ...widget, text: 'de lá', rev });
  const mine = createNote(widget, { save, load }, 1e6);
  mine.edit({ text: 'meu' });
  await mine.flush();
  assert.deepEqual([get(mine).status, get(mine).text, get(mine).theirs.text], ['conflict', 'meu', 'de lá']);
  await mine.keepMine();
  assert.deepEqual([get(mine).status, get(mine).text, rev], ['saved', 'meu', 6]);

  const other = createNote(widget, { save, load }, 1e6);
  other.edit({ text: 'x' });
  await other.flush();
  other.useTheirs();
  assert.deepEqual([get(other).status, get(other).text], ['saved', 'de lá']);
});

test('falha mantém o texto e permite tentar de novo', async () => {
  let ok = false;
  const note = createNote(widget, { save: async () => { if (!ok) throw new Error('sem espaço'); return { rev: 2 }; } }, 1e6);
  note.edit({ text: 'b' });
  await note.flush();
  assert.deepEqual([get(note).status, get(note).error, get(note).text], ['error', 'sem espaço', 'b']);
  ok = true;
  await note.flush();
  assert.equal(get(note).status, 'saved');
});
