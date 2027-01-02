// Os três dicionários têm as mesmas chaves: uma tradução que falta aparece como chave crua na tela.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DEFAULT_LOCALE, DICT, locale } from './i18n.js';
import { get } from 'svelte/store';

test('pt-BR, en e es têm as mesmas chaves', () => {
  const base = Object.keys(DICT['pt-BR']).sort();
  assert.deepEqual(Object.keys(DICT.en).sort(), base);
  assert.deepEqual(Object.keys(DICT.es).sort(), base);
});

test('idioma padrão é pt-BR (regressão: não volta para inglês)', () => {
  assert.equal(DEFAULT_LOCALE, 'pt-BR');
  // Sem escolha salva neste ambiente, a store nasce em pt-BR.
  assert.equal(get(locale), 'pt-BR');
  assert.equal(DICT['pt-BR']['mobile.topUsage'], 'Maior consumo agora');
  assert.ok(DICT.en['mobile.topUsage']);
  assert.ok(DICT.es['mobile.topUsage']);
});

test("grupos de Configurações e senha traduzidos (regressão: menu em espanhol sem português)", () => {
  assert.equal(DICT.es["settings.group.aparencia"], "Apariencia");
  assert.equal(DICT.es["settings.group.hosts-rede"], "Hosts y red");
  assert.equal(DICT.es["settings.group.seguranca"], "Seguridad");
  assert.equal(DICT.es["password.change"], "Cambiar contraseña");
  assert.ok(DICT["pt-BR"]["totp.qrAlt"] && DICT.en["totp.qrAlt"] && DICT.es["totp.qrAlt"]);
});
