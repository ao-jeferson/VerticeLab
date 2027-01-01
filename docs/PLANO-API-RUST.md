# Plano: eliminar Python onde der e modularizar a API REST

Fase 1 (inventário e plano). Nenhum código de comportamento foi trocado neste PR.
O painel, as rotas e as imagens de produção continuam como estão.


## 0a. Andamento do porte (atualizar a cada PR)

- [x] Etapa 1 da migração (v4.13.0): harness de paridade HTTP no CI
  (`scripts/paridade-http.py`, Python direto contra Rust na frente, status e
  JSON inteiro com máscara de campo volátil); Swagger protegido em `/api/docs`
  com descrições em inglês e português e backend de cada rota
  (`docs/API.en.md`, `docs/API.pt-BR.md`); liberadas no Rust
  `GET /api/containers`, `GET /api/shortcuts` e `GET /api/widgets`, somadas a
  catálogo, volumes e SMART. Candidatas observadas pelo harness sem reprovar:
  `/api/system`, `/api/host/release-notes`, `/api/widgets/places`.

- [x] E2 fatia 1: rotas de widgets em `app/api/widgets.py` (PR 331)
- [x] Porte Rust 1: cotações PTAX em `backend-rs/src/rates.rs` (lógica e testes; rota
  `/api/widgets/{id}/rates` ainda vai pelo Python até a fatia de widgets em Rust)
- [x] Porte Rust 2: última versão do GitHub em `backend-rs/src/github_release.rs` (validação do repositório, conversão, testes; token vem de fora até o módulo de credenciais ser portado)
- [x] CI: job `rust` roda `cargo test --locked` (PR 334)
- [x] Porte Rust 3: Uptime Kuma em `backend-rs/src/uptime_kuma.rs` (endereços da API, visão, cache de 60 s; testes)
- [x] Porte Rust 4: Vikunja em `backend-rs/src/vikunja.rs` (endereço do projeto, prazo zerado, limite de 10 tarefas; testes; token de fora)
- [ ] Demais módulos de (a): feeds, calendar_ics, trello,
  minecraft, version_notes, shortcuts, weather
- [ ] Área (b): alerts (MQTT), notify (push)
- [ ] Área (c): demais módulos e rotas de main.py
- [ ] E3 alinhar Python enquanto houver; E6 ligar a imagem Rust; E7 troca do padrão

## 0b. Forma de servir (decidida em 2026-12-30)

Rust na frente, Python atrás. Passos, um PR por passo:
1. [x] Repasse HTTP e WebSocket no Rust (`backend-rs/src/proxy.rs`), com testes; ainda não ligado.
2. [x] Sessão e permissões no Rust (PR 346): `app/access_rules.json` é a fonte única; fixture de 233 casos.
   Porte do armazenamento de widgets: `backend-rs/src/home_widgets.rs` (PR desta etapa), mesmo arquivo
   `home-widgets.json`, testado com o fixture gerado pelo Python.
3. [~] Rotas de widgets do Início no Rust. Feito: CRUD (lista, criar, ordem, lugar, tarefas, largura,
   altura, nota, remover) em `backend-rs/src/widgets_api.rs`, com teste de validação igual ao Python
   (`tests/fixtures/home_widgets_validacao.json`). Falta: as rotas que buscam dados externos
   (clima, feed, Minecraft, cotações, calendário, Uptime Kuma, GitHub, Vikunja, Trello). Já portados:
   cotações, GitHub, Uptime Kuma, Vikunja, calendário ICS (`calendar_ics.rs`, rota ligada, paridade
   pelo fixture `calendario_ics_casos.json`), feed RSS/Atom/JSON (`feeds.rs`, paridade pelo fixture
   `feed_casos.json`), Minecraft (`minecraft.rs`, paridade pelo fixture `minecraft_casos.json`, que cobre
   varint, status e pacote; a conexão fica de fora). Trello (`trello.rs`, lê `cred:trello_key` e `cred:trello_token` do Postgres com `tokio-postgres`; paridade
   pelo fixture `trello_casos.json`, que cobre o ID da lista e os cartões; a chamada ao Trello fica de fora).
   Clima (`weather.rs`): previsão, cache de 15 min, lugares (`/api/widgets/places`), paridade pelo fixture
   `weather_casos.json` (montagem da previsão e lista de lugares; o Open-Meteo fica de fora).
  Clima do Início (`clima.rs`, rota `GET /api/weather`, wttr.in): montagem da resposta com fixture
  `clima_casos.json` gerado pelo Python (`tests/gerar_clima_casos.py`); campo que falta vira o erro fixo
  nos dois lados, erro não entra no cache, resposta 3xx é erro (o httpx não segue redirecionamento).
   Bloqueio de endereço (`app/safe_fetch.py` e `backend-rs/src/remote.rs`, os mesmos): recusa loopback, link-local,
   Docker (172.16/12), não especificado, multicast e reservado; permite a rede local da casa e o CGNAT; conecta no IP
   checado e repete a checagem em cada redirecionamento. Usado por feed e calendário. Paridade pelo fixture
   `endereco_casos.json`. Minecraft não usa (o servidor pode ser um container); a resposta é só o status resumido.
   Limitação conhecida: a faixa da rede do Docker é fixa em 172.16.0.0/12, e isso também recusa uma rede local
   de casa que use essa faixa; a rede do Docker também pode usar 192.168.x.x, que aqui fica liberada. No futuro,
   ler as redes reais do Docker é mais exato.
   Notas de versão (`release_notes.rs`, rota `GET /api/host/release-notes`): divisão do CHANGELOG, releases e
   montagem com fixture `notas_versao_casos.json`. A versão vem de app/version.py nos dois lados (o Rust antes
   tinha a versão do Cargo, que estava desatualizada). Atalhos já estavam portados (`shortcuts.rs`).
   Falta: alertas e push, e as rotas restantes do main.py (ver tabela).
   Regra de escrita: enquanto o Python atende /api/widgets, só ele escreve o arquivo; o Rust só passa a
   escrever quando o repasse deixar de mandar essas rotas ao Python (passo 4). Nunca os dois atendendo a mesma rota.
   Sessões (esta etapa): login, logout, `/api/auth/me` e troca de senha ficam no Python, que é o único
   a gravar `sessions.json` (sha256 do token, mesmo formato do `app/auth.py`). O Rust só lê esse arquivo
   para validar o cookie (teste `le_sessao_gravada_pelo_python`). Antes, o login pelo Rust criava sessão
   só em memória e sem o segundo fator, então o Python não a reconhecia.
   O job Docker agora faz o login completo pela frente: cria o admin, entra, cria conta comum, confere 403
   em rota de administrador, sai e confere 401 depois.
4. [ ] Container com o Rust na frente e o Python atrás; `/api/health` e atualização pelo painel testados.
5. [ ] Remover o Python dos widgets já servidos pelo Rust.

## 0d. Alertas, MQTT e push (decisão de 2026-12-30)

- Um só avaliador por vez: `VERTICELAB_AVALIADOR_ALERTAS` = `python` (padrão) ou `rust`. Outro valor cai no Python.
  Os dois lados conferem a regra (`app/avaliador.py`, `backend-rs/src/avaliador.rs`), com fixture
  `avaliador_casos.json` que prova que exatamente um lado avalia. Python só inicia o laço se for o escolhido.
- Estado (alertas abertos, últimos avisos, inscrições de push) no mesmo formato nos dois lados, para a troca não reenviar avisos antigos.
- Feito: regras de avaliação, envio (ntfy, Web Push, MQTT), laço com estado no mesmo SQLite (PRs 376, 388, 390, 393, 396).
- Fontes de condição no Rust, com paridade por fixture: containers (399), rotas do Traefik (401), host: memória e temperatura (411), volumes dos discos (414), SMART (resumo, este PR).
- Condições para liberar a chave (`RUST_PRONTO`, com o padrão ainda no Python):
  1. SMART: coleta do smartctl pelo auxiliar, com o mesmo container e os mesmos limites do Python (`host_disks._smartctl`).
  2. Leitura real do host pelo auxiliar: uso dos volumes (statvfs) e discos, com o mesmo container, `cap_add` e limites do Python (`host_disks._read_usage`). Sem isso o Rust não tem uso de disco para alertar. Feito no Rust: a configuração do container (`backend-rs/src/auxiliar_host.rs`, com fixture) e a execução pelo bollard, com prazo e remoção garantida. Os testes com Docker rodam no job de Rust (`testes.yml`, `--ignored`). Falta usar essa execução para a leitura de uso e de SMART no lugar do Python.
  3. Estado dos backups (`app_backup.alerts()` e `paused_apps()`): alertas e pausas em `backend-rs/src/alertas_backup.rs`, com fixture. Feito no Rust. Falta ler o `app-backups.json` e o job em memória no Rust (hoje o Python lê), o que vem junto com a troca do auxiliar.
  Até as três estarem prontas, escolher `rust` deixa o servidor sem alertas, por isso a chave segue em `False`.
  Estado em 2026-12-30: as três leituras ao vivo estão no CI (uso e SMART pelo auxiliar, backups lidos do `app-backups.json`, rotas do Traefik contra uma API falsa no formato real). Não provado: SMART de disco físico (o CI só tem discos virtuais, que caem em `unsupported`, e o caminho de erro do helper). Esse caminho precisa de uma máquina com disco real.
  **Bloqueio para liberar a chave**: `backend-rs/src/main.rs` não inicia nenhum laço de avaliação. Ele só imprime `avaliados pelo Rust`. Hoje existe a máquina de estados (`Tracker::step`, `compoe`) e o envio (`notify.rs`), mas nada junta as leituras ao vivo, chama o `compoe` a cada intervalo e envia. Liberar a chave agora deixaria o servidor sem alertas. Falta: o laço com intervalo, a leitura das fontes e o envio pelo mesmo estado do SQLite, com a troca do Python conferida no mesmo ambiente.
- Composição e comparação (PR 3): `alerts.compose` no Python e `compoe` no Rust juntam as mesmas fontes de uma leitura, com falhas e vazios. A comparação de 600 rodadas (`tests/fixtures/comparacao_laco_casos.json`, `comparacao_tests`) bate rodada a rodada, em envios e nos tipos não lidos.
- Leitura ao vivo, primeira fonte (PR de containers e /sys): containers e memória/temperatura do host são lidos ao vivo no Rust e comparados com o Python no mesmo Docker e na mesma máquina, no job de Rust. Só as condições são comparadas; o envio segue desligado.
- Volumes e discos (descoberta): `backend-rs/src/discos_host.rs` lê o sysfs e o mountinfo como o Python, com fixture de árvore falsa e comparação ao vivo no CI (mesma cópia do mountinfo). O uso dos volumes (statvfs) pelo auxiliar sai no Rust com a mesma configuração do Python (`auxiliar_host::le_uso`), comparado ao vivo nos totais e caminhos. O SMART fica para o próximo PR.
- Leitura ao vivo das fontes no CI (2026-12-30): Traefik (`alertas_rotas::monta` contra `tests/servidor_traefik_falso.py`, comparado com `main._build_routes`) e backups (`alertas_backup::alertas` e `app_backup.alerts()` lendo o mesmo `app-backups.json`). Pausas dos backups seguem em memória no Python: falta ler o job em memória no Rust.
- Ainda falta para liberar a chave: o laço do Rust (ver o bloqueio acima), o SMART de disco físico provado e as pausas dos backups lidas no Rust. Por isso a chave continua `False`.

## 0f. Família 7 (host): auditoria de 2027-01-01

Contagem por `app/api/host.py` (34 rotas) contra o registro em `backend-rs/src/main.rs`:

- Já registradas no Rust, mas ainda fora de `rotas_liberadas.json` (Python continua atendendo): leituras de
  `/api/host/volumes`, `/api/host/services`, `/api/host/logs`, `/api/host/docker`, `/api/host/storage`,
  `/api/host/tuning`, `/api/host/arquivos-orfaos`, `/api/host/logs-tamanho`, `/api/host/cleanup`,
  `/api/host/conferencias`, `/api/host/certificados-portas`, `/api/host/release-notes` (liberada), `/api/host/networks`.
  Liberar cada uma exige paridade JSON comprovada no CI (`scripts/paridade-http.py`, job com Docker).
- Sem porte no Rust, leitura: `GET /api/host/admin` (`host_admin.state()`), `GET /api/host/disk-usage` e
  `GET /api/host/disk-usage/files` (`disk_usage.py`, com job em segundo plano), `GET /api/host/union` e
  `GET /api/host/union/candidates` (`host_union.py`).
- Sem porte no Rust, escrita (ficam no Python até a contagem de escrita): hostname, timezone, updates
  (check, install, automatic), power, services/restart, docker/clean, cleanup/run, tuning/apply,
  orphans/delete, unify/apply, disk-usage POST, union plan/mount/unmount.
- Fora do porte por decisão de segurança: `panel-update` (GET, check, install). É o atualizador do painel;
  só muda com a volta automática provada.

Nenhuma rota de host foi liberada nesta auditoria: a paridade exige o job de CI com Docker e o homelab.

## 0g. Métricas, sistema e histórico: situação de 2027-01-01

- Liberadas no Rust, com paridade exigida no harness: `GET /api/system`, `GET /api/system/sensors`,
  `GET /api/metrics`, `GET /api/metrics/apps` e `GET /api/metrics/apps/{name}` (inclusive os 422/400 de
  período e nome inválidos).
- `GET /api/history` (últimos 15 commits do clone de apps): portado em `backend-rs/src/historico_deploy.rs`,
  com fixture gerada pela função do Python (`tests/gerar_historico_deploy.py`,
  `tests/fixtures/historico_deploy_casos.json`) e exigido no harness pelo cabeçalho de paridade (o CI monta o
  mesmo clone nos dois lados). **Segue pendente**: em produção o clone fica em `/tmp/verticelab-gitops` dentro
  do contêiner do Python, e o contêiner Rust não o tem. Liberar agora daria lista vazia. Falta o clone
  compartilhado (volume ou caminho do host, só leitura no Rust), que é o mesmo bloqueio das rotas
  `/api/apps/{name}/versions`, `/diff`, `/compose` e `/options`.
- Amostrador de métricas: os dois lados sabem gravar o `history.db`; o padrão segue no Python
  (`VERTICELAB_AMOSTRADOR_METRICAS` vazio). Trocar para `rust` só quando o contêiner Rust for o backend padrão
  em produção: com o Rust fora do ar, ninguém gravaria a série. O resumo semanal ainda lê a série pelo Python.

## 0e. Rotas de só leitura: host e containers (contagem de 2026-12-30)

Contagem de rotas GET de `app/main.py` nesta área. "Responde no Rust" quer dizer que a rota existe no roteador do Rust. Paridade de JSON ainda não comparada ao vivo para essas rotas, exceto as condições de alerta.

| Área | Rota | No Rust | Fonte |
|---|---|---|---|
| Host | `/api/system` | sim (liberada) | sysfs, meminfo, Docker |
| Host | `/api/system/sensors` | sim (liberada) | sensores + SMART |
| Host | `/api/host/volumes` | sim | mountinfo, uniões mergerfs |
| Host | `/api/host/networks` | não | Docker (redes) |
| Host | `/api/disks/smart` | sim | SMART pelo auxiliar + log |
| Host | `/api/metrics` | sim (liberada) | série gravada (history.db) |
| Host | `/api/metrics/apps` | sim (liberada) | série gravada (history.db) |
| Host | `/api/metrics/apps/{name}` | sim (liberada) | série gravada (history.db) |
| Containers | `/api/containers` | sim | Docker |
| Containers | `/api/containers/{name}/logs` | sim | Docker |
| Containers | `/api/containers/{name}/inspect` | não | Docker (inspect + stats) |

Resumo (2026-12-30, após o lote 1): 11 rotas de leitura na área, 5 respondem no Rust e faltam 6: Host 5 (de 8: sensores e métricas, 3 rotas) e Containers 1 (de 3, `inspect`). Paridade do JSON pelo HTTP ainda não comparada ao vivo; a volumes e o SMART têm paridade de dado (comparação ao vivo dos volumes e fixture das mudanças). Por tipo: 11 de leitura, 0 de escrita nesta lista. Escritas da área (ex.: `POST /api/containers/{name}/action`) ficam para a contagem de escrita.

Lotes planejados: (1) fontes do host: `/api/host/volumes` e `/api/disks/smart` feitos; `/api/system/sensors` falta (precisa do leitor completo de hwmon e zonas térmicas, com nomes de disco); (2) Docker: `/api/host/networks`, `/api/containers/{name}/inspect`; (3) métricas com a série gravada: `/api/metrics`, `/api/metrics/apps`, `/api/metrics/apps/{name}`.

## 0c. Rotas restantes do main.py, por módulo (rascunho)

Rascunho gerado a partir de `app/` (rotas com decorador). Contagem aproximada: o prefixo do router não entra, então algumas rotas aparecem sem o caminho completo. O acesso de cada rota (Docker, Postgres, arquivos, Kopia, SSH) ainda precisa ser conferido rota a rota antes do porte; por isso a tabela não afirma acesso.

| Módulo | Rotas | Já no Rust (aprox.) | Exemplos |
|---|---:|---:|---|
| clima.py | 1 | 1 | `GET /api/weather` (Rust em `clima.rs`, paridade por `clima_casos.json` e pelo harness HTTP) |
| dns.py | 1 | 0 | `GET /api/dns/status` |
| komodo.py | 4 | 0 | `GET /api/deploys/{update_id}`, `GET /api/komodo/status` |
| inicio.py | 5 | 3 | `GET /api/todos`, `POST /api/todos` |
| cloudflare_api.py | 5 | 0 | `POST /token` |
| update_api.py | 7 | 0 | `GET /batch` |
| backup_api.py | 12 | 0 | `GET /status` |
| files_api.py | 15 | 0 | `GET /roots`, `PUT /roots` |
| widgets.py | 19 | 15 | `GET /api/widgets`, `POST /api/widgets` |
| host.py | 34 | 1 | `GET /api/host/admin`, `PUT /api/host/hostname` |
| main.py | 129 | 8 | `GET /api/health`, `GET /api/admin/config` |

Total: 232 rotas em 11 módulos de `app/`; 32 rotas com caminho no Rust. Próximo passo: para cada módulo, marcar o acesso e o porte antes de começar.

## 0. Decisão atual (Jeferson, 2026-12-30)

Destino: **tudo o que hoje está em Python vira Rust**, sem exceção. Isso inclui a área (b)
(alertas com MQTT, notificações push) e a área (c). A seção 2 abaixo descreve o estado de partida,
não uma lista do que pode ficar em Python. Escolhas técnicas (crates) são decididas no PR de cada
etapa e registradas ali. Se a extração de rotas do `main.py` não ajudar o porte, ir direto ao porte.

## 1. Estado atual (levantado em 2026-12-29)

| Item | Quantidade / situação |
|---|---|
| Arquivos `.py` em `app/` (fora de testes) | ~18 mil linhas |
| `app/main.py` | 5.360 linhas, cerca de 190 rotas HTTP e WebSocket num arquivo só |
| Testes Python | 45 arquivos (`app/tests/` 21, `tests/` 24), rodados com `unittest` |
| Imagem do backend | `app/Dockerfile`: `python:3.12-slim`, usada por `infra/docker-compose.yml` |
| Dependências Python | fastapi, uvicorn, docker, httpx, pyyaml, psycopg, paho-mqtt, pywebpush, bcrypt |
| Backend em Rust | `backend-rs/` (Axum + bollard), 1.422 linhas, **14 rotas** |
| Imagem Rust | `Dockerfile.rust`, **não referenciada** por `infra/`, CI nem `release.yml` |
| CI | `testes.yml` roda só `python -m unittest` e o frontend (`npm test`, `npm run build`) |
| Frontend | Svelte em `frontend/`, compilado para `static` e servido pelo próprio backend |

Duas observações:

1. **O Rust existe, mas não está ligado.** `backend-rs` já cobre saúde, login/sessão/senha,
   métricas do sistema, armazenamento, contêineres (listar, logs, ações), catálogo,
   publicação e o fluxo `/api/stream`. O comentário de `backend-rs/src/auth.rs` diz que o
   login é compatível com `app/auth.py` (mesmo `auth.json`, mesmo formato `scrypt$n$r$p$salt$hash`).
   Ou seja, a base de autenticação já é compartilhável entre as duas linguagens.
2. **Python 3.12 na imagem, 3.13 no CI.** Não quebra nada hoje, mas convém alinhar numa etapa própria.

## 2. Classificação do Python atual

### (a) Pode virar Rust sem mudar comportamento

Módulos sem estado próprio ou com lógica pura, cujo resultado pode ser conferido byte a byte
contra a versão Python:

- `metrics.py`, `disk_usage.py`, `host_info.py`, `host_disks.py` (leitura de `smartctl`, `df`)
- `catalog.py`, `image_ref.py`, `compose_images.py`, `compose_check.py`
- `version.py`, `version_notes.py`, `release_notes.py`, `github_release.py`
- `totp.py`, `shortcuts.py`, `home_layout.py`, `home_widgets.py`
- `calendar_ics.py`, `feeds.py`, `weather.py`, `network_diagram.py`
- `history.py` (SQLite), `config_history.py`

Já existe em Rust, falta só paridade de rota: saúde, auth, sistema, armazenamento,
contêineres, catálogo, publicar, stream.

### (b) Fica em Python por dependência ou custo

- `panel_update.py` e `panel_updater.py`: o atualizador do próprio painel. Reescrever o
  mecanismo que troca a versão do painel é o maior risco do projeto. Só muda por último,
  e com a versão antiga ainda capaz de voltar sozinha.
- `alerts.py` com `paho-mqtt` e `notify.py` com `pywebpush`: bibliotecas maduras em Python.
  Em Rust seriam crates novos (rumqttc, web-push). Trocar só se houver motivo concreto.
- `komodo_setup.py`, `kopia.py`, `app_backup.py` (886 linhas): dependem da API do Komodo e do
  Kopia e de muitos casos de borda. Ficam até a API REST deles estar isolada.
- `importer.py`, `infra_apply.py`, `admin_sync.py`: mexem em git, ssh e arquivos de
  configuração. Reescrever sem cobertura de teste aumenta o risco.
- `psycopg`: só se algum módulo ainda usar Postgres diretamente. Confirmar antes de decidir.

### (c) Precisa de API REST própria antes de mexer

Hoje essas áreas dependem de `main.py` e de funções internas. Precisam virar um módulo com
contrato (rota, entrada, saída) antes de qualquer troca de linguagem:

- **Apps** (22 rotas em `/api/apps/*`): controle, atualização, remoção, endereço, rota, opções,
  proteção, backup, dados, ícones, diagnóstico. É o bloco mais pesado.
- **Host** (36 rotas em `/api/host/*`): discos, arquivos, certificados, logs, rede, órfãos,
  armazenamento, união de discos.
- **Arquivos** (`files_api.py`, `files_agent.py`) e **terminal** (WebSocket).
- **Setup, importação e servidores** (`setup`, `import`, `servidores`, `multihost`).
- **Usuários, grupos, permissões** (`access.py`, `users`, `groups`, `credentials`).
- **Widgets e alertas** (`widgets`, `alerts`, `notifications`, `ai`).
- **Komodo, Cloudflare, DNS, Trello, Uptime Kuma**.

## 3. Divisão proposta em módulos com API versionada

Hoje tudo é `/api/...` num só app. A proposta é dividir **por domínio**, mantendo os
caminhos atuais (o painel não muda):

```
app/api/
  auth/        login, sessão, senha, 2FA            -> /api/auth/*
  system/      saúde, métricas, sistema             -> /api/system, /api/health
  host/        discos, arquivos, rede, logs         -> /api/host/*
  apps/        ciclo de vida dos apps               -> /api/apps/*
  containers/  contêineres e stream                 -> /api/containers/*, /api/stream
  files/       arquivos do servidor e terminal      -> /api/files/*, /api/terminal
  setup/       assistente e importação              -> /api/setup/*, /api/import/*
  access/      usuários, grupos, credenciais        -> /api/users, /api/groups, /api/credentials
  home/        widgets, alertas, atalhos, notas     -> /api/widgets, /api/alerts, ...
```

Passos de código, sem trocar linguagem ainda:

1. Cada domínio vira um `APIRouter` do FastAPI em `app/api/<domínio>.py`. `main.py` só monta os routers.
2. Versão de contrato: manter `/api/*` como está e acrescentar `/api/v1/*` como alias
   nas rotas novas. A rota antiga continua até o painel migrar.
3. Gerar um **snapshot do contrato** (OpenAPI em `docs/api-contrato.json`) e comparar em CI.
   Qualquer rota que sumir ou mudar de formato falha o teste.

O painel (Svelte) só fala com `/api`. Desacoplar significa que ele não importa nada do backend,
e o contrato do snapshot é a única fronteira.

## 4. Ordem das etapas

| Etapa | O que muda | Risco | O que testar antes |
|---|---|---|---|
| E0 | Este documento (Fase 1) | nenhum | revisão |
| E1 | Snapshot do contrato OpenAPI em CI | baixo | o snapshot precisa bater com o atual |
| E2 | Separar `main.py` em routers por domínio, mesmos caminhos | médio (muitas linhas) | `tests/test_access.py` (percorre todas as rotas), suíte inteira, snapshot E1 |
| E3 | Alinhar Python do CI e da imagem (3.12 ou 3.13) | baixo | suíte completa nas duas versões |
| E4 | Paridade de teste das 14 rotas do `backend-rs` com a versão Python (JSON igual) | baixo | teste de contrato: mesma entrada, mesma saída |
| E5 | Migrar a área (a) para Rust, uma por vez, atrás do mesmo caminho | médio | teste comparando Python e Rust na mesma requisição |
| E6 | Ligar `Dockerfile.rust` como imagem opcional (variável de ambiente, sem trocar o padrão) | médio | subir a imagem numa VM descartável |
| E7 | Trocar o padrão para Rust só depois de uma release inteira com as duas versões | alto | atualização real no homelab, com volta automática |
| E8 | Áreas (b) e (c), só depois que cada uma tiver API própria e testes | alto | caso a caso |

Nada entra em E5 sem o aval do coordenador (pedido da própria nota de planejamento).

## 5. Riscos principais

- **Atualizador do painel (`panel_update*`)**: se a troca quebrar a atualização, o servidor
  fica preso. Fica por último e precisa de volta automática testada.
- **Sessões e `auth.json`**: os dois backends precisam ler e gravar o mesmo arquivo sem
  trocar formato. A compatibilidade de senha já existe; a de sessão precisa ser conferida.
- **Docker e Komodo**: `bollard` (Rust) e `docker` (Python) falam com o mesmo socket. Comportamento
  de erro e de timeout pode diferir. Conferir em ação real antes de trocar.
- **WebSocket e stream** (`/api/stream`, terminal): o Rust já tem stream; o terminal não.
- **Caminhos de dados**: `VERTICELAB_DATA_DIR`, `VERTICELAB_AUTH_FILE`, `VERTICELAB_SESSIONS_FILE`
  precisam ser respeitados pelas duas versões.
- **Homelab de produção**: só muda por release do próprio VerticeLab, nunca por comando manual.

## 6. O que não quebra o painel

- Caminhos `/api/*` ficam os mesmos em todas as etapas até a troca explícita.
- O frontend continua sendo compilado para `static` e servido pelo backend.
- Nenhuma etapa altera a tela; qualquer mudança visível sai em PR próprio.

## 7. O que não foi conferido neste PR

- Não foi rodada a suíte Python nem o `backend-rs` (só leitura de código).
- Não foi testado contra o Komodo, o Kopia nem a VM real.
- A lista de rotas por domínio é uma contagem pelos prefixos de `main.py`; a lista exata sai
  do snapshot da etapa E1.
- Testes na VM não bloqueiam a entrega: o que não rodou aqui fica registrado no PR.

## 8. Pendências novas por PR

- **Servidores do Komodo, leitura (2026-12-30).** `GET /api/servidores/resumo` (estado, CPU, memória, containers e apps por servidor) está em Python, em `komodo_setup.servers_overview()`. Precisa ser portada para Rust junto com `/api/servidores` e `/api/servidores/containers`, com o mesmo contrato e o mesmo comportamento: servidor fora do ar sai com `online=false` e sem uso; falha na contagem de containers sai como `null`, sem erro.

## 0f. [R10] Leitura de backups por app (estado em 2026-12-31)

Nenhuma rota de backup foi liberada ao Rust nesta etapa. Motivo, rota a rota (`app/backup_api.py`):

- `GET /api/app-backups` (visão geral): lê o estado e a lista de apps, que vem dos contêineres (Docker, `app_folders.by_app`). Falta o porte de `app_folders` (pastas, pausas, mídia). O bloco `status()` vem da fila em memória do Python, que o Rust não enxerga.
- `GET /api/app-backups/status`: job e fila. O job já sai do arquivo `app-backups.json` (`alertas_backup::pausados`), mas a fila só existe em memória no Python. Sem ela, a resposta não tem paridade.
- `GET /api/app-backups/mirror-preview`: mede o destino externo no disco. Fica para depois.
- `GET /api/app-backups/apps/{name}` e `/sizes`: precisam do Kopia (snapshots e tamanhos, pelo container auxiliar sem rede) e do Docker. Sem paridade ao vivo.
- `GET /api/backups` (arquivos `verticelab-*.tar.gz`) continua só no Python; não entrou no escopo.

Limites desta etapa: o serviço `verticelab-rust` não tem leitura de `infra` nem de `/srv/stacks` (ainda pendente de autorização). Sem essas pastas e sem Kopia real, nenhum GET de backup pode ser provado igual ao Python. O segredo da chave de recuperação (`/api/app-backups/recovery-key`) fica fora: é POST, e não será portado sem prova própria.

Próximo passo: portar primeiro a leitura de `app-backups.json` para o GET de estado, com a fila sendo levada para o arquivo junto com o job, e só então liberar `GET /api/app-backups/status` com paridade.
