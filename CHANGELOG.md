# Changelog

## Não lançado

## v4.23.0 — 02/01/2027

Tradução das telas internas do painel em português, inglês e espanhol,
segundo fator com QR code, Telegram e ntfy melhores e conexões de IA
listadas no menu IA.

### Novidades
- **Painel traduzido por dentro (PT/EN/ES):** navegação do shell (topo,
  lateral, módulos e conta), busca Ctrl+K, notificações e banner de alertas,
  Visão Geral e Operação, detalhe do app, Configurações inteiras, Apps, Loja
  e Início, Arquivos, histórico, setup, aparência, recuperar senha/PWA e
  backup. Datas e horas seguem o idioma da conta. Textos crus vindos da API,
  do backend ou do catálogo continuam como vêm — a tradução cobre a
  interface, não o conteúdo que cada serviço devolve.
- **Segundo fator com QR code:** o QR do endereço otpauth é gerado no
  próprio navegador (o segredo não sai do aparelho), com fundo branco e
  margem de leitura. Chave manual e link de configuração ficam recolhidos,
  fora da tela e de capturas.
- **Telegram e ntfy melhores:** Telegram com tópico, envio silencioso e erro
  legível; ntfy com prioridade, link e erro detalhado — nos backends Python
  e Rust, em paridade.
- **Conexões de IA na tela:** o menu IA lista as conexões configuradas, além
  do estado do gateway e do teste de conexão.

### Antes de atualizar
- Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.
- Confira a tradução no seu idioma no painel real após atualizar; se algum
  texto da interface continuar em português no inglês/espanhol, é defeito —
  textos de API/backend/catálogo são esperados como vêm.

## v4.22.0 — 01/01/2027

Layout opcional "Módulos" mantendo o atual, tema claro de primeira classe,
menu IA próprio, pin e grupos de apps e a logo nova do VerticeLab.

### Novidades
- **Layout opcional Módulos:** em Aparência > Layout do painel, escolha
  **Atual** (padrão, como hoje) ou **Módulos** — opções principais no topo
  (Home, Visão Geral, Hosts, Apps, Loja, Arquivos, Sistema) com glyphicon à
  esquerda do rótulo e a barra lateral trocando com o módulo aberto: clicou
  Hosts no topo, a lateral mostra as opções do host. A escolha fica neste
  navegador e nada muda para quem não trocar.
- **Tema claro de primeira classe:** tokens próprios de estado com contraste
  no claro, borda visível, superfície sólida e seletor nativo herdando o
  esquema de cor. Radius com teto de 10px em todo o painel.
- **Menu IA próprio:** item IA na lateral e seção própria em Configurações,
  com estado do gateway do Hades, teste de conexão e apelidos
  rapido/geral/codigo.
- **Pin e grupos de apps:** fixe apps no topo e organize em grupos pelo menu
  do app, com nome e cor, salvos na conta.
- **Logo VerticeLab:** V ciano e romã com nós nos vértices, "um produto
  Hades Tech", no painel, no login, no PWA e nos READMEs.

### Antes de atualizar
- Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.
- O layout novo é opcional: sem trocar em Aparência, o painel continua
  exatamente como estava.

## v4.21.0 — 01/01/2027

Login único (SSO) com Authelia ponta a ponta: tela em Configurações, plano
com diff mascarado, Authelia nascendo em `auth.<domínio>` criando o
middleware, e o hash das contas gerado no login local.

### Novidades
- **Tela do SSO:** Configurações › Segurança › Login único (SSO) mostra o
  estado (sem domínio, Authelia desligado, pronto, ligado), o próximo passo
  e o plano do que muda, com segredos e hashes mascarados. Aplicar pede
  confirmação e não liga o SSO sozinho.
- **Authelia pela Loja:** ao publicar com domínio, nasce em
  `auth.<domínio>`, na rede `proxy`, com a configuração gerada montada em
  `/etc/authelia` e criando o middleware `authelia@docker` que protege os
  apps. Sem domínio, nada é forçado.
- **Hash das contas:** cada conta ganha o hash no formato do Authelia no
  login local, na criação e na troca de senha; a senha em texto nunca é
  guardada. Pelo IP local, a senha local continua valendo sempre.
- Guia completo em `docs/sso-authelia.md`, incluindo a volta atrás
  (`VERTICELAB_SSO=0`).

### Antes de atualizar
- Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.
- Para ligar: domínio real, entrar uma vez com a senha local, aplicar o
  plano na tela do SSO, instalar/reiniciar o Authelia e conferir o login
  em `auth.<domínio>`; só então `VERTICELAB_SSO=1` no `infra/.env`.
- Prova com domínio real só no servidor: confira o login do Authelia antes
  de ligar o SSO do painel. O IP local é a saída se algo travar.

## v4.20.0 — 01/01/2027

IA na instalação e banco obrigatório: o bloco de integração com IA entra no formulário da Loja e no detalhe do app, e Nextcloud/Paperless-ngx sobem com o banco que exigem.

### Novidades

- **IA na instalação e no detalhe do app:** apps homologados com integração
  OpenAI-compatível ganham o bloco "Integração com IA" no formulário da Loja e
  na aba Configuração do app instalado (ligar/desligar, modelo rapido/geral/
  codigo, endereço do ai-gateway e chave como segredo no Komodo). O metadado
  fica no catálogo (campo `ai`, ver `docs/catalogo-ia-e-banco.md`) e o estado
  salvo nas etiquetas do compose publicado.
- **Banco obrigatório do Nextcloud e do Paperless-ngx:** o catálogo marca
  `defaults.with_postgres`/`with_redis`; a instalação inclui PostgreSQL (e
  Redis no Paperless) na rede interna, com healthcheck, `depends_on` saudável
  e as variáveis do banco já apontando para o serviço. Sem isso o Nextcloud
  tentava PostgreSQL em localhost e o instalador falhava. Variável de banco
  apontando para localhost passa a ser recusada na conferência.
### Antes de atualizar
- Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.
- A chave de cada app precisa estar cadastrada no ai-gateway; o painel guarda a chave como segredo no Komodo.

## v4.19.0 — 01/01/2027

Menu de contexto próprio: o botão direito em todo o painel abre o menu do
VerticeLab, nunca o do sistema operacional, com opções coerentes com onde o
clique caiu.

### Novidades
- **Por contexto:** campo editável (recortar, copiar, colar, selecionar
  tudo — desabilitado quando não cabe), link (abrir, nova aba, copiar
  endereço), imagem (abrir, copiar endereço, salvar), texto selecionado
  (copiar), terminal (copiar/colar) e página (voltar, avançar, recarregar,
  copiar endereço, buscar no painel e aparência).
- Menus específicos existentes (app no Início, widget) continuam vencendo.
- Teclado (setas, Home/End, Escape), vidro do tema, animação discreta com
  `prefers-reduced-motion`, pt-BR/en/es.

### Antes de atualizar
- Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.
- Colar depende da permissão de leitura da área de transferência do
  navegador; negada, falha sem quebrar.

## v4.18.0 — 01/01/2027

Home v4 aprovada: quadros estilo Homarr separados da Visão Geral, widgets e
apps lado a lado, integrações com login uma vez e segredo só no servidor,
busca universal e layout mobile próprio. [VL-102 a VL-107]

### Novidades
- **Quadros:** Casa, Mídia, Monitoramento e Jogos por padrão, criar quadro
  novo, mover app/widget entre quadros no Editar; ordem, largura, pastas,
  arrastar e redimensionar mantidos e salvos na conta.
- **Integrações:** Jellyfin, Sonarr, Radarr, qBittorrent, Home Assistant,
  Pi-hole/AdGuard, Uptime Kuma, Immich e Calendário/RSS — endereço, usuário,
  parâmetros e segredo por integração, teste antes de salvar, segredo nunca
  devolvido à tela. Descoberta sugere integrar app instalado reconhecido.
- **Busca universal (Ctrl+K)** alcança quadros/integrações; Home vira aba
  própria no desktop e primeira aba no celular, Visão Geral continua separada.
- Vidro/transparência e animações discretas conforme configuração,
  `prefers-reduced-motion` respeitado. Backend novo só em Rust, Swagger
  bilíngue inglês/português.

### Antes de atualizar
- Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.
- Capturas com dados simulados limpos sobre a tela real; prova final é o
  uso no painel real depois de atualizar.

## v4.17.0 — 31/12/2026

Hosts de verdade no painel: um segundo host (ex.: Orfeu) entra pelo agente
Komodo Periphery só pela tailnet, com a quantidade de hosts versionada no
GitOps e licença gratuita até 3 hosts. [VL-96 a VL-101]

### Novidades
- **[H1] Host remoto pela tailnet:** cadastro só com nome e endereço da
  tailnet (100.64.0.0/10 ou nome `.ts.net`), com prévia do diff antes de
  confirmar. A tela nova **Configurações > Hosts e terminal** mostra estado,
  apps, contêineres, CPU/RAM e versão e saúde do agente Periphery de cada
  host; sem leitura, o campo fica vazio, nunca inventado. A passkey do
  agente fica só no host dele. No host remoto, o agente sobe pelo compose
  de `infra/periphery/`, com a porta 8120 só no IP da tailnet.
- **[H2] Atualização do agente com volta automática:** "Atualizar agente"
  pede a senha do painel e roda comando fixo por SSH na tailnet; só o
  contêiner do Periphery é recriado, a saúde é conferida no host e ele
  volta sozinho para a versão anterior se não responder. O resultado fica
  registrado junto do host.
- **[H3] Quantidade de hosts versionada (GitOps):**
  `verticelab/hosts.json` no repositório de apps guarda quantidade,
  identidade não secreta dos hosts, plano e limite, sem segredo. Cadastro e
  licença mostram o diff antes de aplicar; reconstruir o painel preserva o
  cadastro.
- **[H4] Licença de hosts:** gratuito até 3 hosts (contando o principal),
  pago acima com limite configurável (vazio é sem limite). Quem já está
  acima do limite continua usando tudo; só cadastro novo fica bloqueado.
  Ainda não há cobrança integrada: o plano registrado é o declarado pelo
  administrador.
- **Menus agrupados:** hosts, terminal SSH e rede/domínio ficam perto —
  grupo "Hosts e rede" no menu lateral e nas Configurações, e atalho no
  Mais do celular v3 (layout aprovado preservado). Animações discretas no
  celular e no computador, desligadas com `prefers-reduced-motion`; o
  vidro continua obedecendo à transparência configurada.
- **Backend novo só em Rust** (`/api/hosts*`), com Swagger bilíngue
  inglês/português e textos da tela em pt-BR, inglês e espanhol.

### Antes de atualizar
- Atualize pela tela Configurações > Servidor, como nas versões anteriores,
  e baixe a nova versão no host principal (Agamemnon).
- Para ligar o segundo host: no host remoto, siga `docs/HOSTS.md`
  (Tailscale na mesma tailnet, compose de `infra/periphery/` com a passkey
  só lá); depois cadastre nome e endereço da tailnet no painel.
- Limite conhecido: a prova com o Orfeu real (agente respondendo, update e
  volta) ainda depende de baixar esta versão no Agamemnon e subir o agente
  no Orfeu; as capturas desta versão usam dados simulados limpos sobre a
  tela real.

## v4.16.0 — 31/12/2026

Mobile v3 aprovado pelo dono: o celular ganha telas próprias compactas,
no lugar das telas do computador empilhadas.

### Novidades
- **Visão compacta:** resumo do host (CPU, memória, disco, temperatura e
  gráfico de 24 h), favoritos com ícone real editáveis neste aparelho e
  maior consumo agora, tudo de API real.
- **Apps em lista densa agrupada** (Rodando/Paradas/Acessórios/Escondidos)
  como padrão, com busca, filtro segmentado, CPU/memória por app e grade
  compacta alternável com preferência salva.
- **Loja com catálogo cedo:** busca, chips de categoria, filtros de
  ordenação e grade compacta (lista alternável salva); instalar abre o
  fluxo real de instalação.
- **Operação sem duplicar a Visão:** números completos do host,
  contêineres por CPU, alertas e ações do host.
- **Mais agrupado:** conta, Painel, Sistema e Este aparelho.
- **Navegação inferior compacta** com safe-area, alvos de toque de pelo
  menos 40 px, tema escuro sólido, romã só em ação/seleção e verde só
  operacional.
- **Português (Brasil) é o idioma padrão** da interface (antes era
  inglês), com as strings do mobile em chaves pt-BR/en/es e teste de
  regressão.

### Antes de atualizar
- Atualize pela tela Configurações > Servidor, como nas versões anteriores.
- Confira as cinco abas no celular e baixe a nova versão no Agamemnon.

## v4.15.1 — 31/12/2026

Release agrupada das correções notadas no uso diário ([C14]–[C17]).

### Correções
- **[C14] Transparência/vidro obedecendo:** o shell opaco cobria o papel de
  parede e o vidro não aparecia; shell transparente, desfoque no papel de
  parede e slider de Transparência no sentido certo (5–65%, padrão quase
  sólido).
- **[C15] Containers acessórios fora da lista principal:** banco/cache/fila
  de outro app classificado por evidência, nunca escondendo quem tem domínio
  próprio; chip "Acessórios (N)" revela, selo "Acessório de X", diagnóstico
  e alertas intactos.
- **[C16] Esconder containers manualmente:** esconder/mostrar em Apps e na
  Operação, persistido, chip "Escondidos (N)", desfazer imediato e busca
  revelando.
- **[C17] Collapse e expandir nas listas longas** de todo o sistema:
  Operação, Apps, GitOps, Loja, Arquivos, Visão Geral, Configurações,
  Histórico e notificações, com contador, estado lembrado, busca reabrindo
  e alerta forçando aberta.

### Antes de atualizar
- Atualize pela tela Configurações > Servidor, como nas versões anteriores.
- Confira o vidro e os chips de acessórios/escondidos no painel real.

## v4.15.0 — 30/12/2026

Release agrupada das correções e melhorias notadas no uso diário
([C5]–[C13]).

### Novidades
- **[C8] Explorador de arquivos completo:** todas as unidades reais,
  renomear com confirmação, detalhes ricos com SHA-256 sob demanda, volumes
  e mounts do Docker só para administrador, Samba gerenciado só na rede
  local e disco WebDAV autenticado e revogável na URL do domínio.
- **[C6] Configurações do app instalado (PWA)** e preferência de como abrir
  container/app: automático, painel, nova aba, navegador do sistema ou
  perguntar.
- **[C13] Apps, Loja, Arquivos e Operação visíveis** de novo na navegação
  do desktop, com cards completos.
- **[C10] Descrição do que o app faz** no detalhe e ícones nos contêineres.
- **[C12] Collapse e expandir** nas seções longas, estado lembrado.

### Correções
- **[C5] Limpar o log apresentado** sem apagar o log do container.
- **[C7] Diagnóstico do container** com evidência, fonte, ações por risco e
  re-diagnóstico antes/depois.
- **[C9] Banner de alerta some em 10 segundos** e só volta com novidade.
- **[C11] Portas em escuta identificadas em lista**, sem dono inventado.

### Antes de atualizar
- Atualize pela tela Configurações > Servidor, como nas versões anteriores.
- Samba e WebDAV pedem prova na sua rede; Samba fica só na rede local.

## v4.14.0 — 30/12/2026

Correções e melhorias notadas no uso diário: copiar log, notificações,
Apps em cards e PWA instalável.

### Novidades
- **Apps em cards estilo Átrio:** grade de cards limpos como padrão, com
  alternância Cards/Lista lembrada e controles de grupo e ordem só no modo
  Organizar.
- **PWA instalável pelo navegador:** manifest e ícones completos, service
  worker com shell offline honesto sem cachear a API, safe-area e convite
  de instalação que some depois de instalada.

### Correções
- **Copiar log no detalhe do container:** o botão copia no gesto do clique,
  com retorno “Copiado” e plano B sem clipboard API. Antes a busca do log
  antes da cópia fazia o navegador bloquear a área de transferência.
- **Notificações agrupadas:** repetição do mesmo assunto vira um grupo com
  contagem, detalhe com estado atual e atalho direto para onde resolver.

### Antes de atualizar
- Atualize pela tela Configurações > Servidor, como nas versões anteriores.
- Depois de atualizar, confira no painel real: copiar log, notificações,
  cards de Apps e instalação como app.

## v4.13.1 — 30/12/2026

Correção de paridade da etapa 1 do Rust: as leituras liberadas voltam com os
dados reais do host.

### Correções
- **Mounts do serviço Rust:** o container do backend Rust agora monta o socket
  do Docker e `/host/proc` como o Python. Sem isso, containers, SMART e
  volumes respondidos pelo Rust voltavam vazios.
- **`DOMAIN` vazio continua vazio:** o Rust não inventa domínio quando a
  variável não está definida, igual ao Python.
- **Paridade provada no CI:** o harness de paridade HTTP roda a cada PR no
  workflow do backend Rust, comparando Python direto contra Rust na frente,
  rota a rota, e provando o Swagger bilíngue protegido em `/api/docs`.

### Antes de atualizar
- Atualize pela tela Configurações > Servidor, como nas versões anteriores.
- Quem já está na v4.13.0 deve atualizar: é esta correção que faz containers,
  SMART e volumes pelo Rust voltarem com dados.

## v4.13.0 — 30/12/2026

Migração para Rust, etapa 1: paridade HTTP provada no CI, Swagger protegido em
inglês e português e mais três leituras respondidas pelo Rust.

### Novidades
- **Swagger da API em `/api/docs`**, atrás da sessão de administrador, com o
  esquema em `/api/openapi.json`. Cada operação tem descrição em inglês e
  português e diz qual backend responde hoje. Os endereços públicos padrão
  (`/docs`, `/redoc`, `/openapi.json`) foram desligados: antes respondiam sem
  login.
- **Referência da API no repositório:** `docs/API.en.md` e `docs/API.pt-BR.md`,
  geradas do contrato por `scripts/gerar-docs-api.py`.
- **Harness de paridade HTTP** (`scripts/paridade-http.py`): compara status e
  JSON inteiro do Python direto contra o Rust na frente, rota a rota, com
  máscara para campo volátil. Roda no CI a cada PR.
- **Leituras liberadas no Rust:** `GET /api/containers`, `GET /api/shortcuts` e
  `GET /api/widgets`, somadas ao catálogo, volumes e SMART já liberados. Só
  entra na lista o que o harness prova igual.
- Regra do dono registrada em `CLAUDE.md` e `AGENTS.md`: PR e merge com CI
  verde sem consultar; release só com autorização dele.

### Antes de atualizar
- Atualize pela tela Configurações > Servidor, como nas versões anteriores.
- Quem usava `/docs` sem login passa a usar `/api/docs` logado como administrador.

### Limitações conhecidas
- O restante da API continua respondido pelo Python; a migração segue rota a
  rota, com o atualizador do painel por último.

## v4.12.0 — 30/12/2026

Configurações arrumadas por intenção: um assunto, um lugar. Nenhuma função foi removida e o layout operacional continua o padrão.

### Novidades
- **Aparência dentro de Configurações:** tema, cor, densidade, papel de parede e widgets do Início moram juntos, sem duplicata.
- **Apps sem linha repetida:** container e endereço publicado do mesmo app viram uma linha só, com busca.
- **Rede e domínio juntos:** Cloudflare e mapa da rede local na mesma seção.
- **Segurança:** usuários, chaves e variáveis avançadas, com segredos separados dos ajustes comuns e um Salvar só para o que mudou.
- **Sistema fatiado:** Servidor, Disco e limpeza e Importar de outro servidor, sem o gavetão Administração.
- **Zona de perigo isolada:** reiniciar, desligar e voltar ao estado inicial no fim, rotulados e com confirmação.

### Correções
- Atualizar apps não mostra mais etiqueta igual, como latest para latest, como versão nova.
- Apps silenciados lista os apps reais para escolher.
- Novo usuário nasce em português; notas de versão não repetem Próxima versão.
- Busca nas listas longas de apps, cópia e variáveis; contagens explicadas na tela.

### Antes de atualizar
- Atualize pela tela Configurações > Servidor, como nas versões anteriores.

### Limitações conhecidas
- Capturas com dados reais do painel do dono ainda são a prova final depois da atualização.

## v4.11.0 — 30/12/2026

Layout operacional denso como padrão do painel. Nada muda nos apps nem nos dados.

### Novidades
- **Visão Geral operacional:** topo com logo, selo HOMELAB, abas, busca ⌘K, sino com contador, estado geral, data/hora e avatar; banner de alertas ativos; barra lateral Principal/Sistema com contadores e cartão do host.
- **Hosts, rede e contêineres:** cartões de host com CPU, RAM, disco, gráficos 24h/7d/30d, temperatura, ventoinha, SMART e carga quando houver leitura; atividade de rede; contêineres por host.
- **Coluna de acompanhamento:** alertas com resolvidos da última semana, implantações recentes e backup e restauração com último, próximo agendado e fila.
- **Celular:** a mesma Visão Geral empilhada, com banner de alertas, busca, sino e abas inferiores.

### Alterações
- **Tema padrão:** escuro, denso e sólido, aplicado uma vez na atualização; depois disso, as escolhas em Aparência continuam valendo.
- **Funções preservadas:** Apps, Loja, Operação e Mais seguem acessíveis, e o Início antigo de apps e widgets fica em Início e widgets.
- **Métricas:** período de 30 dias nas APIs de métricas e resumo de servidores com disco e endereço reais do Komodo quando existirem.

### Antes de atualizar
- Atualize pela tela Configurações > Servidor, como nas versões anteriores. Não precisa de passo manual.
- Confira o layout novo no computador e no celular depois da atualização.

### Limitações conhecidas
- **Vazio honesto:** segundo host, VMs/CTs/vCPU, sensor, SMART, implantação ou backup sem fonte de dados no painel aparecem vazios, sem valor de exemplo.
- **Não conferida no painel real do dono nesta entrega:** a prova final é a conferência visual depois da atualização.

## v4.10.0 — 30/12/2026

### Novidades
- **Authelia (login único, com domínio):** o painel e os apps publicados podem pedir o login do Authelia. Sem domínio, nada muda e segue a senha local.
- **Senha do Authelia:** o hash no formato do Authelia é gravado ao trocar a senha e no primeiro login depois desta versão.
- **Configuração do Authelia:** o VerticeLab monta `configuration.yml` e `users_database.yml`, com segredos gerados uma vez no `infra/.env`.
- **Gravação com confirmação:** a rota de plano mostra o diff, com segredos mascarados. A gravação só roda com `VL_AUTHELIA_APPLY=1` e confirmação. Vem desligada por padrão.

### Alterações
- **Catálogo:** o Authelia sai com versão fixa (`4.39.28`), na rede `proxy`, com o middleware que os apps usam.

### Limites
- Não testado ainda com Authelia real, Traefik e domínio. O login do painel e o do Authelia são duas senhas por enquanto.

## v4.9.5 — 29/12/2026

### Correções
- **Alertas:** repetições do mesmo assunto agrupam com contagem e última ocorrência, no widget do Início e em Operação.
- **Início e celular:** nome de app quebra com hífen elegante, sem partir a palavra no meio.
- **Estado do host:** com alerta aberto, barra lateral, topo e celular mostram âmbar e atenção, sem verde de saudável.

## v4.9.4 — 29/12/2026

### Correções
- **Apps:** abre a lista de apps com busca; o detalhe só abre ao clicar num app.
- **Início:** nome de app inteiro na grade, sem reticências; widgets logo abaixo da faixa de status.
- **Celular:** navegação inferior em pílula de vidro fosco.

### Alterações
- **Licença:** o VerticeLab passa de AGPL-3.0 para MIT.

## v4.9.0 — 29/12/2026

Versão de organização interna e da tela de Servidor. Nada muda na instalação nem nos dados.

### Resumo
- **Servidor:** energia e atualização do VerticeLab em blocos com título e frase de apoio, no mesmo padrão das demais seções.
- **Início:** os atalhos do Início passam a vir do backend em Rust.
- **Barra lateral:** a versão some enquanto o host não responde, em vez de mostrar um valor antigo.
- **Apps:** o diagnóstico de app volta a funcionar (importação que faltava).
- **Widgets:** endereços informados passam por uma busca segura antes de serem usados.

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores. Não precisa de passo manual.
- **Quem está na 4.6.0 ou antes:** siga a instrução da 4.7.1 (atualização pelo terminal, uma vez).
- **Nada muda nos apps nem nos dados.** As rotas internas de `/api/host/*` foram reorganizadas, sem mudança de endereço para quem usa o painel.

### Limitações conhecidas
- **Não conferida numa VM:** esta versão não foi testada de ponta a ponta numa VM.

## v4.8.0 — 29/12/2026

Versão com o Início e a Loja mais completos, drift de apps, ferramentas integradas opcionais e a organização das Configurações por tema. Nada muda na instalação nem nos dados.

### Resumo
- **Início:** widget de tarefas de um projeto do Vikunja; altura salva por conta, com alça e rolagem; reposicionar com toque longo, lixeira e menu do botão direito.
- **Loja:** detalhes e instalação em uma página só; ícones nas stacks; estrela dentro do cartão.
- **Apps:** seção de drift no painel do app com três ações; ícones quadrados e maiores, com opção Discreto; tabela de pastas com ordenação clicável; restos de apps removidos ordenados por tamanho ou nome.
- **Configurações:** menu agrupado por tema; seção de credenciais; ferramentas integradas opcionais; visão geral com o layout do print.
- **Login:** pgAdmin com o e-mail do VerticeLab; Vikunja com conta pela API; o Authelia não bloqueia mais a instalação; o assistente da Loja usa o login do VerticeLab por padrão; o formulário do app publicado mostra o login atual.
- **Catálogo:** Vikunja e OpenTodo registrados como fontes oficiais.
- **Novidades:** Markdown seguro e cores no modal.
- **Portas:** as portas em escuta aparecem junto do container que as usa.
- **Correções:** notas de versão com o texto alinhado ao painel, e notificações com tipo e hora numa linha só (PR #296).

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores. Não precisa de passo manual.
- **Quem está na 4.6.0 ou antes:** siga a instrução da 4.7.1 (atualização pelo terminal, uma vez).
- **Nada muda nos apps nem nos dados.** As rotas internas foram reorganizadas, sem mudança de endereço para quem usa o painel.

### Limitações conhecidas
- **Não conferida numa VM:** a atualização pela tela, a Loja e o drift seguem sem teste de ponta a ponta numa VM.
- **Integrações com serviço real:** Vikunja, cotações e demais integrações foram testadas com API simulada, não com o serviço real.

## v4.7.1 — 29/12/2026

Correção da atualização do painel: a tela não trava mais na troca da versão, e alterações pendentes do GitOps não bloqueiam a atualização.

### Resumo
- **Atualização do painel não trava mais a tela:** ao confirmar, a tela mostra o progresso e só libera quando o painel novo responde. Se a troca falhar, mostra o erro e a volta automática.
- **Alterações pendentes do GitOps não bloqueiam a atualização:** o atualizador salva antes de avançar. A cópia do diff fica em `gitops-pendente/` no volume de dados, e o commit vai para uma branch local `feature/salvar-gitops-<data>`, sem envio. Nada é apagado.

### Antes de atualizar
- **Quem está na 4.7.0 ou depois:** atualize pela tela Configurações > Servidor, como nas versões anteriores.
- **Quem está na 4.6.0:** a trava só some quando o atualizador novo rodar. Atualize pelo terminal uma vez, no servidor: `cd ~/VerticeLab && git stash && git pull && sudo bash install.sh`. Depois disso, as próximas atualizações voltam a sair pela tela.

### Limitações conhecidas
- **Não conferida numa VM:** a troca de container e a volta automática seguem sem teste de ponta a ponta. A verificação automática cobre o salvamento das alterações do GitOps e o build do painel.
- **Administração:** as portas em escuta aparecem em faixas separadas, sem sair da tela no celular (PR #257, nesta versão).

## v4.7.0 — 29/12/2026

Versão candidata. Traz um Início que você organiza (arrastar, largura, cards compactos), widgets novos, uma Loja com mais opções de instalação, atualização de todos os apps de uma vez, idiomas e conexões de IA.

### Resumo

**Início**
- **Arrastar widgets:** o botão Arrastar troca a posição dos widgets com o mouse. A ordem fica salva na conta e vale em todos os aparelhos.
- **Largura dos widgets:** em Organizar, cada widget ocupa a linha inteira ou uma coluna.
- **Cards compactos de apps:** a tela Início mostra os apps em cards menores.
- **Alerta compacto no celular:** mostra o primeiro aviso e conta os demais.

**Widgets**
- **Relógio:** hora, data e dia da semana, no fuso do aparelho.
- **Contagem regressiva:** quantos dias faltam para uma data e hora escolhidas, e depois mostra "Chegou".
- **Feed RSS:** as últimas notícias de um endereço de feed.
- **Trello:** cartões de uma lista.
- **Uptime Kuma:** status dos monitores.
- **Servidor Minecraft:** status do servidor.
- **Calendário (.ics):** próximos eventos de um calendário publicado em formato .ics.

**Loja**
- **Volumes:** escolha onde instalar o app e onde ficam os dados.
- **Socket do Docker:** opção de montar o socket quando o app pedir.
- **Favoritos:** fixe apps e filtre por eles.
- **Cópia com sufixo 2:** instalar de novo cria uma cópia com nome novo, sem sobrescrever a primeira.
- **Stacks integradas:** instale um conjunto de apps de uma vez, com aba de sugestões.
- **Containers agrupados:** os containers de um app aparecem juntos, e os ícones aparecem no Início.

**Apps**
- **Atualizar todos:** atualiza todos os apps de uma vez, com prévia e confirmação.
- **Diagnóstico:** um app que não responde mostra por que, para você agir sem adivinhar.
- **Logs:** copie o log do app ou abra-o em janela própria.

**Servidor**
- **Rede:** diagrama de rede e de dispositivos em Configurações > Rede.
- **Arquivos:** o detalhe de cada pasta mostra os maiores arquivos.

**IA**
- **Conexões com provedores:** teste a conexão, veja os modelos e o estado de cada uma. A checagem roda de tempos em tempos.

**Idiomas**
- **Português (Brasil), inglês e espanhol.** O assistente pergunta o idioma no primeiro passo.

**Segurança**
- **Chaves e credenciais:** módulo em Configuração para ver e gerenciar as chaves e credenciais, sem mostrar segredos em texto aberto.

**Site**
- **Site público:** as fontes do site do VerticeLab entram no repositório, com publicação pelo GitHub Pages.

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores.
- **Idioma:** contas antigas sem idioma salvo continuam em português. Contas novas começam em inglês.
- **Layout do Início:** o layout que você já organizou continua valendo. Arrastar e largura são opcionais.

### Limitações conhecidas
- **Não conferida numa VM:** esta versão foi verificada com a bateria automática de testes (backend e painel) e com o build do painel. A instalação limpa na VM ainda falta.
- **Widget do GitHub:** a última versão de um repositório ainda não entrou nesta versão.
- **Widgets RSS, Minecraft, Uptime Kuma e Calendário:** feitos com testes e CI verdes, sem teste contra serviço real nem na VM. Conferir pelo update do homelab.
- **Comparar variáveis do infra:** ainda não entrou nesta versão.

## Não lançado

## v4.6.0 — 28/12/2026

Versão estável: pausar e configurar apps criados pela loja, histórico do infra/.env com comparação de versões, renomear grupo no Início e o estado da atualização do host.

### Resumo
- **Gerenciamento de containers criados:** ações pausar e retomar no app, além de iniciar, parar e reiniciar. Não mexe em containers da plataforma.
- **Aba YAML (administrador):** lê o docker-compose.yml publicado, confere pelo servidor antes de aplicar e só aplica o que passou.
- **Aba Configuração (administrador):** o mesmo formulário da Loja, aberto com a instalação publicada. Confirmação de dados, acesso e imagem segue a regra da Loja.
- **Histórico do infra/.env:** o seletor De/Para compara duas versões. Segredos aparecem só como alterados, sem valor.
- **Variáveis sem segredo no Git:** cada alteração do infra/.env, e cada volta ou avanço do histórico, grava as variáveis sem segredo em `infra/variaveis.env` no repositório de apps. Chaves com PASSWORD, SECRET, TOKEN, PASSKEY ou API_KEY ficam de fora.
- **Renomear grupo no Início:** em Organizar apps, o lápis ao lado do grupo troca o nome. Enter confirma, Esc cancela. O nome segue o layout salvo na conta.
- **Atualizar host:** Configurações > Servidor mostra se a última instalação de atualizações terminou sem erros ou falhou, e, quando o servidor precisa reiniciar, avisa logo abaixo com o botão para reiniciar.
- **Documentação:** a árvore de pastas do README (pt-BR e inglês) reflete o repositório atual.

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores.
- **Repositório de apps:** a primeira alteração do infra/.env depois da atualização cria `infra/variaveis.env` no Git. Nada de segredo entra nele.

### Limitações conhecidas
- **Não conferida numa VM:** esta versão foi verificada com testes automáticos (backend e painel) e com o navegador, com API simulada.
- **Falha de Git:** se gravar as variáveis falhar, a alteração do infra/.env é mantida e a falha aparece no histórico de atividade.

## v4.5.0 — 28/12/2026

Versão estável com cópia externa dos backups e limpeza do servidor com pré-visualização.

### Resumo
- **Cópia externa dos backups:** em Configurações > Backup, indique uma pasta em outro disco, como `/mnt/usb/verticelab`. Depois de cada backup, o repositório é copiado para lá com `kopia repository sync-to`. Nada é apagado no destino.
- **Limpeza do servidor:** Configurações > Servidor mostra o que pode ser apagado antes de qualquer execução, e pede a senha do administrador para limpar.

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores. Não precisa de passo manual.
- **Cópia externa é opcional.** Sem ela, nada muda no backup.

### Limitações conhecidas
- **Não conferida numa VM:** esta versão não foi testada numa instalação de VM. Ela foi verificada com a bateria automática de testes do PR e com o build do painel.
- **Cópia externa só aceita pasta ou disco montado:** S3 e SFTP ainda não entraram, porque exigem guardar credenciais.
- **Sem checagem de espaço no destino externo:** a cópia externa não confere se o disco tem espaço antes de começar. Se ele encher, a falha aparece como aviso na situação do app, e o backup principal continua salvo.

### Novidades
- **Backup em destino externo** (PR #153): campo "Cópia externa (opcional)" em Configurações > Backup. A cópia só adiciona, nunca apaga. Uma falha dela vira aviso e não desfaz o backup principal.

### Outras mudanças
- **Limpeza do servidor:** Configurações > Servidor mostra o que pode ser apagado (logs do systemd com mais de 7 dias, cache do apt, temporários antigos em /tmp e /var/tmp com mais de 10 dias) antes de qualquer execução. Cada limpeza pede a senha do administrador e é registrada no histórico do host. Volumes, containers e dados de apps não são tocados.

## v4.4.0 — 28/12/2026

Versão estável com grupos e arrasto no Início, layout salvo na conta e porcentagem no download de imagens.

### Resumo
- **Início com grupos:** em Organizar apps, crie grupos com nome e arraste os cards entre eles. O layout do Início fica salvo na conta e vale em todos os aparelhos.
- **Início arrastável:** os cards de apps podem ser reordenados por arrasto ou pelas setas, também pelo teclado.
- **Download de imagem com porcentagem:** a atualização de um app mostra o avanço das camadas baixadas.

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores. Não precisa de passo manual.
- **Layout do Início:** a ordem que estava só no navegador passa para a conta na primeira vez que ela abrir o Início. Nada se perde.

### Limitações conhecidas
- **Não conferida numa VM:** esta versão não foi testada numa instalação de VM. Ela foi verificada com testes automáticos (backend e painel) e com o navegador, com API simulada.
- **Arrastar no celular:** arrastar com o dedo não funciona; use as setas.
- **Renomear grupo:** ainda não tem tela; apagar e criar de novo resolve.
- **Domínio com HTTPS segue experimental**, como nas versões anteriores.

### Novidades
- **Porcentagem no download da imagem** (PR #131): a barra de uma atualização de app mostra o avanço das camadas baixadas.
- **Início arrastável para apps** (PR #129): os cards de apps do Início podem ser reordenados arrastando, ou pelas setas.
- **Grupos no Início** (PR #137): em Organizar apps, crie grupos com nome, arraste cards entre grupos, reordene e apague grupos. Apagar um grupo não apaga os apps.
- **Layout salvo na conta** (PR #137): a ordem e os grupos do Início ficam no servidor, por conta, e valem em todos os aparelhos. A ordem que estava só no navegador passa para a conta na primeira vez.

### Correções
- **Notificações:** o contador do sino volta a zerar com o painel aberto (PR #134).
- **Atualização:** a detecção de clone e a última release estão corretas na tela de atualização (PR #135).
- **Loja:** o placeholder do nome do endereço mostra a rota padrão (PR #136).

## v4.3.0 — 27/12/2026

Funções novas desde a 4.2.0: importação de containers de outro servidor, notificações com tipos e não lidas, barra de andamento nos processos longos, atalhos na Operação e a seção Widgets em Configurações.

### Resumo
- **Importar de outro servidor:** em Configurações > Avançadas, o painel lê os containers de outra máquina por SSH (só leitura) ou pela saída colada de `docker inspect`, mostra um plano sem senhas e publica os apps escolhidos. Senhas vão para o Komodo; dados ficam em `/srv/stacks/<app>`.
- **Notificações:** cada item tem tipo, ícone e cor. O sino mostra a quantidade de não lidas.
- **Barra de andamento:** teste SMART, backup, restauração e atualização de app mostram o progresso.
- **Atalhos na Operação:** cada container tem Detalhes, Configurações e Logs (Logs só para administrador).
- **Widgets em Configurações:** seção para subir, descer, remover e adicionar widgets do Início.

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores. Não precisa de passo manual.
- **Importação:** só administradores acessam. Nada muda nos apps já instalados.
- **Notificações:** o estado de lido fica no navegador. O histórico do servidor não muda.

### Limitações conhecidas
- **Importação não testada em servidor real:** a cópia de dados por SSH foi testada com testes automáticos, não com outra máquina.
- **Barra de andamento:** backup, restauração e atualização mostram só a etapa, sem porcentagem, porque o servidor não informa número.
- **Domínio com HTTPS segue experimental**, como nas versões anteriores.

### Novidades
- **Importar containers de outro servidor** (PR #120): leitura por SSH ou `docker inspect`, plano sem senhas e publicação pelo mesmo caminho da Loja.
- **Notificações com tipos** (PR #124): ícones e cores por tipo, detalhes do item, contador de não lidas.
- **Barra de andamento** (PR #126): componente de progresso, usado no teste SMART, backup, restauração e atualização.
- **Atalhos na Operação** (PR #125): Detalhes, Configurações e Logs em cada container.
- **Seção Widgets em Configurações** (PR #127): escolher e ordenar os widgets do Início.

## v4.2.0 — 27/12/2026

Funções novas desde a 4.1.0: a Cloudflare cria o endereço do app sozinha depois de publicar, e o painel confere o acesso de apps que pedem login. Também tem ajustes de segurança e de login do Komodo e do Traefik.

### Resumo
- **Endereço na Cloudflare automático:** depois de publicar um app com domínio, o painel grava a rota no túnel e o DNS sem clique extra, se não precisar trocar nada atual. Se o DNS ou a rota apontam para outro lugar, pede confirmação, como antes.
- **Apps com login contam como ativos:** um app que responde 401 ou 403 (pede senha) não aparece mais como "Não responde". Kopia é o caso típico.
- **Komodo com o usuário do assistente:** o administrador principal do Komodo passa a ser o usuário digitado no assistente, com a mesma senha.
- **Traefik com a senha do administrador:** o middleware de autenticação usa o mesmo hash do Kopia. O dashboard continua desligado e sem rota pública.
- **Documentação:** diagrama do fluxo de uma mudança (Loja, Git, Komodo, Traefik/Kopia) e comparação com projetos parecidos, nos dois READMEs.

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores. Não precisa de passo manual.
- **Komodo:** na primeira sincronização depois da atualização, o administrador do Komodo pode trocar de nome (o usuário do assistente). Quem já estava sincronizado não é renomeado de novo. A senha continua a mesma.
- **Traefik:** o dashboard segue desligado. Nada muda para os apps.

### Limitações conhecidas
- **Endereço automático na Cloudflare** foi testado com API simulada, não com um domínio real.
- **Repositório GitOps privado:** o teste de leitura, gravação e clone com token passou com servidor local, não com o GitHub.
- **Domínio com HTTPS segue experimental** como na 4.0.0 e na 4.1.0.

### Novidades
- **Endereço na Cloudflare sozinho:** depois de publicar um app com domínio, o painel cria o endereço no túnel e no DNS, se não precisar trocar nada atual. Na Loja, o formulário pergunta se usa o nome padrão ou outro.
- **Repositório GitOps privado:** o painel lê, grava e clona com token, e recusa acesso sem token ou com token errado.

### Correções
- **App com login aparecia como "Não responde":** 401 e 403 passam a contar como resposta. 0, 404 e 5xx continuam como falha.
- **Komodo entrava com o administrador de instalação:** agora entra com o usuário do assistente.
- **Traefik sem senha no middleware:** o middleware de autenticação usa o hash do administrador, sem senha em texto no `.env`.

### Documentação
- **Fluxo de uma mudança:** diagrama Loja, Git, Komodo e Traefik/Kopia, e comparação curta com Komodo sozinho, painéis de homelab e painéis Docker.

## v4.1.0 — 27/12/2026

Primeira versão de produção com as funções novas da 4.0.0 em diante: atualização do próprio VerticeLab, atualização dos apps com backup e volta automática, notas de versão e endereço dos apps pela Cloudflare.

### Resumo
- **Atualização pelas releases:** o painel avisa uma vez por semana quando sai versão nova e instala com a senha de administrador, com cópia do banco e dos dados antes.
- **Atualização dos apps:** avisa, faz backup e volta sozinha se o app não abrir depois de trocar a versão.
- **Loja mais segura:** só mostra apps com imagem confirmada e compose pronto, e confere as variáveis antes de publicar.
- **Notas de versão** em Configurações > Servidor.

### Antes de atualizar
- **Instalação feita por `git clone`:** a atualização pelo painel exige o clone (o `git pull` do guia). Instalação a partir da pasta do zip segue pelo terminal: `git pull` e `sudo bash install.sh`.
- **Primeira vez com esta tela:** a passagem para a 4.1.0 é pelo terminal. Depois disso, as próximas atualizações podem ser feitas pelo painel.
- **Quem está na v3.5.0 ou anterior:** faça uma instalação nova, como na 4.0.0.

### Limitações conhecidas
- **Atualização pelo painel não testada com Docker real na VM:** foi testada com Docker local (4.0.0 para 4.0.1 e volta automática de 4.0.1 para 4.0.2 quebrada). A VM ainda não passou por ela.
- **Domínio com HTTPS é experimental:** nem o Cloudflare Tunnel nem o Let's Encrypt foram testados com domínio real.
- **Instalação do zero** não foi repetida com esta versão.
- **Sensores e SMART** ainda não foram conferidos em um servidor físico.
- **Backup no mesmo servidor:** o destino padrão é `/srv/backups`, que não protege contra a perda do disco.

### Novidades
- **Explorador de arquivos:** na tela Arquivos, a pasta aberta tem busca por nome (sem diferença de maiúsculas e acentos) e ordenação por nome, tamanho ou data. Pastas ficam sempre primeiro. Nada muda no servidor: as regras de acesso continuam em `app/host_files.py`.
- **Notas de versão:** em Configurações > Servidor, a seção Notas de versão mostra a versão em uso, as anteriores e a próxima, lidas do CHANGELOG e das releases do GitHub. A versão em uso fica aberta.
- **Atualização do VerticeLab pelas releases:** em Configurações > Servidor, o painel mostra a versão nova, lida do GitHub, e confere uma vez por semana. Atualizar pede a senha de administrador. Antes, o banco e os dados do painel são copiados; se a versão nova não responder, o painel volta sozinho à anterior. Os apps não são recriados. Exige instalação feita por `git clone` (o `git pull` do guia).
- **Loja só com apps verificados:** app sem imagem confirmada no registro ou sem compose pronto não aparece mais. São 650, de 2.271 listados no selfh.st.
- **Atualização dos apps:** o painel procura versão nova duas vezes por dia e avisa no Início. Na aba Atualização de cada app, ele baixa a imagem, faz um backup, grava a versão no Git e confere se o app abre. Se não abrir, a versão e os dados de antes voltam sozinhos.
- **Automático por app, desligado por padrão:** roda no horário dos backups. Não muda de versão principal, não repete uma versão que falhou e não mexe em app que guarda dados dentro do container.
- **Ignorar uma versão:** o aviso some até sair outra. A próxima versão principal aparece à parte. Para bancos de dados ela não é oferecida, porque exige converter os dados.
- **Docker Compose nos releases:** cada release publicado recebe dois arquivos: os composes do VerticeLab, prontos para instalar sem clonar o repositório, e um pacote com o `docker-compose.yml` de cada app do catálogo.
- **Testes automáticos dos fluxos:** o painel é usado pelo navegador em um servidor descartável, com um comando para todos os fluxos e um para cada. Veja [e2e/README.md](e2e/README.md).

### Listas e alertas
- **Excluir alertas:** no sino, na aba Alertas do celular e no Histórico, dá para excluir um, os marcados ou todos. Um alerta excluído só volta se o problema acabar e acontecer de novo. No sino, as atividades também saem da lista, mas continuam no Histórico.
- **Itens por página:** a Loja, o Histórico e os ícones do UI Kit mostram 10, 20, 50, 100 ou todos. O navegador guarda a escolha de cada lista.
- **Authelia opcional:** sem ele no servidor, a Loja não mostra mais o aviso nem pede confirmação para publicar. Com ele ligado, a tela de login continua disponível como escolha.

### Loja e aparência
- **Endereço testado depois de instalar:** com domínio, a Loja dizia que o app estava instalado mesmo quando o endereço levava a outro servidor e respondia 404. Agora ela confere se o domínio chega a este servidor e, se não chega, mostra o que ajustar. O painel do app faz o mesmo teste.
- **Endereço criado na Cloudflare:** em servidor com túnel, o painel pode incluir o endereço do app no túnel e no DNS. Precisa de um token da API, guardado no servidor, e mostra o que vai mudar antes de você confirmar.
- **Versões com mais detalhes:** cada versão mostra data, hora com segundos, quem publicou, origem, commit, imagens com digest e o que mudou. A descrição do commit passa a guardar o que estava instalado e o que entra.
- **Desinstalar pela Loja:** a página de um app publicado pelo painel tem a opção de desinstalar, com a mesma escolha de manter ou apagar os dados.
- **Banco Postgres na Loja:** escolher o Postgres não criava a senha dele, e a instalação falhava. Agora a senha já vem criada no formulário.
- **Variáveis que o arquivo pede:** antes de publicar, a Loja lista as que estão sem valor, inclusive em um arquivo editado à mão, e não publica enquanto faltar uma obrigatória. Os valores ficam só no Komodo.
- **Fonte nova (Geist):** vem com o painel, em vez de depender da que existe no aparelho. Os tamanhos quebrados, que deixavam a letra falhada em telas comuns, viraram inteiros.

### Assistente de primeiro uso
- **Túnel da Cloudflare conecta na hora:** o conector só subia no fim do assistente, e a página da Cloudflare ficava esperando a conexão. Agora ele sobe ao salvar o token, e o assistente mostra se conectou ou por que não. Falta de internet deixou de aparecer como token recusado.
- **Voltar às etapas:** há um botão Voltar em cada etapa, e as já preenchidas abrem de novo para corrigir, inclusive o administrador.
- **Abre pelo domínio:** ao concluir, o painel abre em `vertice.<domínio>` quando o endereço responde. Se ainda não responde, o assistente diz o que falta. O login pelo IP continua e mostra o link do domínio.

## v4.0.0 — pré-lançamento em 26/12/2026

Candidata a primeira versão estável do painel novo. Ainda precisa de mais testes.

### Resumo
- **Instala só com o IP do servidor.** O domínio virou opcional, e um assistente prepara tudo no primeiro acesso.
- **Painel refeito**, no computador e no celular, com busca, widgets, temas e papel de parede próprio.
- **Loja com opções de instalação**, conferência antes de publicar e dados de cada app em pastas do servidor.
- **Apps pelo painel:** abrir, parar, reiniciar, ver logs, usar o terminal, trocar de versão, fazer backup, restaurar e remover.
- **Servidor pelo painel:** discos, sensores, atualizações, serviços, arquivos, histórico, gráficos e alertas.
- **API fechada por padrão:** só administradores alteram o servidor e os apps.

### Antes de atualizar
- **Quem já usa a `main`:** siga o [guia de atualização](docs/GUIA_PRODUCAO.md#7-atualizar-o-verticelab). Há um passo para quem tem o Kopia com repositório conectado e outro para quem usa domínio.
- **Quem está na v3.5.0 ou anterior:** o `install.sh` não converte a instalação antiga. Ele para antes de mexer nos containers, por faltar `VERTICELAB_PG_PASSWORD` no `infra/.env`. Faça uma instalação nova.
- **Repositório GitOps:** a pasta `stacks/` passou a se chamar `App/`. Os comandos estão em "Migração do repositório GitOps", mais abaixo.
- **Contas comuns** deixam de instalar apps, fazer deploy, ver logs e mudar a configuração.

### Limitações conhecidas
- **Domínio com HTTPS é experimental:** nem o Cloudflare Tunnel nem o Let's Encrypt foram testados com um domínio real. O mesmo vale para a aba Acesso.
- **Instalação do zero:** não foi repetida em uma VM com a versão final. A atualização de uma instalação existente foi.
- **Calibre sem domínio:** abre em HTTPS com certificado próprio. A tela do programa depois do login ainda não foi conferida.
- **Kopia sem domínio:** a interface dele não abre pelo IP. O backup por app funciona pelo painel.
- **Backup no mesmo servidor:** o destino padrão é `/srv/backups`, que não protege contra a perda do disco.
- **Sensores e SMART** ainda não foram conferidos em um servidor físico.
- **Apps encontrados automaticamente** na Loja não foram instalados para teste. A Loja avisa.

### Novidades
- **Widgets no Início:** previsão do tempo da cidade escolhida e bloco de notas que salva sozinho, no computador e no celular. Organizar adiciona, ordena e remove. Os widgets passam a ser da conta, e os que estavam no navegador são levados para ela. Se a mesma nota mudar em dois aparelhos, o painel pergunta qual manter. A previsão vem do Open-Meteo, gratuito para uso não comercial: o servidor envia a ele só a cidade.
- **Catálogo em repositório próprio:** composes, imagens e ícones vêm do [verticelab-catalogo](https://github.com/ao-jeferson/verticelab-catalogo), conferido todo dia a partir do selfh.st. O painel só consome e guarda uma cópia para funcionar sem internet.
- **Mais apps com imagem conhecida:** a Loja mostra a versão atual, o compose do catálogo e um resumo em inglês dos apps sem descrição. Os encontrados automaticamente trazem um aviso.
- **Loja com domínio:** o login do Authelia só é oferecido quando ele está ligado no servidor. Sem ele, o app é publicado sem tela de login na frente, depois de uma confirmação.
- **Imagens da Loja:** o catálogo não tenta mais adivinhar a imagem pelo nome do app. As conhecidas foram conferidas no registro; nos demais apps a pessoa informa a imagem.
- **Conferência antes de publicar:** a Loja valida o YAML, procura as imagens no registro e avisa quando o disco tem menos de 3 GB livres. Arquivo com erro ou imagem inexistente não é publicado.
- **Instalação em abas:** Formulário e YAML, com edição do arquivo e indicação da linha com erro.
- **Apps que exigem configuração** (Homepage, Vikunja, ntfy e outros) já abrem com as variáveis necessárias. `{endereco}` e `{host}` viram o endereço do app.
- **Voltar à Loja** mantém busca, categoria, ordenação, página e posição. O catálogo pode ser ordenado por nome.
- **Configuração versionada:** cada alteração do `infra/.env` vira uma versão. Voltar e avançar trocam a versão ativa.
- **Variáveis em Configurações:** segredos ficam ocultos e a API não devolve seus valores.
- **Serviços:** "Reiniciar container" mantém a configuração. "Voltar aos valores de instalação (Limpeza)" recria o serviço com as variáveis atuais e pede a senha do administrador.
- **Stacks:** containers agrupados compartilham uma rede Docker própria.
- **Notificações:** painel e sino, com canais Telegram, MQTT e Web Push.
- **Recuperação de senha:** código de 6 dígitos, válido por 15 minutos e de uso único.
- **Configurações em módulos**, com idiomas pt-BR e en.
- **Assistente de primeiro uso** antes do login, com data de instalação e reset.

- **Stacks imutáveis:** o histórico do compose de cada stack vem do Git. Voltar, avançar ou aplicar uma versão cria um commit novo; nada é editado no lugar.
- **Tela de versões dos apps:** em Apps & GitOps, lista as versões de cada app e permite voltar, avançar ou aplicar uma delas, com confirmação. Só administradores trocam a versão.
- **Acesso direto ao domínio:** opção no assistente para usar HTTPS com Let's Encrypt, sem Cloudflare Tunnel.
- **Domínio opcional:** sem domínio, o acesso é pelo IP. O Komodo abre na porta 9120 e cada app publicado recebe uma porta própria.
- **Endereços de acesso:** o assistente mostra os links locais e públicos, para copiar ou baixar. Os IPs do servidor já aparecem na etapa Acesso.
- **Loja no painel novo:** busca, categorias e instalação com revisão do `docker-compose.yml` antes de publicar, no desktop e na aba Loja do celular. Ao terminar, o endereço do app abre em nova aba.
- **Sugestões de apps:** o Início e a Loja mostram apps sorteados do catálogo a cada entrada, sem os já instalados e com uma breve descrição. Tocar em um abre a instalação.
- **Opções de instalação:** porta no servidor, variáveis (com senha guardada só no Komodo) e, em Opções avançadas, portas adicionais, pastas do servidor, dispositivos, rede, reinício, memória, CPU, comando e permissões. O que dá acesso ao servidor pede confirmação e só administrador publica. Publicar de novo abre com as escolhas atuais.
- **Ícones legíveis:** ícones de apps que sumiriam no fundo do tema ganham uma base clara ou escura.
- **Catálogo conferido:** 139 apps populares têm imagem, porta e descrição próprias. Antes eram 8.
- **Backup por app:** cada app tem uma aba Backup, com cópia na hora ou por agenda, pastas escolhidas, cópias guardadas e restauração. O app para durante a cópia, para bancos de dados saírem inteiros. Restaurar guarda antes o estado atual e se desfaz sozinho se falhar.
- **Carregamento com o carrinho:** toda espera mostra a marca e um carrinho percorrendo a estrada. Quem pede menos movimento no sistema vê o carrinho parado.
- **Favicon e ícone na tela inicial:** o painel tem ícone na aba do navegador, no atalho do celular e nas notificações push.
- **Ícones consistentes:** cada assunto usa sempre o mesmo ícone, com a mesma espessura de linha em qualquer tamanho.
- **Versão visível:** o login e o assistente mostram a versão e o commit em uso.

- **Uma senha para os três painéis:** o Komodo e o Kopia usam a senha do administrador principal do VerticeLab, com o usuário `admin`. Ela é aplicada no login, na troca e na recuperação, e uma falha é corrigida no login seguinte. O Kopia passa a guardar só o hash, e as outras contas deixam de alterar os dois.
- **Kopia volta com o repositório conectado:** a senha do repositório passa a ficar guardada no servidor. Antes, qualquer reinício derrubava o Kopia. Quem já tem um repositório conectado precisa [guardar a senha uma vez](docs/GUIA_PRODUCAO.md#kopia-instalações-anteriores).
- **Conclusão verificada:** o assistente confere se cada serviço responde antes de concluir, mostra o andamento e abre o login. Se algum falhar, diz qual e permite tentar de novo.
- **Komodo pronto para instalar apps:** ao concluir, o assistente cria a API key e registra o servidor. Cada app publicado vira um Stack no Komodo.
- **Leitura garantida:** o painel mede o papel de parede e corrige as cores para todo texto manter contraste de pelo menos 4,5:1, em qualquer tema, transparência ou cor.
- **UI Kit & Telas Genéricas:** cada componente e tela mostra uma prévia que funciona e o código para copiar. Inclui cores com o contraste medido, prévia no claro, no escuro e no celular, e busca em todos os ícones do catálogo.
- **Papel de parede próprio:** envie imagens JPG, PNG ou WebP em Aparência. Cada usuário vê só as suas, até 20 de 8 MB, guardadas no volume de dados do painel.
- **Cor da fonte:** escolha em Aparência, com ajuste automático quando a cor não dá leitura. A cor de destaque também aceita qualquer valor.
- **Aparência salva:** tema, cores e papel de parede continuam depois de recarregar a página, e a tela abre no celular pela aba Mais.
- **Espera padronizada:** o painel usa o mesmo carregamento animado em todas as telas.
- **Sensores do host:** a temperatura é a do processador e abre a lista de todos os sensores (discos, memória, placa de vídeo e placa-mãe). Processador, memória, temperatura e uptime atualizam a cada 5 segundos.
- **Armazenamento por disco:** o percentual de cada disco do host e, ao clicar, os volumes, a saúde SMART e o teste rápido ou completo, quando o disco oferece. O alerta de disco cheio vale para todos os volumes.
- **Configurações em seções:** Geral, Usuários, Serviços, Notificações, Variáveis e Administração, no lugar de uma página única. As duas últimas só aparecem para administradores.
- **VerticeLab como uma stack:** em Configurações e em Operação, os containers da plataforma viram uma linha só, que abre para mostrar cada um.
- **Administração do servidor:** em Configurações → Administração, administradores mudam o nome e o fuso do servidor, buscam e instalam atualizações do sistema, reiniciam e desligam. Atualizar, reiniciar e desligar pedem a senha, e toda ação fica registrada. Riscos em `SECURITY.md`.
- **Atualizações automáticas:** em Administração, liga ou desliga a instalação diária de correções pelo `unattended-upgrades`. O servidor não reinicia sozinho.
- **O que ocupa o disco:** em Administração, mostra o uso de cada partição e, quando você pede, soma as pastas e os volumes de cada app. Só lê, em prioridade mínima.
- **Espaço do Docker:** em Administração, mostra o que dá para liberar e apaga cache de build, sobras e, se você marcar, imagens sem uso. Volumes e containers não são tocados.
- **Serviços e logs do sistema:** em Administração, lista os serviços em execução ou com falha, mostra as últimas 200 linhas do log e reinicia um serviço com a senha. Docker, rede e serviços internos do systemd ficam bloqueados.
- **Apps no Início:** cada app instalado é um cartão, aberto pelo domínio ou pela porta. Apps com vários containers viram um cartão só. Há filtro por nome e estado e um modo compacto.
- **Painel lateral do app:** o menu do cartão mostra o endereço, a imagem e o estado de cada container.
- **Controle dos apps:** no painel lateral, administradores iniciam, param e reiniciam o app inteiro ou um container. Mostra também CPU, memória, rede e os logs, com filtro e ao vivo.
- **Voltar do navegador:** fecha o painel do app, a busca ou a janela aberta, em vez de trocar a tela atrás.
- **Busca (Ctrl+K):** acha apps, ações, telas, cada bloco das Configurações e apps da Loja, sem diferenciar acentos. O botão Adicionar abre a Loja.
- **Busca no celular:** botão no topo, com a mesma busca do computador.
- **Trocar a própria senha:** em Configurações → Geral, sem sair da sessão.
- **Acesso ao app:** em apps com domínio, uma aba do painel lateral limita os pedidos por visitante e aceita só os países escolhidos. Um commit e um deploy por mudança.
- **Comparar versões de um app:** mostra o que muda no `docker-compose.yml` antes de aplicar.
- **Reaplicar um app:** pede de novo o deploy da versão atual, para desfazer um drift ou repetir um deploy que falhou.
- **Atalhos externos:** administradores criam cartões no Início para endereços fora do servidor.
- **Terminal do container:** aba do painel lateral, só para administradores e com a senha a cada abertura. Quem abriu e quando fica registrado em Administração. Substitui o `TERMINAL_TOKEN`.
- **Painel inteiro no celular:** a aba Mais abre Configurações, Operação, Apps & GitOps, Aparência e UI Kit. Alertas tem tela própria, aberta também pelo sino. A aba Apps abre e controla cada app, e o botão voltar do celular volta de tela.

- **Histórico:** tela nova com as atividades do painel, com busca. Elas sobrevivem a reinícios e ficam guardadas por 90 dias. Ações no servidor só aparecem para administradores.
- **Gráficos do servidor:** o Histórico mostra processador, memória, temperatura e rede em 24 horas e 7 dias, com mínimo, média e pico. As leituras ficam guardadas por 8 dias e ocupam poucos megabytes.
- **Consumo por app:** o Histórico compara processador, memória e tráfego de cada app em 24 horas e 7 dias, e o painel lateral do app ganhou a aba Gráficos.
- **Alertas ajustáveis:** em Configurações → Notificações, administradores mudam os limites de disco, memória e temperatura, o tempo de espera, o horário de silêncio e os apps silenciados. Um app que cai e volta gera um aviso só, e reiniciar o painel não repete avisos. O histórico mostra quando cada alerta começou e quanto durou.
- **ntfy:** novo canal de aviso, com servidor próprio ou o ntfy.sh.
- **Saúde dos discos:** o painel grava as mudanças do SMART e avisa quando um disco passa a prever falha ou acumula setores ruins, mesmo que o veredito volte ao normal depois.
- **Arquivos do servidor:** administradores navegam pelas pastas dos apps, editam arquivos de texto, veem imagens e criam, enviam, baixam, renomeiam e apagam arquivos. Dá para liberar outras pastas além de `/srv/stacks`. Segredos e links simbólicos não abrem. Limites em `SECURITY.md`.
- **Remover app:** em Apps & GitOps, para o app e o tira do Komodo e do Git, com confirmação. Os dados ficam no servidor, a menos que a pessoa marque para apagar e digite o nome do app.

### Correções
- **Aviso de app preso a uma imagem:** ao restaurar com a versão antiga, a tela avisa que o app deixa de receber versões novas e diz como voltar. O aviso continua na aba Backup enquanto durar.
- **Backup com aviso conta como backup:** o Início dizia "Nenhum app com backup" quando o app também grava algum arquivo dentro do container. As pastas estavam copiadas. O aviso continua, com o nome do app.
- **Restauração interrompida:** se o painel reinicia no meio, a aba Backup diz se os dados de antes foram devolvidos. Antes, mostrava a restauração anterior como se fosse a última.
- **aria2 e Calibre na Loja:** o aria2 ganhou uma imagem com página e login. O Calibre abria em uma porta que a imagem não usa mais, e agora pede login. Sem domínio, o painel abre o Calibre em HTTPS, porque por HTTP a tela dele não aparece. O certificado é do próprio app, e o navegador avisa.
- **App parado com verificação de saúde** aparecia como “Não responde”, sem o botão Iniciar. Agora aparece como parado.
- **Voltar a atualizar um app restaurado:** a lista de versões mostrava como atual um app preso à imagem do backup, e só oferecia Reaplicar, que mantinha a imagem. Agora ela mostra “imagem fixa” e o botão “Voltar a atualizar”.
- **Restaurar com a versão do app:** em apps com a tag `latest`, voltar a versão instalava a imagem de hoje com os dados antigos. Agora volta a imagem exata do dia do backup. Cópias feitas antes desta correção não guardam essa informação.
- **Reaplicar durante um backup:** o painel recusa reaplicar o app ou mudar a proteção dele enquanto há backup ou restauração em andamento. Antes, o app podia abrir com os dados pela metade.
- **Painel do Traefik fechado:** com domínio, `traefik.<domínio>` abria sem login e mostrava as rotas do servidor. O endereço deixou de existir. Ao atualizar, o painel recria o Traefik uma vez.
- **Disco cheio:** o painel volta a abrir mesmo sem espaço, o aviso de disco cheio sai e a limpeza do Docker funciona. Antes, o painel não iniciava e o aviso se perdia. Sem conseguir gravar o histórico ao iniciar, ele guarda na memória até reiniciar.
- **Lista de apps mais rápida:** o painel não consulta mais a imagem de cada container. Com 60 apps, a leitura caiu de cerca de 6 s para menos de 1 s.
- **Consumo por app** não mostra mais "removido" enquanto a lista de apps carrega.
- **Bloqueio por país:** ligar o bloqueio tirava o app do ar, porque faltava uma opção obrigatória do plugin. Pelo túnel, o bloqueio também não valia para ninguém e o limite de pedidos era um só para todos os visitantes.
- **Discos:** um pedido de releitura feito durante outra leitura não se perde mais.
- **`/legado`:** um erro do catálogo mostra o motivo em vez de travar a lista.
- **Ícones dos apps instalados:** vêm do catálogo da Loja. AdGuard Home, changedetection, draw.io e Komodo mostravam uma caixa genérica.
- **Acesso sem login corrigido:** um cabeçalho `Host` adulterado fazia a API responder sem sessão. Quem expõe o painel deve atualizar.
- **Rotas fechadas por padrão:** usuário comum só chama as leituras de uma lista (`app/access.py`) e o que é da própria conta. Instalar apps, deploy, backup, logs, contas e configuração passam a exigir administrador, também em `/legado`.
- **Token do GitHub:** o token salvo não é mais enviado se o repositório mudar de servidor. É preciso informar o token do novo.
- **Arquivos no painel antigo:** qualquer usuário, mesmo sem ser administrador, podia ler e alterar arquivos do container do painel. As rotas antigas foram removidas, e a tela nova é só para administradores.
- **Remoção sem sobras:** o painel apaga o compose e o `.env` que o Komodo deixava em `/srv/stacks/stacks/<app>`. Apagar os dados também remove os volumes do Docker que são só do app.
- **Aviso de dados mantidos:** só aparece quando há dados, com a pasta certa.
- **Instalação durante a limpeza do Komodo:** se a limpeza diária de imagens derrubar o download, o painel repete a instalação uma vez.
- **Dados dos apps:** cada app instalado pela Loja guarda as pastas que usa em `/srv/stacks/<app>`. Antes só `/data` era guardada, e apps como Jellyfin, Gotify e Memos perdiam tudo ao recriar o container. Apps já instalados nessa situação mostram um aviso com os passos para copiar os dados; o painel não move nem apaga nada, e publicar de novo ou trocar a versão exige confirmação.
- **Loja:** o botão de copiar o compose funciona também no acesso por IP, sem HTTPS.
- **Apps & GitOps:** trocar de versão não mostra mais um falso aviso de drift. Durante o deploy, o app aparece como "atualizando".
- **Apps & GitOps:** as versões dos apps continuam disponíveis depois de recriar ou atualizar o painel, que baixa o repositório de novo sozinho.
- **Apps & GitOps:** o VerticeLab aparece como um item só no seletor e na contagem do menu, e a tela abre no primeiro app instalado.
- **Apps & GitOps:** o seletor mostra o app aberto, em vez de ficar vazio.
- **Horários:** a linha do tempo, as notificações e as implantações usam o fuso de quem olha, como a lista de versões.
- **Token do GitHub:** o assistente recusa um token que só lê o repositório e explica qual permissão falta.
- **Instalação de apps:** a Loja e a troca de versão esperam o Komodo terminar e mostram o motivo quando a instalação falha.
- **Envio recusado:** se o repositório recusa o envio, o painel desfaz a publicação. O app não aparece na lista nem vai junto na próxima.
- **Portas:** o endereço do app aparece também quando o `docker-compose.yml` próprio declara a porta em outro formato.
- **Voltar ao estado inicial:** a API aceitava o pedido de qualquer usuário com sessão. Agora só administradores podem.
- **Nome do host:** o painel mostra o nome do servidor, não o id do container.
- **Aparência:** o controle de transparência dos painéis volta a funcionar no tema escuro.
- **Publicação:** publicar de novo um app sem mudanças repete o pedido de deploy, útil quando o Komodo recusou o anterior.
- **Versões dos apps:** a mensagem distingue voltar, avançar e aplicar uma versão.
- **Assistente:** com o banco indisponível ou uma conta de instalação anterior, a tela explica o que houve em vez de só pedir login. O `install.sh` corrige a senha do banco quando o `infra/.env` é recriado.
- `/legado`: os botões de rate limit e geoblock e o filtro por stack voltaram a funcionar após a mudança para `/api/apps/...` e `project`.
- **Assistente:** o domínio, o repositório e o token passam a valer no painel ao concluir. Antes ficavam só no banco.
- **Assistente:** retoma de onde parou, com login. Tokens de túnel e do GitHub recusados são avisados. Recomeçar exige sessão depois que o administrador existe.
- **Serviços:** agrupar um container não quebra mais a tela, e a lista de grupos criados volta a aparecer.
- **Configurações:** recriar o painel não o derruba mais, e recriar outro serviço mantém o domínio e o modo de acesso.
- **Início:** as rotas do Traefik voltam a aparecer, sem abrir a porta 8080.
- **Modo direto:** `http://` no domínio redireciona para `https://`, e o e-mail do certificado passa a valer. O acesso por IP não é redirecionado.
- Os IPs de rede local e Tailscale não têm mais valor padrão. Defina `LAN_IP` e `TAILSCALE_IP` no `infra/.env`. Sem `LAN_IP`, apps que só têm porta publicada ficam sem link.
- **Layout do painel:** menus e painéis que abrem sobre a tela têm fundo opaco, o conteúdo fica alinhado à barra superior e o campo de pesquisa não é mais cortado. Os estilos globais antigos, que se misturavam às telas novas, saíram.
- **Telas em janelas menores:** os canais de notificação, o formulário de usuários e os indicadores do Início se ajustam à largura. O cartão do servidor em Operação ocupa a linha inteira.
- **Papéis de parede:** os nomes agora correspondem às fotos.

### Alterações
- `POST /api/system/power` e `VERTICELAB_POWER_CMD` saem. Use `POST /api/host/power`, que exige administrador e senha.
- **Imagens fixadas:** cloudflared `2026.12.2`, Komodo Core e Periphery `1.19.5` e Kopia `0.23.1`, no lugar de `latest`.
- **Traefik `v3.6`:** a v3.2 não lia os containers no Docker 29 e todas as rotas respondiam 404.
- **Licença:** o projeto passa a usar a GNU AGPL-3.0.
- `SECURITY.md` explica os riscos do Kopia sem TLS próprio.
- Senha mínima passou a ser de 3 caracteres.
- **App é a entidade única** (um container ou serviço instalado). A pasta do repositório GitOps passa de `stacks/<app>/` para `App/<app>/`.
- A antiga "stack" de rede virou **grupo**: API em `/api/groups`, arquivo `groups.json` (lê `stacks.json` se existir), labels `verticelab.group` e redes `vl-group-<nome>`.
- Rotas de versões, ratelimit e geoblock passam de `/api/stacks/...` para `/api/apps/...`. A chave `stack_path` vira `app_path`, e `stack` nos containers vira `project`.

**Migração do repositório GitOps** (uma vez, no repositório que o VerticeLab sincroniza):

```bash
git mv stacks App
git commit -m "chore: renomeia stacks/ para App/"
git push
```

Depois, atualize o caminho de cada stack no Komodo para `App/<app>`. Os dados em `/srv/stacks` não mudam de lugar.

## v3.5.0

### Novidades
- **Loja:** cada card abre um detalhe com descrição, formatos de ícone, variantes clara/escura, imagem e porta. "Voltar à loja" mantém filtro e posição.
- **Loja:** o formulário de instalação tem "Ver YAML" com cópia do compose e "← Detalhes" para voltar.
- **Descrições curadas:** 8 apps em destaque têm descrição escrita manualmente (`app/data/app-details.json`). O índice selfh.st não traz descrições nem prints, então os demais apps mostram "sem descrição".
- **GitOps:** depois do push, o publish dispara `RunSync` (se `KOMODO_SYNC_NAME` estiver definido) e `DeployStack` no Komodo. Falhas do Komodo não desfazem a publicação no Git; retornam avisos.
- **Configuração:** `KOMODO_SYNC_NAME` adicionado ao compose e ao `.env.example`.

### Correções
- O carregador do catálogo usava o nome do app como referência quando o índice está em formato posicional. Isso quebrava ícones e ids de instalação. O cache persistente é invalidado automaticamente.
- A senha do Postgres deixou de ser `changeme` fixo: o compose usa `${NOME_DB_PASSWORD:?...}`, definida no Komodo, e não vai para o Git.

### Limitações conhecidas
- Os nomes dos parâmetros de `RunSync` (`{"sync": ...}`) e `DeployStack` (`{"stack": ...}`) não estão confirmados na documentação do Komodo 2.4. Validar num Core real antes de produção.
- A migração para Rust (`backend-rs/`) ainda está em andamento e não faz parte desta versão.

## v3.4.0
- Monitoramento: velocidade por interface com histórico, temperatura da CPU (hwmon) e uso real de CPU.
- Cache TTL para rotas do Traefik, containers, IP público, clima e DNS.
- Geoblock e rate limit por rota, gravados via GitOps, de forma idempotente.
- Terminal web por container, com token, checagem de origem e bloqueio de containers da plataforma.
- Configuração em categorias (Geral, Dashboard, Aparência, Komodo, Produção) e visibilidade dos widgets.
- Cliente da API do Komodo: GetVersion, ListStacks e DeployStack.
