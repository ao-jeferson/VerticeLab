import { test } from 'node:test';
import assert from 'node:assert/strict';
import { newUserPasswordOk } from './password-policy.js';

test('senha de usuário novo: 12+, letra e número', () => {
  assert.equal(newUserPasswordOk('curta1'), false);
  assert.equal(newUserPasswordOk('so-letras-aqui'), false);
  assert.equal(newUserPasswordOk('123456789012'), false);
  assert.equal(newUserPasswordOk('casa-azul-2027'), true);
  assert.equal(newUserPasswordOk(''), false);
  assert.equal(newUserPasswordOk(null), false);
});
