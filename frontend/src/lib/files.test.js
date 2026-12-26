import test from 'node:test';
import assert from 'node:assert/strict';
import { baseName, breadcrumbs, fromEditor, nameError, parentPath, rootOf, toEditor, usesCrlf } from './files.js';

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
