
import test from 'node:test';
import assert from 'node:assert/strict';
import { validateTheme } from './theme.js';
import themes from './official-themes.json' with { type: 'json' };
test('temas oficiais são válidos', () => {
  assert.equal(themes.length, 7);
  for (const t of themes) assert.equal(validateTheme(t).ok, true, t.id);
});
test('rejeita token fora da lista e valor inseguro', () => {
  const bad = { id:'x-tema', name:'X', version:'1.0.0', mode:'dark', tokens:{ '--evil':'#ffffff' } };
  assert.equal(validateTheme(bad).ok, false);
  const bad2 = { id:'x-tema', name:'X', version:'1.0.0', mode:'dark', tokens:{ '--vl-bg':'url(javascript:alert(1))' } };
  assert.equal(validateTheme(bad2).ok, false);
});
