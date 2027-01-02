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

test('lote 5: arquivos, historico, setup, aparencia, recuperar/PWA e backup sem portugues fixo (regressao i18n)', async () => {
  const { readFileSync } = await import('node:fs');
  const { join } = await import('node:path');
  const { fileURLToPath } = await import('node:url');
  const src = fileURLToPath(new URL('..', import.meta.url));
  const read = (p) => readFileSync(join(src, p), 'utf8');
  const files = [
    'template/views/FilesView.svelte', 'components/files/FileEditor.svelte',
    'components/files/FolderRoots.svelte', 'components/files/ItemPanel.svelte',
    'components/files/NewItem.svelte', 'components/files/SharesPanel.svelte',
    'components/files/UploadDialog.svelte', 'lib/files.js',
    'template/views/HistoryView.svelte', 'components/history/ActivityLog.svelte',
    'components/history/AlertLog.svelte', 'components/history/AppsUsage.svelte',
    'components/history/HostCharts.svelte', 'components/history/RangeToggle.svelte',
    'components/history/TimeChart.svelte', 'lib/metrics.js', 'lib/charts.js',
    'components/SetupWizard.svelte', 'components/SetupProblem.svelte',
    'lib/tunnel.js', 'lib/optional-tools.js',
    'template/views/AppearanceView.svelte', 'template/store.js',
    'template/views/RecoverView.svelte', 'template/views/MoreView.svelte',
    'components/PwaBanners.svelte', 'lib/backup.js',
  ];
  const all = files.map(read).join('\n');
  for (const fixed of ['Pastas liberadas</button>', 'Novo arquivo</button>', 'Buscar nesta pasta',
    'Apagar escolhidos', 'Pasta vazia', 'Conteúdo de ${', 'Há alterações não salvas',
    'Digite um nome', 'somente leitura', 'Já existe nesta pasta', 'Enviar arquivos',
    'Uso do servidor', 'Mostrar mais antigas', 'Consumo por app', 'Lendo as métricas',
    'Ver em tabela', 'Ainda não há leituras', 'Não foi possível abrir o assistente',
    'Salvar repositório', 'Ferramentas integradas (opcionais)', 'Conectando à Cloudflare',
    'Aparência e papel de parede', 'Pré-visualização do painel', 'Suas imagens',
    'Efeitos visuais', 'Leitura garantida', 'Recuperar senha', 'Enviar código',
    'conta e sessão', 'Sem conexão com o painel', 'Instale o VerticeLab',
    'Sem agenda', 'Nunca feito', 'tamanho não calculado', 'apps com backup',
    "'pt-BR'", 'label: \'Nome\'', 'label: \'Sem agenda\'']) {
    assert.ok(!all.includes(fixed), `texto fixo em portugues no lote 5: ${fixed}`);
  }
  // Chaves do lote existem nos tres idiomas e o ingles nao repete o portugues nas principais.
  for (const prefix of ['fl.', 'hi.', 'su.', 'ap2.', 'rc.', 'bk.']) {
    const keys = Object.keys(DICT['pt-BR']).filter((k) => k.startsWith(prefix));
    assert.ok(keys.length >= 10, `${prefix} com poucas chaves`);
    for (const k of keys) assert.ok(DICT.en[k] && DICT.es[k], `${k} falta em en/es`);
  }
  assert.equal(DICT.en['fl.newFolder'], 'New folder');
  assert.equal(DICT.en['hi.title'], 'History');
  assert.equal(DICT.es['rc.title'], 'Recuperar contraseña');
  assert.equal(DICT.en['bk.never'], 'Never done');
  // Datas/numeros fora de mobile/widgets seguem o idioma da conta.
  for (const p of ['lib/format.js', 'lib/versions.js', 'lib/sort.js', 'lib/release-notes.js',
    'template/views/HomeView.svelte', 'template/views/OverviewView.svelte',
    'template/views/settings/DiskUsageModule.svelte', 'template/views/settings/ServersModule.svelte']) {
    assert.ok(!read(p).includes("'pt-BR'"), `${p}: pt-BR fixo voltou`);
  }
});
