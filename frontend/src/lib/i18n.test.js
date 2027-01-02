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

test('configurações traduzidas: módulos de Settings sem português fixo (regressão i18n lote 2)', async () => {
  const { readFileSync, readdirSync } = await import('node:fs');
  const { join } = await import('node:path');
  const { fileURLToPath } = await import('node:url');
  const src = fileURLToPath(new URL('..', import.meta.url));
  const read = (p) => readFileSync(join(src, p), 'utf8');
  const settingsFiles = readdirSync(join(src, 'template/views/settings'))
    .filter((f) => f.endsWith('.svelte'))
    .map((f) => `template/views/settings/${f}`);
  const files = [...settingsFiles, 'template/views/SettingsView.svelte',
    'lib/backup.js', 'lib/batch-updates.js', 'lib/optional-tools.js'];
  const all = files.map(read).join('\n');
  // Toda chave cfg. usada existe nos três dicionários, e há chaves de sobra do lote.
  const used = new Set([...all.matchAll(/'(cfg\.[a-zA-Z0-9_.]+)'/g)].map((m) => m[1]));
  assert.ok(used.size >= 250, `poucas chaves cfg. usadas: ${used.size}`);
  for (const key of used) {
    for (const lang of ['pt-BR', 'en', 'es']) assert.ok(DICT[lang][key], `${key} falta em ${lang}`);
  }
  const cfgKeys = Object.keys(DICT['pt-BR']).filter((k) => k.startsWith('cfg.'));
  assert.ok(cfgKeys.length >= 300, `poucas chaves cfg. no dicionário: ${cfgKeys.length}`);
  // Placeholders {nome} iguais nos três idiomas: troca não pode sumir na tradução.
  const placeholders = (text) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
  for (const key of cfgKeys) {
    assert.deepEqual(placeholders(DICT.en[key]), placeholders(DICT['pt-BR'][key]), `${key}: placeholders en`);
    assert.deepEqual(placeholders(DICT.es[key]), placeholders(DICT['pt-BR'][key]), `${key}: placeholders es`);
  }
  // Textos fixos em português que saíram dos módulos não voltam.
  for (const fixed of [
    'Ações que interrompem o servidor', 'Iniciando a atualização', 'Salvar nome e fuso',
    'pacotes podem ser atualizados', 'Buscar atualizações', 'Atualizando o VerticeLab',
    'Serviços e logs do sistema', 'Não foi possível ler os serviços', 'Todo o sistema',
    'Só erros', 'Reiniciar serviço', 'O que ocupa o disco', 'Partições', 'Dados de cada app',
    'Maiores arquivos', 'Somar por app', 'Pasta de destino no servidor', 'Cópia externa (opcional)',
    'Medindo o destino', 'sem backup ainda', 'Apps na cópia', 'Buscar app na cópia',
    'Pastas dos apps e discos', 'Metadados em /srv/stacks', 'Unificar discos', 'Mover agora',
    'Esperar antes de avisar', 'Salvar regras', 'Carregando apps', 'criada pelo painel',
    'Senha para ver', 'Sugestões de ajuste', 'Apagar em definitivo', 'Conferência de arquivos',
    'Gravável por qualquer usuário', 'Ver os maiores', 'Sobras de imagens antigas',
    'Tamanho dos logs', 'Logs por container', 'Restos de apps removidos', 'Pastas sem app',
    'Nenhum resto encontrado', 'Notas de versão', 'Próxima versão', 'Unir volumes',
    'Uniões existentes', 'Conferir plano', 'Variáveis avançadas do servidor', 'Buscar variável',
    'Ajustes comuns', 'Container e endereço', 'Endereço publicado', 'Buscar app ou serviço',
    'Criar grupo', 'Canal ${', 'Token de acesso', 'Ativar push neste navegador',
    'entraram na fila', 'Aceito perder esses dados', 'Mostrar no painel', 'Lendo as ferramentas',
    'Instalar marcadas', 'Bloco de notas', 'Contagem regressiva', 'Chave privada (OpenSSH)',
    'Guardar chave', 'Ler e mostrar', 'Dados a copiar antes', 'Lendo as rotas do painel',
    'Velocidade do cabo', 'IP repetido', 'Diagrama com', 'a outro aparelho',
    'Sem agenda', 'Todo domingo', 'Nunca feito', 'tamanho não calculado',
    'Nenhum app marcado', 'sem integração', 'Listas e tarefas para você',
  ]) {
    assert.ok(!all.includes(fixed), `texto fixo em português em Configurações: ${fixed}`);
  }
  // Data/número seguem o idioma da conta, não pt-BR fixo (newLang padrão é valor, não formato).
  assert.ok(!all.includes("toLocaleString('pt-BR'"), 'toLocaleString pt-BR fixo voltou');
  assert.ok(!all.includes("toLocaleDateString('pt-BR'"), 'toLocaleDateString pt-BR fixo voltou');
  assert.equal(DICT.en['cfg.sys.title'], 'System services and logs');
  assert.equal(DICT.es['cfg.disk.title'], 'Qué ocupa el disco');
  assert.equal(DICT['pt-BR']['cfg.backup.freq.weekly'], 'Todo domingo');
});
