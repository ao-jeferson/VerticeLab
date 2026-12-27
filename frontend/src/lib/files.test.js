import test from 'node:test';
import assert from 'node:assert/strict';
import { baseName, breadcrumbs, filterEntries, fromEditor, nameError, parentPath, rootOf, sortEntries, toEditor, usesCrlf } from './files.js';

test('trilha começa na pasta liberada', () => {
  assert.deepEqual(breadcrumbs('/srv/stacks', '/srv/stacks'), [{ label: '/srv/stacks', path: '/srv/stacks' }]);
  assert.deepEqual(breadcrumbs('/srv/stacks/arr/config', '/srv/stacks').map((c) => c.path), ['/srv/stacks', '/srv/stacks/arr', '/srv/stacks/arr/config']);
});

test('pasta liberada mais específica, sem confundir prefixo de nome', () => {
  const roots = ['/opt/homelab', '/opt/homelab/apps'];
  assert.equal(rootOf('/opt/homelab/apps/arr', roots), '/opt/homelab/apps');
  assert.equal(rootOf('/opt/homelab-velho', roots), null);
});

test('nome e pasta de um caminho', () => {
  assert.equal(baseName('/srv/stacks/a.yml'), 'a.yml');
  assert.equal(parentPath('/srv/stacks/a.yml'), '/srv/stacks');
});

test('nomes recusados', () => {
  for (const name of ['', ' ', 'a/b', '.', '..']) assert.ok(nameError(name), name);
  assert.equal(nameError('config.yml'), '');
});

test('fim de linha do Windows volta igual', () => {
  const text = 'a\r\nb\r\n';
  assert.equal(toEditor(text), 'a\nb\n');
  assert.equal(fromEditor(toEditor(text), usesCrlf(text)), text);
  assert.equal(usesCrlf('a\nb\n'), false);
});

test('busca ignora maiúsculas e acentos, e pasta vazia da busca devolve tudo se o termo for vazio', () => {
  const entries = [{ name: 'Configuração.yml', kind: 'file' }, { name: 'dados', kind: 'dir' }];
  assert.deepEqual(filterEntries(entries, '  ').length, 2);
  assert.deepEqual(filterEntries(entries, 'configuracao').map((e) => e.name), ['Configuração.yml']);
  assert.deepEqual(filterEntries(entries, 'DADO').map((e) => e.name), ['dados']);
  assert.deepEqual(filterEntries(entries, 'nada'), []);
});

test('ordem: pastas primeiro, depois nome, tamanho ou data', () => {
  const entries = [
    { name: 'b.txt', kind: 'file', size: 10, mtime: 1 },
    { name: 'a10', kind: 'dir', size: 0, mtime: 5 },
    { name: 'a2', kind: 'dir', size: 0, mtime: 9 },
    { name: 'c.txt', kind: 'file', size: 900, mtime: 3 },
  ];
  assert.deepEqual(sortEntries(entries, 'name').map((e) => e.name), ['a2', 'a10', 'b.txt', 'c.txt']);
  assert.deepEqual(sortEntries(entries, 'size').map((e) => e.name), ['a2', 'a10', 'c.txt', 'b.txt']);
  assert.deepEqual(sortEntries(entries, 'date').map((e) => e.name), ['a2', 'a10', 'c.txt', 'b.txt']);
  assert.equal(entries[0].name, 'b.txt', 'não altera a lista original');
});
