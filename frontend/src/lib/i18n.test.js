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

test('loja e início traduzidos: sem português fixo nas telas do lote 4 (regressão i18n)', async () => {
  const { readFileSync, readdirSync } = await import('node:fs');
  const { join } = await import('node:path');
  const { fileURLToPath } = await import('node:url');
  const src = fileURLToPath(new URL('..', import.meta.url));
  const read = (p) => readFileSync(join(src, p), 'utf8');
  const files = [
    'template/views/StoreView.svelte', 'template/views/HomeView.svelte',
    'components/InstallAdvanced.svelte', 'components/InstallRows.svelte', 'components/AddressCheck.svelte',
    'components/DataWarning.svelte', 'components/AppSuggestions.svelte', 'components/ComposeCheck.svelte',
    'components/ComposeDiff.svelte', 'components/CloudflareAddress.svelte', 'components/CloudflareToken.svelte',
    'components/HomeCanvas.svelte', 'components/HomeIntegrations.svelte', 'components/PageSize.svelte',
    'lib/stack-install.js', 'lib/home-boards.js', 'lib/home-layout.js', 'lib/weather.js',
    ...readdirSync(join(src, 'components/widgets')).filter((f) => f.endsWith('.svelte')).map((f) => `components/widgets/${f}`),
  ];
  const text = files.map(read).join('\n');
  // Toda chave st.*/hm.* usada nas telas existe nos três dicionários.
  for (const m of text.matchAll(/['"`](st\.[a-zA-Z0-9_.]+|hm\.[a-zA-Z0-9_.]+)['"`]/g)) {
    for (const lang of ['pt-BR', 'en', 'es']) assert.ok(DICT[lang][m[1]], `${m[1]} falta em ${lang}`);
  }
  // Datas e números seguem o idioma da conta, não pt-BR nem o navegador.
  assert.doesNotMatch(text, /toLocale\w*\(\s*('pt-BR'|\[\])/);
  for (const fixed of ['indisponível agora', 'Parou em', 'Stack pronta', 'seu domínio', 'Sem descrição no catálogo',
    'Este app precisa de', 'Parece já estar instalado', 'Login próprio do app', 'Volume de instalação',
    'Pastas de dados no container', 'Incluir variável', 'Revisar instalação', 'Usar estes valores', 'Validar YAML',
    'Ordenar por', 'Filtrar por categoria', 'Portas adicionais', 'Limite de memória', 'Prioridade de CPU',
    'Comando do container', 'Acesso ao servidor', 'Pastas do servidor', 'Só a proxy', 'Rede do servidor',
    'Permissões do sistema', 'Modo privilegiado', 'Remover linha', 'Testando o endereço', 'Testar de novo',
    'podem ser perdidos', 'Sugestões para instalar', 'Escolhendo sugestões', 'O arquivo tem erros', 'Ir para a linha',
    'Imagem não encontrada', 'Confira antes de publicar', 'Arquivo válido', 'Nenhuma diferença em relação',
    'Criando o endereço na Cloudflare', 'Lendo a Cloudflare', 'Entendi, pode trocar', 'Ler de novo',
    'Crie um token em', 'Salvar token', 'Quadros, widgets e apps', 'Estado do servidor', 'Docker indisponível:',
    'Nenhum disco encontrado', 'para quadro', 'Integrações · uma vez', 'Descoberto:', 'não configurada',
    'Testar antes de salvar', 'Guardado no servidor', 'Você chegou ao limite', 'Nome do widget', 'Nome (opcional)',
    'Criar widget do Trello', 'Adicionar feed', 'Adicionar servidor', 'Adicionar calendário', 'Adicionar link',
    'Adicionar imagem', 'Adicionar projeto', 'Escolha um container', 'No seu Início', 'Largura total de',
    'O texto desta nota', 'Apagar a nota', 'Nenhum widget ainda', 'Nenhum alerta recente', 'Lendo os alertas',
    'Nenhum evento próximo', 'Nome da cidade', 'Nenhuma cidade encontrada', 'Nenhuma notícia no feed',
    'pré-lançamento', 'Imagem do Início', 'Consultando o servidor', 'Bloco de notas', 'Título da nota',
    'Escreva aqui', 'Manter a minha', 'Hora de focar', 'Hora da pausa', 'Não foi possível gerar este QR',
    'Data da cotação', 'Lendo as cotações', 'Não encontrado', 'Nenhuma tarefa ainda', 'Nova tarefa',
    'Nenhum cartão nesta lista', 'Nenhum monitor na página', 'Nenhuma tarefa aberta', 'Sensação de',
    'de chance de chuva', 'Lendo a previsão', 'Dados do tempo:', 'Céu limpo', 'Poucas nuvens', 'Sem descrição',
    'Não foi possível ler o layout', 'Não foi possível salvar a ordem', 'precisa de variáveis obrigatórias',
    'o compose não passou']) {
    assert.ok(!text.includes(fixed), `texto fixo em português no lote 4: ${fixed}`);
  }
  assert.equal(DICT.en['st.adv.title'], 'Advanced options');
  assert.equal(DICT.es['st.adv.title'], 'Opciones avanzadas');
  assert.equal(DICT.en['hm.wd.onHome'], 'On your Home');
  assert.equal(DICT.es['hm.sky.clear'], 'Cielo despejado');
  assert.equal(DICT['pt-BR']['hm.w.pomodoro.focus'], 'Foco');
});
