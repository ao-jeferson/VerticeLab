# VerticeLab API reference

Every route of the panel API, generated from the OpenAPI contract (`docs/api-contrato.json`). The interactive Swagger, with request and response schemas, lives at `/api/docs` on your own panel, behind the admin session; the raw schema is at `/api/openapi.json`.

Sign in through the panel first: `/api/` routes need the `vl_session` cookie, and administration routes need an admin account (401 without a session, 403 for a regular account). The Backend column shows who answers each route today, because the panel is migrating from Python to Rust route by route, each one released only with proven HTTP parity (`scripts/paridade-http.py`).

Portuguese version: [API.pt-BR.md](API.pt-BR.md).

## .well known / .well known

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/.well-known/verticelab` | Address Check | Python (Rust port pending parity) |

## activity history / histórico de atividades

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/activity` | Get Activity | Rust (parity proven) |

## administration / administração

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/admin/config` | Get Admin Config | Python |
| POST | `/api/admin/config` | Update Admin Config | Python |

## AI connections / conexões de IA

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/ai/connections` | Ai Connections List | Rust (parity proven) |
| POST | `/api/ai/connections` | Ai Connections Create | Python (Rust port pending parity) |
| DELETE | `/api/ai/connections/{conn_id}` | Ai Connections Delete | Python (Rust port pending parity) |
| PUT | `/api/ai/connections/{conn_id}` | Ai Connections Update | Python (Rust port pending parity) |
| POST | `/api/ai/connections/{conn_id}/check` | Ai Connections Check | Python (Rust port pending parity) |

## alerts / alertas

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/alerts` | Get Alerts | Python (Rust port pending parity) |
| POST | `/api/alerts/delete` | Delete Alerts | Python (Rust port pending parity) |
| GET | `/api/alerts/history` | Get Alert History | Rust (parity proven) |
| PUT | `/api/alerts/mute` | Mute Alerts | Rust (parity proven) |
| GET | `/api/alerts/settings` | Get Alert Settings | Rust (parity proven) |
| PUT | `/api/alerts/settings` | Update Alert Settings | Rust (parity proven) |

## app backups / cópias dos apps

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/app-backups` | Overview | Python |
| GET | `/api/app-backups/apps/{name}` | Detail | Python (Rust port pending parity) |
| PUT | `/api/app-backups/apps/{name}` | Update | Python |
| POST | `/api/app-backups/apps/{name}/restore` | Restore | Python (Rust port pending parity) |
| POST | `/api/app-backups/apps/{name}/run` | Run | Python (Rust port pending parity) |
| GET | `/api/app-backups/apps/{name}/sizes` | Sizes | Python (Rust port pending parity) |
| POST | `/api/app-backups/connect` | Connect | Python |
| GET | `/api/app-backups/mirror-preview` | Mirror Preview | Python |
| POST | `/api/app-backups/recovery-key` | Recovery Key | Python |
| POST | `/api/app-backups/schedule` | Schedule | Python |
| PUT | `/api/app-backups/settings` | Settings | Python (Rust port pending parity) |
| GET | `/api/app-backups/status` | Status | Python (Rust port pending parity) |

## app updates / atualizações de apps

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/app-updates` | Overview | Python |
| GET | `/api/app-updates/batch` | Batch Overview | Python |
| POST | `/api/app-updates/batch` | Batch Run | Python |
| GET | `/api/app-updates/{name}` | Detail | Python |
| PUT | `/api/app-updates/{name}` | Options | Python |
| POST | `/api/app-updates/{name}/check` | Check | Python |
| POST | `/api/app-updates/{name}/run` | Run | Python |

## apps / apps

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/apps` | List Apps | Python (Rust port pending parity) |
| POST | `/api/apps/{app_id}/geoblock` | Toggle Geoblock | Python |
| GET | `/api/apps/{app_id}/protection` | App Protection State | Rust (parity proven) |
| POST | `/api/apps/{app_id}/protection` | Set App Protection | Python |
| POST | `/api/apps/{app_id}/ratelimit` | Toggle Ratelimit | Python |
| GET | `/api/apps/{app_id}/route` | App Route State | Rust (parity proven) |
| POST | `/api/apps/{app_id}/route` | Set App Route | Python |
| DELETE | `/api/apps/{name}` | Remove App | Python |
| POST | `/api/apps/{name}/action` | App Action | Python |
| GET | `/api/apps/{name}/address` | App Public Address | Python (Rust port pending parity) |
| GET | `/api/apps/{name}/compose` | App Compose Text | Python (Rust port pending parity) |
| GET | `/api/apps/{name}/diagnosis` | App Diagnosis View | Python (Rust port pending parity) |
| GET | `/api/apps/{name}/diagnostico` | App Diagnosis | Python (Rust port pending parity) |
| GET | `/api/apps/{name}/diff` | App Diff | Python (Rust port pending parity) |
| POST | `/api/apps/{name}/drift/save` | App Drift Save | Python |
| GET | `/api/apps/{name}/gitops` | App Gitops | Rust (parity proven) |
| POST | `/api/apps/{name}/history/{direction}` | App History Move | Python |
| GET | `/api/apps/{name}/options` | App Install Options | Python (Rust port pending parity) |
| POST | `/api/apps/{name}/redeploy` | App Redeploy | Python |
| GET | `/api/apps/{name}/usage` | App Usage | Python (Rust port pending parity) |
| GET | `/api/apps/{name}/versions` | App Versions | Python (Rust port pending parity) |
| POST | `/api/apps/{name}/versions/{sha}/apply` | App Apply Version | Python |

## authentication / autenticação

| Method | Route | Summary | Backend today |
|---|---|---|---|
| POST | `/api/auth/language` | Auth Language | Python |
| POST | `/api/auth/login` | Auth Login | Python |
| POST | `/api/auth/login/totp` | Auth Login Totp | Python |
| POST | `/api/auth/logout` | Auth Logout | Python |
| GET | `/api/auth/me` | Auth Me | Python (Rust port pending parity) |
| POST | `/api/auth/password` | Auth Password | Python |
| POST | `/api/auth/recover/confirm` | Auth Recover Confirm | Python |
| POST | `/api/auth/recover/request` | Auth Recover Request | Python |
| GET | `/api/auth/totp` | Auth Totp Status | Python |
| POST | `/api/auth/totp/disable` | Auth Totp Disable | Python |
| POST | `/api/auth/totp/enable` | Auth Totp Enable | Python |
| POST | `/api/auth/totp/setup` | Auth Totp Setup | Python |

## single sign-on (Authelia) / login único (Authelia)

| Method | Route | Summary | Backend today |
|---|---|---|---|
| POST | `/api/authelia/apply` | Authelia Apply | Python (Rust port pending parity) |
| GET | `/api/authelia/plan` | Authelia Plan | Python (Rust port pending parity) |

## backups / cópias de segurança

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/backups` | List Backups | Python (Rust port pending parity) |
| POST | `/api/backups` | Create Backup | Python |
| POST | `/api/backups/restore` | Restore Backup | Python |

## app catalog / catálogo de apps

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/catalog` | Get Catalog | Rust (parity proven) |
| GET | `/api/catalog/suggestions` | Get Catalog Suggestions | Python (Rust port pending parity) |
| GET | `/api/catalog/{app_id}` | Get Catalog App | Rust (parity proven) |

## Cloudflare / Cloudflare

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/cloudflare` | Status | Python (Rust port pending parity) |
| GET | `/api/cloudflare/address` | Plan | Python |
| POST | `/api/cloudflare/address` | Create | Python |
| POST | `/api/cloudflare/address/auto` | Create Auto | Python |
| POST | `/api/cloudflare/token` | Save | Python |

## containers / contêineres

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/containers` | Get Containers | Rust (parity proven) |
| POST | `/api/containers/{name}/action` | Container Action | Python (Rust port pending parity) |
| PUT | `/api/containers/{name}/description` | Put Container Description | Python |
| GET | `/api/containers/{name}/inspect` | Inspect Container | Rust (parity proven) |
| GET | `/api/containers/{name}/logs` | Get Container Logs | Rust (parity proven) |

## credentials / credenciais

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/credentials` | Credentials List | Rust (parity proven) |
| DELETE | `/api/credentials/{name}` | Credentials Delete | Rust (parity proven) |
| PUT | `/api/credentials/{name}` | Credentials Save | Rust (parity proven) |
| POST | `/api/credentials/{name}/reveal` | Credentials Reveal | Python (Rust port pending parity) |

## WebDAV drive / disco WebDAV

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/dav/{name}` | Dav | Rust (parity proven) |
| HEAD | `/dav/{name}` | Dav | Rust (parity proven) |
| OPTIONS | `/dav/{name}` | Dav | Rust (parity proven) |
| PROPFIND | `/dav/{name}` | Dav | Rust (parity proven) |
| DELETE | `/dav/{name}/{rest}` | Dav | Rust (parity proven) |
| GET | `/dav/{name}/{rest}` | Dav | Rust (parity proven) |
| HEAD | `/dav/{name}/{rest}` | Dav | Rust (parity proven) |
| MKCOL | `/dav/{name}/{rest}` | Dav | Rust (parity proven) |
| OPTIONS | `/dav/{name}/{rest}` | Dav | Rust (parity proven) |
| PROPFIND | `/dav/{name}/{rest}` | Dav | Rust (parity proven) |
| PUT | `/dav/{name}/{rest}` | Dav | Rust (parity proven) |

## deployments / implantações

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/deploys/{update_id}` | Deploy Status | Python |

## disks / discos

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/disks/smart` | Disks Smart | Rust (parity proven) |
| POST | `/api/disks/{name}/smart-test` | Disk Smart Test | Python |

## DNS / DNS

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/dns/status` | Get Dns Status | Rust (parity proven) |

## API documentation / documentação da API

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/docs` | Api Docs Page | Python |

## env / env

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/env` | Env List | Rust (parity proven) |
| GET | `/api/env/history` | Env History | Rust (parity proven) |
| GET | `/api/env/history/compare` | Env History Compare | Rust (parity proven) |
| POST | `/api/env/history/{direction}` | Env History Move | Python (Rust port pending parity) |
| POST | `/api/env/recreate` | Env Recreate | Python |
| PUT | `/api/env/{key}` | Env Update | Python (Rust port pending parity) |

## files / arquivos

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/files` | Files List | Python (Rust port pending parity) |
| GET | `/api/files/content` | Files Read | Python (Rust port pending parity) |
| PUT | `/api/files/content` | Files Write | Python |
| POST | `/api/files/copy` | Files Copy | Python |
| POST | `/api/files/create` | Files Create | Python |
| POST | `/api/files/delete` | Files Delete | Python |
| POST | `/api/files/delete-many` | Files Delete Many | Python |
| GET | `/api/files/details` | Files Details | Python |
| GET | `/api/files/docker-mounts` | Files Docker Mounts | Python |
| GET | `/api/files/download` | Files Download | Python (Rust port pending parity) |
| GET | `/api/files/duplicates` | Files Duplicates | Python (Rust port pending parity) |
| GET | `/api/files/hash` | Files Hash | Python |
| GET | `/api/files/image` | Files Image | Python (Rust port pending parity) |
| POST | `/api/files/rename` | Files Rename | Python |
| GET | `/api/files/roots` | Files Roots | Python |
| PUT | `/api/files/roots` | Files Set Roots | Python |
| GET | `/api/files/shares` | Files Shares | Python |
| POST | `/api/files/shares` | Files Share Create | Python |
| POST | `/api/files/shares/delete` | Files Share Delete | Python |
| POST | `/api/files/shares/toggle` | Files Share Toggle | Python |
| GET | `/api/files/size` | Files Size | Python (Rust port pending parity) |
| GET | `/api/files/units` | Files Units | Python |
| PUT | `/api/files/upload` | Files Upload | Python |

## groups / grupos

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/groups` | Groups List | Rust (parity proven) |
| POST | `/api/groups` | Groups Create | Rust (parity proven) |
| DELETE | `/api/groups/{name}` | Groups Delete | Rust (parity proven) |

## health / health

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/health` | Health | Rust (health probe) |

## history / histórico

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/history` | Get Deploy History | Python (Rust port pending parity) |

## home integrations / integrações da Home

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/home-integrations` | Home integrations / Integrações da Home | Rust (parity proven) |
| DELETE | `/api/home-integrations/{kind}` | Remove home integration / Remover integração da Home | Rust (parity proven) |
| PUT | `/api/home-integrations/{kind}` | Save home integration / Salvar integração da Home | Rust (parity proven) |
| POST | `/api/home-integrations/{kind}/test` | Test home integration / Testar integração da Home | Rust (parity proven) |

## home layout / layout do Início

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/home-layout` | Home Layout Get | Rust (parity proven) |
| PUT | `/api/home-layout` | Home Layout Put | Rust (parity proven) |

## host / servidor

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/host/admin` | Host Admin State | Python |
| GET | `/api/host/arquivos-orfaos` | Host Orphan Files | Python (Rust port pending parity) |
| GET | `/api/host/certificados-portas` | Host Certs Ports | Python (Rust port pending parity) |
| GET | `/api/host/cleanup` | Host Cleanup Preview | Python (Rust port pending parity) |
| POST | `/api/host/cleanup/run` | Host Cleanup Run | Python (Rust port pending parity) |
| GET | `/api/host/conferencias` | Host Checks | Python (Rust port pending parity) |
| GET | `/api/host/disk-usage` | Host Disk Usage | Python |
| POST | `/api/host/disk-usage` | Host Disk Usage Start | Python |
| GET | `/api/host/disk-usage/files` | Host Disk Usage Files | Python |
| GET | `/api/host/docker` | Host Docker Usage | Python (Rust port pending parity) |
| POST | `/api/host/docker/clean` | Host Docker Clean | Python (Rust port pending parity) |
| PUT | `/api/host/hostname` | Host Set Hostname | Python (Rust port pending parity) |
| GET | `/api/host/logs` | Host Logs | Python (Rust port pending parity) |
| GET | `/api/host/logs-tamanho` | Host Logs Size | Python (Rust port pending parity) |
| GET | `/api/host/networks` | List Networks | Python (Rust port pending parity) |
| POST | `/api/host/orphans/delete` | Host Orphan Delete | Python (Rust port pending parity) |
| GET | `/api/host/panel-update` | Panel Update State | Python |
| POST | `/api/host/panel-update/check` | Panel Update Check | Python |
| POST | `/api/host/panel-update/install` | Panel Update Install | Python |
| POST | `/api/host/power` | Host Power | Python (Rust port pending parity) |
| GET | `/api/host/release-notes` | Release Notes View | Rust (parity proven) |
| GET | `/api/host/services` | Host Services | Python (Rust port pending parity) |
| POST | `/api/host/services/restart` | Host Restart Service | Python (Rust port pending parity) |
| GET | `/api/host/storage` | Host Storage View | Python (Rust port pending parity) |
| PUT | `/api/host/timezone` | Host Set Timezone | Python (Rust port pending parity) |
| GET | `/api/host/tuning` | Host Tuning | Python (Rust port pending parity) |
| POST | `/api/host/tuning/apply` | Host Tuning Apply | Python (Rust port pending parity) |
| POST | `/api/host/unify/apply` | Host Unify Apply | Python (Rust port pending parity) |
| GET | `/api/host/union` | Host Union State | Python |
| GET | `/api/host/union/candidates` | Host Union Candidates | Python |
| POST | `/api/host/union/mount` | Host Union Mount | Python (Rust port pending parity) |
| POST | `/api/host/union/plan` | Host Union Plan | Python (Rust port pending parity) |
| POST | `/api/host/union/unmount` | Host Union Unmount | Python (Rust port pending parity) |
| PUT | `/api/host/updates/automatic` | Host Auto Updates | Python (Rust port pending parity) |
| POST | `/api/host/updates/check` | Host Check Updates | Python (Rust port pending parity) |
| POST | `/api/host/updates/install` | Host Install Updates | Python (Rust port pending parity) |
| GET | `/api/host/volumes` | Host Volumes View | Rust (parity proven) |

## hosts and host license / hosts e licença de hosts

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/hosts` | Hosts, agent and license / Hosts, agente e licença | Rust (parity proven) |
| POST | `/api/hosts` | Register tailnet host / Cadastrar host da tailnet | Rust (parity proven) |
| PUT | `/api/hosts/license` | Save host license / Salvar licença de hosts | Rust (parity proven) |
| POST | `/api/hosts/license/plan` | Preview host license / Prévia da licença de hosts | Rust (parity proven) |
| POST | `/api/hosts/plan` | Preview host registration / Prévia do cadastro de host | Rust (parity proven) |
| DELETE | `/api/hosts/{id}` | Remove host / Remover host | Rust (parity proven) |
| POST | `/api/hosts/{id}/agent/update` | Update Periphery agent / Atualizar agente Periphery | Rust (parity proven) |

## import / import

| Method | Route | Summary | Backend today |
|---|---|---|---|
| POST | `/api/import/apply` | Import Apply | Python |
| DELETE | `/api/import/key` | Import Key Remove | Python (Rust port pending parity) |
| GET | `/api/import/key` | Import Key Status | Python (Rust port pending parity) |
| PUT | `/api/import/key` | Import Key Save | Python (Rust port pending parity) |
| POST | `/api/import/preview` | Import Preview | Python |
| POST | `/api/import/ssh/apply` | Import Ssh Apply | Python |
| POST | `/api/import/ssh/preview` | Import Ssh Preview | Python |

## Komodo / Komodo

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/komodo/stacks` | Get Komodo Stacks | Python (Rust port pending parity) |
| POST | `/api/komodo/stacks/{name}/deploy` | Deploy Komodo Stack | Python |
| GET | `/api/komodo/status` | Get Komodo Status | Python (Rust port pending parity) |

## legado / legado

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/legado` | Legacy Index | Python |

## metrics / métricas

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/metrics` | Get Metrics | Rust (parity proven) |
| GET | `/api/metrics/apps` | Get Apps Metrics | Rust (parity proven) |
| GET | `/api/metrics/apps/{name}` | Get App Metrics | Rust (parity proven) |

## network / network

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/network` | Get Network Info | Rust (parity proven) |
| GET | `/api/network/diagram` | Get Network Diagram | Rust (parity proven) |
| PUT | `/api/network/diagram` | Put Network Diagram | Rust (parity proven) |

## notifications / notificações

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/notifications/channels` | Notify Channels | Rust (parity proven) |
| PUT | `/api/notifications/channels/{channel}` | Notify Update | Rust (parity proven) |
| GET | `/api/notifications/push/key` | Notify Push Key | Python (Rust port pending parity) |
| POST | `/api/notifications/push/subscribe` | Notify Push Subscribe | Python (Rust port pending parity) |
| POST | `/api/notifications/test/{channel}` | Notify Test | Rust (parity proven) |

## OpenAPI schema / esquema OpenAPI

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/openapi.json` | Api Openapi | Python |

## panel / panel

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/` | Index | Python |
| GET | `/api/panel/routes` | Panel Routes State | Python |
| POST | `/api/panel/routes` | Set Panel Routes | Python |
| GET | `/{path}` | Frontend Fallback | Python |

## publishing / publicação

| Method | Route | Summary | Backend today |
|---|---|---|---|
| POST | `/api/publish` | Publish App | Python (Rust port pending parity) |
| POST | `/api/publish/preview` | Preview Publish | Rust (parity proven) |

## routes / rotas

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/routes` | Get Traefik Routes | Rust (parity proven) |

## servidores / servidores

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/servidores` | List Servers Route | Python (Rust port pending parity) |
| POST | `/api/servidores` | Add Server Route | Python (Rust port pending parity) |
| GET | `/api/servidores/containers` | Remote Containers Route | Python (Rust port pending parity) |
| GET | `/api/servidores/resumo` | Servers Overview Route | Python (Rust port pending parity) |
| DELETE | `/api/servidores/{server_ref}` | Remove Server Route | Python (Rust port pending parity) |

## settings / settings

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/settings/network` | Get Network Settings | Rust (parity proven) |

## first-run setup / instalação inicial

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/setup/access` | Setup Access | Python (Rust port pending parity) |
| POST | `/api/setup/account` | Setup Create Account | Python |
| POST | `/api/setup/complete` | Setup Complete | Python |
| POST | `/api/setup/config` | Setup Save Config | Python (Rust port pending parity) |
| POST | `/api/setup/domain` | Setup Save Domain | Python (Rust port pending parity) |
| GET | `/api/setup/progress` | Setup Progress | Python |
| GET | `/api/setup/public-address` | Setup Public Address | Python (Rust port pending parity) |
| POST | `/api/setup/reset` | Setup Reset | Python |
| GET | `/api/setup/status` | Setup Status | Python (Rust port pending parity) |
| GET | `/api/setup/tunnel` | Setup Tunnel | Python (Rust port pending parity) |
| POST | `/api/setup/tunnel` | Setup Start Tunnel | Python |

## shortcuts / atalhos

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/shortcuts` | List Shortcuts | Rust (parity proven) |
| POST | `/api/shortcuts` | Create Shortcut | Rust (parity proven) |
| DELETE | `/api/shortcuts/{item_id}` | Delete Shortcut | Rust (parity proven) |

## system status / estado do sistema

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/system` | Get System Metrics | Rust (parity proven) |
| GET | `/api/system/sensors` | Get System Sensors | Rust (parity proven) |

## Tailscale host terminal / terminal de hosts Tailscale

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/tailscale/hosts` | Tailnet hosts / Hosts da tailnet | Rust (parity proven) |
| PUT | `/api/tailscale/hosts/{id}/ssh` | Configure host SSH / Configurar SSH do host | Rust (parity proven) |
| DELETE | `/api/tailscale/key` | Remove panel SSH key / Remover chave SSH do painel | Rust (parity proven) |
| PUT | `/api/tailscale/key` | Save panel SSH key / Guardar chave SSH do painel | Rust (parity proven) |
| POST | `/api/tailscale/key/generate` | Generate panel SSH key / Gerar chave SSH do painel | Rust (parity proven) |
| GET | `/api/tailscale/sessions` | Terminal sessions / Sessões do terminal | Rust (parity proven) |

## to-do items / tarefas

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/todos` | Get Todos | Rust (parity proven) |
| POST | `/api/todos` | Save Todos | Rust (parity proven) |

## users / usuários

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/users` | Users List | Python |
| POST | `/api/users` | Users Create | Python |
| DELETE | `/api/users/{username}` | Users Delete | Python |

## wallpapers / papéis de parede

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/wallpapers` | Wallpapers List | Rust (parity proven) |
| POST | `/api/wallpapers` | Wallpapers Upload | Rust (parity proven) |
| DELETE | `/api/wallpapers/{key}` | Wallpapers Delete | Rust (parity proven) |
| GET | `/api/wallpapers/{key}` | Wallpapers File | Rust (parity proven) |

## weather / clima

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/weather` | Get Weather | Rust (parity proven) |

## widgets / widgets

| Method | Route | Summary | Backend today |
|---|---|---|---|
| GET | `/api/widgets` | Widgets List | Rust (parity proven) |
| POST | `/api/widgets` | Widgets Create | Rust (parity proven) |
| PUT | `/api/widgets/order` | Widgets Order | Rust (parity proven) |
| GET | `/api/widgets/places` | Widgets Places | Rust (parity proven) |
| DELETE | `/api/widgets/{widget_id}` | Widgets Delete | Rust (parity proven) |
| GET | `/api/widgets/{widget_id}/calendar` | Widgets Calendar | Rust (parity proven) |
| GET | `/api/widgets/{widget_id}/feed` | Widgets Feed | Rust (parity proven) |
| GET | `/api/widgets/{widget_id}/github` | Widgets Github | Rust (parity proven) |
| PUT | `/api/widgets/{widget_id}/height` | Widgets Height | Rust (parity proven) |
| GET | `/api/widgets/{widget_id}/minecraft` | Widgets Minecraft | Rust (parity proven) |
| PUT | `/api/widgets/{widget_id}/note` | Widgets Note | Rust (parity proven) |
| PUT | `/api/widgets/{widget_id}/place` | Widgets Place | Rust (parity proven) |
| GET | `/api/widgets/{widget_id}/rates` | Widgets Rates | Rust (parity proven) |
| PUT | `/api/widgets/{widget_id}/span` | Widgets Span | Rust (parity proven) |
| PUT | `/api/widgets/{widget_id}/tasks` | Widgets Tasks | Rust (parity proven) |
| GET | `/api/widgets/{widget_id}/trello` | Widgets Trello | Rust (parity proven) |
| GET | `/api/widgets/{widget_id}/uptime-kuma` | Widgets Uptime Kuma | Rust (parity proven) |
| GET | `/api/widgets/{widget_id}/vikunja` | Widgets Vikunja | Rust (parity proven) |
| GET | `/api/widgets/{widget_id}/weather` | Widgets Weather | Rust (parity proven) |
