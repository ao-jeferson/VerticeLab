import { test } from 'node:test';
import assert from 'node:assert/strict';
import { normalizeSubdomain, subdomainProblem } from './app-route.js';

test('aceita nome curto e normaliza para minúsculas', () => {
  assert.equal(subdomainProblem(' Wiki-2 '), '');
  assert.equal(subdomainProblem('a'), '');
  assert.equal(normalizeSubdomain(' Wiki '), 'wiki');
});

test('recusa vazio, hífen na borda, caracteres estranhos e nome da plataforma', () => {
  for (const bad of ['', ' ', '-wiki', 'wiki-', 'wi ki', 'wiki.x', 'a'.repeat(64)]) {
    assert.notEqual(subdomainProblem(bad), '', bad);
  }
  assert.match(subdomainProblem('Komodo'), /plataforma/);
});
