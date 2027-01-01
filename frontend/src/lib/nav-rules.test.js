import test from 'node:test';
import assert from 'node:assert/strict';
import { activeNavId, navVisible, visibleGroups, visibleItems } from './nav-rules.js';

test('[C13] Apps, Loja, Arquivos e Operação acendem o próprio item', () => {
  assert.equal(activeNavId('apps'), 'apps');
  assert.equal(activeNavId('loja'), 'loja');
  assert.equal(activeNavId('arquivos'), 'arquivos');
  assert.equal(activeNavId('operacao'), 'operacao');
  assert.equal(activeNavId('gitops'), 'conteineres');
  assert.equal(activeNavId('inicio'), 'visao-geral');
  assert.equal(activeNavId('configuracoes', 'backup'), 'backups');
  assert.equal(activeNavId('configuracoes', 'hosts'), 'hosts-ligados');
  assert.equal(activeNavId('configuracoes', 'rede'), 'rede');
});

test('[C13] Loja e Arquivos só aparecem para admin; com fallback, continua visível', () => {
  const loja = { id: 'loja', admin: true };
  const arquivos = { id: 'arquivos', admin: true };
  const backups = { id: 'backups', admin: true, fallback: 'inicio' };
  const apps = { id: 'apps' };
  assert.equal(navVisible(loja, 'admin'), true);
  assert.equal(navVisible(loja, 'user'), false);
  assert.equal(navVisible(arquivos, undefined), false);
  assert.equal(navVisible(backups, 'user'), true);
  assert.equal(navVisible(apps, 'user'), true);
  assert.deepEqual(visibleItems([apps, loja, backups], 'user').map((i) => i.id), ['apps', 'backups']);
  assert.deepEqual(
    visibleGroups([{ title: 'Principal', items: [apps, loja] }, { title: 'Só admin', items: [arquivos] }], 'user')
      .map((g) => g.title),
    ['Principal'],
  );
});
