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

test('shell traduzido: navegação, busca e notificações sem português fixo (regressão i18n)', async () => {
  const { readFileSync } = await import('node:fs');
  const { join } = await import('node:path');
  const { fileURLToPath } = await import('node:url');
  const src = fileURLToPath(new URL('..', import.meta.url));
  const read = (p) => readFileSync(join(src, p), 'utf8');
  // Toda labelKey/titleKey do shell existe nos três dicionários.
  for (const file of ['template/nav.js', 'template/settings-sections.js']) {
    for (const m of read(file).matchAll(/(?:labelKey|titleKey): '([^']+)'/g)) {
      for (const lang of ['pt-BR', 'en', 'es']) assert.ok(DICT[lang][m[1]], `${file}: ${m[1]} falta em ${lang}`);
    }
    assert.doesNotMatch(read(file), /(?:label|title): '[A-ZÀ-Ú]/, `${file}: rótulo fixo voltou`);
  }
  assert.equal(DICT.en['nav.store'], 'Store');
  assert.equal(DICT.en['nav.containers'], 'Containers');
  assert.equal(DICT.en['state.running'], 'Running');
  assert.equal(DICT.en['action.restart'], 'Restart');
  assert.equal(DICT['pt-BR']['nav.store'], 'Loja');
  // Texto visível do shell passa pelo $t, não fica em português no inglês/espanhol.
  const shell = [
    'template/components/Topbar.svelte', 'template/components/Sidebar.svelte',
    'components/SearchDialog.svelte', 'template/components/NotificationsPanel.svelte',
    'template/components/AlertBanner.svelte', 'template/components/NotificationList.svelte',
    'template/components/HomeWidgets.svelte',
  ].map(read).join('\n');
  for (const fixed of ['Buscar host, serviço', 'Notificações</strong>', '>Ignorar tudo', 'Nenhuma notificação',
    'Remover do Início', 'alertas ativos exigem', 'Nada encontrado para', 'Excluir ${']) {
    assert.ok(!shell.includes(fixed), `texto fixo em português no shell: ${fixed}`);
  }
});
