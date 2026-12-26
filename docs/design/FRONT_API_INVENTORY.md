# VerticeLab — inventário de APIs para o front novo (Fase 0)

Data: 2026-12-24. Fonte: leitura de `app/main.py`, `app/static/index.html` e `frontend/` na `main` (commit `abbac2f2ae3f044e79d5a02e2735ecaa8e9cc59d`).

## Estado atual

- `app/main.py`: FastAPI com sessão obrigatória em `/api/*`, exceto `/api/health`, `/api/auth/login`, `/api/auth/me` e `/api/auth/logout`. Serve o front atual em `/` a partir de `static/index.html` e monta `/static`.
- `app/static/index.html`: front atual em arquivo único (~110 KB), título "VerticeLab — GitOps Command Deck". Funções mapeadas pelos ids e chamadas: login/sessão/troca de senha, dashboard com CPU/RAM/discos, containers com ações, catálogo/loja com busca/categorias/paginação e modal de detalhe/instalação, publicação de stack, rotas Traefik com geoblock/rate limit, Komodo (status/stacks/deploy), rede/DNS, arquivos em `/srv/stacks`, histórico Git, todos, clima, SMART e configuração admin. **Não foi apagado nesta entrega.**
- `frontend/`: Svelte 4.2 + Vite 5, `@sveltejs/vite-plugin-svelte` 4, proxy de dev `/api` para `127.0.0.1:8000`. Antes desta entrega era uma tela única com Tailwind via CDN, dashboard e loja. O novo front remove o CDN e usa CSS próprio com os tokens de `themes/`.

## Rotas reais de `app/main.py`

| Área | Rotas |
|---|---|
| Saúde/admin | `GET /api/health`, `GET/POST /api/admin/config` |
| Auth | `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`, `POST /api/auth/password` |
| Sistema | `GET /api/system` (CPU, RAM, temperatura, discos), `GET /api/disks/smart`, `GET /api/network`, `GET /api/dns/status`, `GET /api/weather` |
| Apps/containers | `GET /api/containers` (nome, imagem, status, stack, redes, url), `POST /api/containers/{name}/action`, `GET /api/containers/{name}/logs`, `GET /api/containers/{name}/inspect`, `WS /ws/terminal/{name}` |
| Rotas | `GET /api/routes` (host, url, healthcheck ok/código, geoblock, rate limit) |
| Loja/publicação | `GET /api/catalog`, `GET /api/catalog/{app_id}`, `POST /api/publish`, `POST /api/apps/{app_id}/ratelimit`, `POST /api/apps/{app_id}/geoblock` |
| Komodo | `GET /api/komodo/status`, `GET /api/komodo/stacks`, `POST /api/komodo/stacks/{name}/deploy` |
| Arquivos (administradores) | `GET /api/files`, `GET`/`PUT /api/files/content`, `POST /api/files/create`, `GET`/`PUT /api/files/roots`, `PUT /api/files/upload`, `GET /api/files/download`, `GET /api/files/image`, `POST /api/files/rename`, `POST /api/files/delete` |
| Histórico | `GET /api/activity`, `GET /api/history` (últimos 15 commits do repositório de stacks) |
| Outros | `GET/POST /api/todos` |

## Tela nova × dado × rota × lacuna

| Tela | Dado necessário | Rota existente | Lacuna |
|---|---|---|---|
| Início (Casa) | apps e estado | `GET /api/containers` | descrição curta e ícone por app instalado não vêm; usa stack/nome |
| Início | saúde e armazenamento | `GET /api/system` | — |
| Início | backup em linguagem simples | nenhuma | **sem API de backup/Kopia**; estado vazio honesto |
| Início/Alertas | alertas acionáveis | derivado de containers, `GET /api/routes`, discos de `/api/system` | sem API de alertas com idade/origem |
| Apps | lista e busca | `GET /api/containers` | ações start/stop/restart existem, mas ficaram fora desta entrega |
| Loja | catálogo e busca | `GET /api/catalog`, `GET /api/catalog/{app_id}` | instalação GitOps nesta interface é Fase 5; `POST /api/publish` existe |
| Detalhe do app | estado, stack, imagem, redes, rota, healthcheck | containers + routes | **sem commit/drift/deploy/rollback por app**; só `/api/history` geral |
| Detalhe do app | backup por app | nenhuma | **sem API**; estado vazio honesto |
| Mais | plataforma e stacks | `GET /api/health`, `GET /api/komodo/stacks` | Komodo pode retornar erro se sem credenciais |
| Alertas | SMART | `GET /api/disks/smart` | depende de smartctl e exposição dos discos |
| Login | sessão | `/api/auth/me`, `/api/auth/login` | troca de senha obrigatória ainda não tem tela no front novo |

## Regras aplicadas

- Nenhum dado inventado: backup, drift, commit por app e restore aparecem como "não configurado/sem API".
- Sem vocabulário de Kubernetes; produto é Docker Compose, Komodo, Traefik e Git.
- Front atual preservado; novo front vive em `frontend/` até provar valor.
