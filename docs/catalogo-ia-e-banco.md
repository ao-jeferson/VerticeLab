# Catálogo: integração com IA e banco obrigatório

Auditoria de 01/01/2027 sobre o catálogo mantido (verticelab-catalogo, cópia em
`app/data/catalogo.json`): 2.271 apps no índice, 650 na Loja (imagem confirmada e
compose pronto), 141 conferidos à mão (`origin: curado`, os homologados), 329 com
imagem conferida (`conferido`) e 180 automáticos sem teste de instalação.

## Onde fica salvo

- Campo `ai` e `defaults.with_postgres` / `defaults.with_redis` / `defaults.db_env`
  na ficha do app no catálogo: carimbados em `app/data/catalogo.json` e, para a
  atualização diária do catálogo não apagar, também em `app/data/catalogo-local.json`,
  mesclado sobre o catálogo baixado em `app/catalog.py` e `backend-rs/src/catalog.rs`.
- No repositório verticelab-catalogo, o mesmo conteúdo deve entrar em
  `fontes/curados.json` (apps curados) e `fontes/imagens.json` (conferidos), e o
  gerador precisa copiar as chaves `ai` (hoje a lista em `gerador/gerar.py` copia
  `description, suggest, defaults, user, screenshots, needs, networks, labels`).
  Pendente de PR lá; até lá o registro local do painel segura a opção.
- Estado por instalação (ligado/desligado, modelo, endereço): etiquetas
  `verticelab.ai.*` no compose publicado no Git, sem segredo. A chave fica só como
  segredo no Komodo (`${NOME:?...}` no compose), nunca no Git nem em log. A chave
  precisa ser cadastrada para o app no ai-gateway (ai.env); o painel não a registra lá.

## Como aparece

- Loja, formulário de instalação: bloco "Integração com IA" só para app com campo
  `ai` no catálogo — ligar/desligar, modelo (rapido/geral/codigo), endereço
  (padrão `http://ai-gateway:8080/v1`) e chave (só `kind: env`).
- Detalhe do app instalado, aba Configuração: o mesmo bloco, reaberto com o estado
  salvo nas etiquetas do compose; publicar aplica ligar/desligar/configurar.
- Textos em pt-BR, inglês e espanhol (`store.ai.*` em `frontend/src/lib/i18n.js`).
- API: `POST /api/publish` e `/api/publish/preview` aceitam `ai` e `with_redis`;
  `GET /api/catalog` e `/api/catalog/{id}` devolvem `ai` e `defaults`;
  `GET /api/apps/{name}/options` devolve `ai_catalog`, `defaults` e o estado `ai`
  lido do compose. Swagger bilíngue pelo contrato existente (`app/api_docs.py`).

## Compatíveis com IA (evidência)

`kind: env` — o painel injeta endpoint, chave e modelo nas variáveis do app:

| App | Origem | Variáveis |
|---|---|---|
| open-webui | curado | `OPENAI_API_BASE_URL`, `OPENAI_API_KEY`, `DEFAULT_MODELS` |
| mealie | curado | `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL` |
| karakeep | conferido | `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `INFERENCE_TEXT_MODEL`, `INFERENCE_IMAGE_MODEL` |
| linkwarden | conferido | `CUSTOM_OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL` |
| librechat | conferido | `OPENAI_REVERSE_PROXY`, `OPENAI_API_KEY`, `OPENAI_MODELS` |

`kind: app` — IA nativa OpenAI-compatível, configurada dentro do app (a tela mostra
o caminho; variável injetada seria ignorada): nextcloud (app integration_openai do
Assistant), trilium-notes (Options → AI / LLM → Custom endpoint), memos
(Settings → AI; não lê mais `OPENAI_*`), blinko (Settings → AI → Custom Provider),
home-assistant (integração de conversa), n8n e flowise (credencial nos fluxos),
affine (Copilot/BYOK no config.json e na tela).

`kind: worker` — paperless-ngx não chama IA sozinho; quem analisa é um worker
separado (paperless-ai, automático no catálogo). `kind: mcp` — anchor-notes expõe
servidor MCP, não consome IA. `kind: provider` — ollama, localai e litellm são
provedores/gateway, não consumidores.

Sem integração nativa conhecida (gateway alcançável não é o app usando IA):
wallabag, archivebox, flatnotes e o restante dos 141 curados. Immich usa ML
próprio, não endpoint OpenAI. Apps fora da Loja (sem compose) e automáticos sem
evidência de variáveis não ganham a opção.

## Banco obrigatório (causa do erro do Nextcloud)

O template do Nextcloud era só imagem, porta e volume: sem banco, o instalador
tentava PostgreSQL em `localhost:5432` e recusava a conexão, deixando configuração
parcial. Correção:

- `defaults.with_postgres: true` força o sidecar `{app}-db` na rede interna, com
  healthcheck `pg_isready`, `depends_on: service_healthy` no app e injeção de
  `POSTGRES_HOST={app}-db`, `POSTGRES_DB`, `POSTGRES_USER` e `POSTGRES_PASSWORD`
  (segredo do Komodo). Nome do banco sem hífen (hífen quebra o CREATE DATABASE),
  mantendo o já publicado quando existe.
- Nextcloud também recebe `NEXTCLOUD_TRUSTED_DOMAINS={host}` dos defaults.
- `defaults.with_redis: true` faz o mesmo com `{app}-redis` (`redis-cli ping`).
- `defaults.db_env` traduz as variáveis próprias do app (`{db_host}`, `{db_name}`,
  `{db_user}`, `{db_password}`, `{redis_host}`); a senha lê a mesma variável
  secreta do banco incluído (`secret_ref` em `app/app_options.py`).
- Validação recusa variável de banco apontando para `localhost`/`127.0.0.1`:
  dentro do container isso é o próprio app.
- Aviso: não republicar pelo painel, antes desta correção estar no servidor, uma
  instalação corrigida à mão (sobrescreve o compose corrigido).

Auditoria dos 141 curados sem defaults: a maioria guarda dados em arquivo/SQLite
no volume (jellyfin, vaultwarden, grafana, gitea, mealie, wallabag, kanboard,
linkding, homebox, metabase/H2, nocodb, photoprism/SQLite etc.). Da mesma classe
do Nextcloud, só o paperless-ngx exigia serviço externo sem defaults: PostgreSQL
e Redis — corrigido com `with_postgres` + `with_redis` + `db_env`
(`PAPERLESS_DB*`, `PAPERLESS_REDIS`). Conferidos/automáticos com `needs`
(PostgreSQL, Redis, MongoDB etc.) já ficam fora da Loja pelo gerador.
