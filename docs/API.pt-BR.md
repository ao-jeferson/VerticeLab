# Referência da API do VerticeLab

Todas as rotas da API do painel, geradas do contrato OpenAPI (`docs/api-contrato.json`). O Swagger interativo, com esquemas de entrada e saída, fica em `/api/docs` no seu próprio painel, atrás da sessão de administrador; o esquema cru fica em `/api/openapi.json`.

Entre pelo painel antes: rotas `/api/` exigem o cookie `vl_session`, e rotas de administração exigem conta de administrador (401 sem sessão, 403 para conta comum). A coluna Backend mostra quem responde cada rota hoje, porque o painel está migrando de Python para Rust rota a rota, cada uma liberada só com paridade HTTP provada (`scripts/paridade-http.py`).

Versão em inglês: [API.en.md](API.en.md).

## .well known / .well known

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/.well-known/verticelab` | Address Check | Python (porte Rust aguardando paridade) |

## activity history / histórico de atividades

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/activity` | Get Activity | Rust (paridade provada) |

## administration / administração

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/admin/config` | Get Admin Config | Python |
| POST | `/api/admin/config` | Update Admin Config | Python |

## AI connections / conexões de IA

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/ai/connections` | Ai Connections List | Rust (paridade provada) |
| POST | `/api/ai/connections` | Ai Connections Create | Python (porte Rust aguardando paridade) |
| DELETE | `/api/ai/connections/{conn_id}` | Ai Connections Delete | Python (porte Rust aguardando paridade) |
| PUT | `/api/ai/connections/{conn_id}` | Ai Connections Update | Python (porte Rust aguardando paridade) |
| POST | `/api/ai/connections/{conn_id}/check` | Ai Connections Check | Python (porte Rust aguardando paridade) |

## alerts / alertas

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/alerts` | Get Alerts | Python (porte Rust aguardando paridade) |
| POST | `/api/alerts/delete` | Delete Alerts | Python (porte Rust aguardando paridade) |
| GET | `/api/alerts/history` | Get Alert History | Rust (paridade provada) |
| PUT | `/api/alerts/mute` | Mute Alerts | Rust (paridade provada) |
| GET | `/api/alerts/settings` | Get Alert Settings | Rust (paridade provada) |
| PUT | `/api/alerts/settings` | Update Alert Settings | Rust (paridade provada) |

## app backups / cópias dos apps

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/app-backups` | Overview | Python |
| GET | `/api/app-backups/apps/{name}` | Detail | Python (porte Rust aguardando paridade) |
| PUT | `/api/app-backups/apps/{name}` | Update | Python |
| POST | `/api/app-backups/apps/{name}/restore` | Restore | Python (porte Rust aguardando paridade) |
| POST | `/api/app-backups/apps/{name}/run` | Run | Python (porte Rust aguardando paridade) |
| GET | `/api/app-backups/apps/{name}/sizes` | Sizes | Python (porte Rust aguardando paridade) |
| POST | `/api/app-backups/connect` | Connect | Python |
| GET | `/api/app-backups/mirror-preview` | Mirror Preview | Python |
| POST | `/api/app-backups/recovery-key` | Recovery Key | Python |
| POST | `/api/app-backups/schedule` | Schedule | Python |
| PUT | `/api/app-backups/settings` | Settings | Python (porte Rust aguardando paridade) |
| GET | `/api/app-backups/status` | Status | Python (porte Rust aguardando paridade) |

## app updates / atualizações de apps

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/app-updates` | Overview | Python |
| GET | `/api/app-updates/batch` | Batch Overview | Python |
| POST | `/api/app-updates/batch` | Batch Run | Python |
| GET | `/api/app-updates/{name}` | Detail | Python |
| PUT | `/api/app-updates/{name}` | Options | Python |
| POST | `/api/app-updates/{name}/check` | Check | Python |
| POST | `/api/app-updates/{name}/run` | Run | Python |

## apps / apps

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/apps` | List Apps | Python (porte Rust aguardando paridade) |
| POST | `/api/apps/{app_id}/geoblock` | Toggle Geoblock | Python |
| GET | `/api/apps/{app_id}/protection` | App Protection State | Rust (paridade provada) |
| POST | `/api/apps/{app_id}/protection` | Set App Protection | Python |
| POST | `/api/apps/{app_id}/ratelimit` | Toggle Ratelimit | Python |
| GET | `/api/apps/{app_id}/route` | App Route State | Rust (paridade provada) |
| POST | `/api/apps/{app_id}/route` | Set App Route | Python |
| DELETE | `/api/apps/{name}` | Remove App | Python |
| POST | `/api/apps/{name}/action` | App Action | Python |
| GET | `/api/apps/{name}/address` | App Public Address | Python (porte Rust aguardando paridade) |
| GET | `/api/apps/{name}/compose` | App Compose Text | Python (porte Rust aguardando paridade) |
| GET | `/api/apps/{name}/diagnosis` | App Diagnosis View | Python (porte Rust aguardando paridade) |
| GET | `/api/apps/{name}/diagnostico` | App Diagnosis | Python (porte Rust aguardando paridade) |
| GET | `/api/apps/{name}/diff` | App Diff | Python (porte Rust aguardando paridade) |
| POST | `/api/apps/{name}/drift/save` | App Drift Save | Python |
| GET | `/api/apps/{name}/gitops` | App Gitops | Rust (paridade provada) |
| POST | `/api/apps/{name}/history/{direction}` | App History Move | Python |
| GET | `/api/apps/{name}/options` | App Install Options | Python (porte Rust aguardando paridade) |
| POST | `/api/apps/{name}/redeploy` | App Redeploy | Python |
| GET | `/api/apps/{name}/usage` | App Usage | Python (porte Rust aguardando paridade) |
| GET | `/api/apps/{name}/versions` | App Versions | Python (porte Rust aguardando paridade) |
| POST | `/api/apps/{name}/versions/{sha}/apply` | App Apply Version | Python |

## authentication / autenticação

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| POST | `/api/auth/language` | Auth Language | Python |
| POST | `/api/auth/login` | Auth Login | Python |
| POST | `/api/auth/login/totp` | Auth Login Totp | Python |
| POST | `/api/auth/logout` | Auth Logout | Python |
| GET | `/api/auth/me` | Auth Me | Python (porte Rust aguardando paridade) |
| POST | `/api/auth/password` | Auth Password | Python |
| POST | `/api/auth/recover/confirm` | Auth Recover Confirm | Python |
| POST | `/api/auth/recover/request` | Auth Recover Request | Python |
| GET | `/api/auth/totp` | Auth Totp Status | Python |
| POST | `/api/auth/totp/disable` | Auth Totp Disable | Python |
| POST | `/api/auth/totp/enable` | Auth Totp Enable | Python |
| POST | `/api/auth/totp/setup` | Auth Totp Setup | Python |

## single sign-on (Authelia) / login único (Authelia)

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| POST | `/api/authelia/apply` | Authelia Apply | Python (porte Rust aguardando paridade) |
| GET | `/api/authelia/plan` | Authelia Plan | Python (porte Rust aguardando paridade) |

## backups / cópias de segurança

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/backups` | List Backups | Python (porte Rust aguardando paridade) |
| POST | `/api/backups` | Create Backup | Python |
| POST | `/api/backups/restore` | Restore Backup | Python |

## app catalog / catálogo de apps

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/catalog` | Get Catalog | Rust (paridade provada) |
| GET | `/api/catalog/suggestions` | Get Catalog Suggestions | Python (porte Rust aguardando paridade) |
| GET | `/api/catalog/{app_id}` | Get Catalog App | Rust (paridade provada) |

## Cloudflare / Cloudflare

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/cloudflare` | Status | Python (porte Rust aguardando paridade) |
| GET | `/api/cloudflare/address` | Plan | Python |
| POST | `/api/cloudflare/address` | Create | Python |
| POST | `/api/cloudflare/address/auto` | Create Auto | Python |
| POST | `/api/cloudflare/token` | Save | Python |

## containers / contêineres

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/containers` | Get Containers | Rust (paridade provada) |
| POST | `/api/containers/{name}/action` | Container Action | Python (porte Rust aguardando paridade) |
| PUT | `/api/containers/{name}/description` | Put Container Description | Python |
| GET | `/api/containers/{name}/inspect` | Inspect Container | Rust (paridade provada) |
| GET | `/api/containers/{name}/logs` | Get Container Logs | Rust (paridade provada) |

## credentials / credenciais

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/credentials` | Credentials List | Rust (paridade provada) |
| DELETE | `/api/credentials/{name}` | Credentials Delete | Rust (paridade provada) |
| PUT | `/api/credentials/{name}` | Credentials Save | Rust (paridade provada) |
| POST | `/api/credentials/{name}/reveal` | Credentials Reveal | Python (porte Rust aguardando paridade) |

## WebDAV drive / disco WebDAV

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/dav/{name}` | Dav | Rust (paridade provada) |
| HEAD | `/dav/{name}` | Dav | Rust (paridade provada) |
| OPTIONS | `/dav/{name}` | Dav | Rust (paridade provada) |
| PROPFIND | `/dav/{name}` | Dav | Rust (paridade provada) |
| DELETE | `/dav/{name}/{rest}` | Dav | Rust (paridade provada) |
| GET | `/dav/{name}/{rest}` | Dav | Rust (paridade provada) |
| HEAD | `/dav/{name}/{rest}` | Dav | Rust (paridade provada) |
| MKCOL | `/dav/{name}/{rest}` | Dav | Rust (paridade provada) |
| OPTIONS | `/dav/{name}/{rest}` | Dav | Rust (paridade provada) |
| PROPFIND | `/dav/{name}/{rest}` | Dav | Rust (paridade provada) |
| PUT | `/dav/{name}/{rest}` | Dav | Rust (paridade provada) |

## deployments / implantações

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/deploys/{update_id}` | Deploy Status | Python |

## disks / discos

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/disks/smart` | Disks Smart | Rust (paridade provada) |
| POST | `/api/disks/{name}/smart-test` | Disk Smart Test | Python |

## DNS / DNS

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/dns/status` | Get Dns Status | Rust (paridade provada) |

## API documentation / documentação da API

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/docs` | Api Docs Page | Python |

## env / env

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/env` | Env List | Rust (paridade provada) |
| GET | `/api/env/history` | Env History | Rust (paridade provada) |
| GET | `/api/env/history/compare` | Env History Compare | Rust (paridade provada) |
| POST | `/api/env/history/{direction}` | Env History Move | Python (porte Rust aguardando paridade) |
| POST | `/api/env/recreate` | Env Recreate | Python |
| PUT | `/api/env/{key}` | Env Update | Python (porte Rust aguardando paridade) |

## files / arquivos

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/files` | Files List | Python (porte Rust aguardando paridade) |
| GET | `/api/files/content` | Files Read | Python (porte Rust aguardando paridade) |
| PUT | `/api/files/content` | Files Write | Python |
| POST | `/api/files/copy` | Files Copy | Python |
| POST | `/api/files/create` | Files Create | Python |
| POST | `/api/files/delete` | Files Delete | Python |
| POST | `/api/files/delete-many` | Files Delete Many | Python |
| GET | `/api/files/details` | Files Details | Python |
| GET | `/api/files/docker-mounts` | Files Docker Mounts | Python |
| GET | `/api/files/download` | Files Download | Python (porte Rust aguardando paridade) |
| GET | `/api/files/duplicates` | Files Duplicates | Python (porte Rust aguardando paridade) |
| GET | `/api/files/hash` | Files Hash | Python |
| GET | `/api/files/image` | Files Image | Python (porte Rust aguardando paridade) |
| POST | `/api/files/rename` | Files Rename | Python |
| GET | `/api/files/roots` | Files Roots | Python |
| PUT | `/api/files/roots` | Files Set Roots | Python |
| GET | `/api/files/shares` | Files Shares | Python |
| POST | `/api/files/shares` | Files Share Create | Python |
| POST | `/api/files/shares/delete` | Files Share Delete | Python |
| POST | `/api/files/shares/toggle` | Files Share Toggle | Python |
| GET | `/api/files/size` | Files Size | Python (porte Rust aguardando paridade) |
| GET | `/api/files/units` | Files Units | Python |
| PUT | `/api/files/upload` | Files Upload | Python |

## groups / grupos

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/groups` | Groups List | Rust (paridade provada) |
| POST | `/api/groups` | Groups Create | Rust (paridade provada) |
| DELETE | `/api/groups/{name}` | Groups Delete | Rust (paridade provada) |

## health / health

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/health` | Health | Rust (sonda de saúde) |

## history / histórico

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/history` | Get Deploy History | Python (porte Rust aguardando paridade) |

## home integrations / integrações da Home

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/home-integrations` | Home integrations / Integrações da Home | Rust (paridade provada) |
| DELETE | `/api/home-integrations/{kind}` | Remove home integration / Remover integração da Home | Rust (paridade provada) |
| PUT | `/api/home-integrations/{kind}` | Save home integration / Salvar integração da Home | Rust (paridade provada) |
| POST | `/api/home-integrations/{kind}/test` | Test home integration / Testar integração da Home | Rust (paridade provada) |

## home layout / layout do Início

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/home-layout` | Home Layout Get | Rust (paridade provada) |
| PUT | `/api/home-layout` | Home Layout Put | Rust (paridade provada) |

## host / servidor

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/host/admin` | Host Admin State | Python |
| GET | `/api/host/arquivos-orfaos` | Host Orphan Files | Python (porte Rust aguardando paridade) |
| GET | `/api/host/certificados-portas` | Host Certs Ports | Python (porte Rust aguardando paridade) |
| GET | `/api/host/cleanup` | Host Cleanup Preview | Python (porte Rust aguardando paridade) |
| POST | `/api/host/cleanup/run` | Host Cleanup Run | Python (porte Rust aguardando paridade) |
| GET | `/api/host/conferencias` | Host Checks | Python (porte Rust aguardando paridade) |
| GET | `/api/host/disk-usage` | Host Disk Usage | Python |
| POST | `/api/host/disk-usage` | Host Disk Usage Start | Python |
| GET | `/api/host/disk-usage/files` | Host Disk Usage Files | Python |
| GET | `/api/host/docker` | Host Docker Usage | Python (porte Rust aguardando paridade) |
| POST | `/api/host/docker/clean` | Host Docker Clean | Python (porte Rust aguardando paridade) |
| PUT | `/api/host/hostname` | Host Set Hostname | Python (porte Rust aguardando paridade) |
| GET | `/api/host/logs` | Host Logs | Python (porte Rust aguardando paridade) |
| GET | `/api/host/logs-tamanho` | Host Logs Size | Python (porte Rust aguardando paridade) |
| GET | `/api/host/networks` | List Networks | Python (porte Rust aguardando paridade) |
| POST | `/api/host/orphans/delete` | Host Orphan Delete | Python (porte Rust aguardando paridade) |
| GET | `/api/host/panel-update` | Panel Update State | Python |
| POST | `/api/host/panel-update/check` | Panel Update Check | Python |
| POST | `/api/host/panel-update/install` | Panel Update Install | Python |
| POST | `/api/host/power` | Host Power | Python (porte Rust aguardando paridade) |
| GET | `/api/host/release-notes` | Release Notes View | Rust (paridade provada) |
| GET | `/api/host/services` | Host Services | Python (porte Rust aguardando paridade) |
| POST | `/api/host/services/restart` | Host Restart Service | Python (porte Rust aguardando paridade) |
| GET | `/api/host/storage` | Host Storage View | Python (porte Rust aguardando paridade) |
| PUT | `/api/host/timezone` | Host Set Timezone | Python (porte Rust aguardando paridade) |
| GET | `/api/host/tuning` | Host Tuning | Python (porte Rust aguardando paridade) |
| POST | `/api/host/tuning/apply` | Host Tuning Apply | Python (porte Rust aguardando paridade) |
| POST | `/api/host/unify/apply` | Host Unify Apply | Python (porte Rust aguardando paridade) |
| GET | `/api/host/union` | Host Union State | Python |
| GET | `/api/host/union/candidates` | Host Union Candidates | Python |
| POST | `/api/host/union/mount` | Host Union Mount | Python (porte Rust aguardando paridade) |
| POST | `/api/host/union/plan` | Host Union Plan | Python (porte Rust aguardando paridade) |
| POST | `/api/host/union/unmount` | Host Union Unmount | Python (porte Rust aguardando paridade) |
| PUT | `/api/host/updates/automatic` | Host Auto Updates | Python (porte Rust aguardando paridade) |
| POST | `/api/host/updates/check` | Host Check Updates | Python (porte Rust aguardando paridade) |
| POST | `/api/host/updates/install` | Host Install Updates | Python (porte Rust aguardando paridade) |
| GET | `/api/host/volumes` | Host Volumes View | Rust (paridade provada) |

## hosts and host license / hosts e licença de hosts

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/hosts` | Hosts, agent and license / Hosts, agente e licença | Rust (paridade provada) |
| POST | `/api/hosts` | Register tailnet host / Cadastrar host da tailnet | Rust (paridade provada) |
| PUT | `/api/hosts/license` | Save host license / Salvar licença de hosts | Rust (paridade provada) |
| POST | `/api/hosts/license/plan` | Preview host license / Prévia da licença de hosts | Rust (paridade provada) |
| POST | `/api/hosts/plan` | Preview host registration / Prévia do cadastro de host | Rust (paridade provada) |
| DELETE | `/api/hosts/{id}` | Remove host / Remover host | Rust (paridade provada) |
| POST | `/api/hosts/{id}/agent/update` | Update Periphery agent / Atualizar agente Periphery | Rust (paridade provada) |

## import / import

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| POST | `/api/import/apply` | Import Apply | Python |
| DELETE | `/api/import/key` | Import Key Remove | Python (porte Rust aguardando paridade) |
| GET | `/api/import/key` | Import Key Status | Python (porte Rust aguardando paridade) |
| PUT | `/api/import/key` | Import Key Save | Python (porte Rust aguardando paridade) |
| POST | `/api/import/preview` | Import Preview | Python |
| POST | `/api/import/ssh/apply` | Import Ssh Apply | Python |
| POST | `/api/import/ssh/preview` | Import Ssh Preview | Python |

## Komodo / Komodo

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/komodo/stacks` | Get Komodo Stacks | Python (porte Rust aguardando paridade) |
| POST | `/api/komodo/stacks/{name}/deploy` | Deploy Komodo Stack | Python |
| GET | `/api/komodo/status` | Get Komodo Status | Python (porte Rust aguardando paridade) |

## legado / legado

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/legado` | Legacy Index | Python |

## metrics / métricas

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/metrics` | Get Metrics | Rust (paridade provada) |
| GET | `/api/metrics/apps` | Get Apps Metrics | Rust (paridade provada) |
| GET | `/api/metrics/apps/{name}` | Get App Metrics | Rust (paridade provada) |

## network / network

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/network` | Get Network Info | Rust (paridade provada) |
| GET | `/api/network/diagram` | Get Network Diagram | Rust (paridade provada) |
| PUT | `/api/network/diagram` | Put Network Diagram | Rust (paridade provada) |

## notifications / notificações

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/notifications/channels` | Notify Channels | Rust (paridade provada) |
| PUT | `/api/notifications/channels/{channel}` | Notify Update | Rust (paridade provada) |
| GET | `/api/notifications/push/key` | Notify Push Key | Python (porte Rust aguardando paridade) |
| POST | `/api/notifications/push/subscribe` | Notify Push Subscribe | Python (porte Rust aguardando paridade) |
| POST | `/api/notifications/test/{channel}` | Notify Test | Rust (paridade provada) |

## OpenAPI schema / esquema OpenAPI

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/openapi.json` | Api Openapi | Python |

## panel / panel

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/` | Index | Python |
| GET | `/api/panel/routes` | Panel Routes State | Python |
| POST | `/api/panel/routes` | Set Panel Routes | Python |
| GET | `/{path}` | Frontend Fallback | Python |

## publishing / publicação

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| POST | `/api/publish` | Publish App | Python (porte Rust aguardando paridade) |
| POST | `/api/publish/preview` | Preview Publish | Rust (paridade provada) |

## routes / rotas

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/routes` | Get Traefik Routes | Rust (paridade provada) |

## servidores / servidores

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/servidores` | List Servers Route | Python (porte Rust aguardando paridade) |
| POST | `/api/servidores` | Add Server Route | Python (porte Rust aguardando paridade) |
| GET | `/api/servidores/containers` | Remote Containers Route | Python (porte Rust aguardando paridade) |
| GET | `/api/servidores/resumo` | Servers Overview Route | Python (porte Rust aguardando paridade) |
| DELETE | `/api/servidores/{server_ref}` | Remove Server Route | Python (porte Rust aguardando paridade) |

## settings / settings

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/settings/network` | Get Network Settings | Rust (paridade provada) |

## first-run setup / instalação inicial

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/setup/access` | Setup Access | Python (porte Rust aguardando paridade) |
| POST | `/api/setup/account` | Setup Create Account | Python |
| POST | `/api/setup/complete` | Setup Complete | Python |
| POST | `/api/setup/config` | Setup Save Config | Python (porte Rust aguardando paridade) |
| POST | `/api/setup/domain` | Setup Save Domain | Python (porte Rust aguardando paridade) |
| GET | `/api/setup/progress` | Setup Progress | Python |
| GET | `/api/setup/public-address` | Setup Public Address | Python (porte Rust aguardando paridade) |
| POST | `/api/setup/reset` | Setup Reset | Python |
| GET | `/api/setup/status` | Setup Status | Python (porte Rust aguardando paridade) |
| GET | `/api/setup/tunnel` | Setup Tunnel | Python (porte Rust aguardando paridade) |
| POST | `/api/setup/tunnel` | Setup Start Tunnel | Python |

## shortcuts / atalhos

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/shortcuts` | List Shortcuts | Rust (paridade provada) |
| POST | `/api/shortcuts` | Create Shortcut | Rust (paridade provada) |
| DELETE | `/api/shortcuts/{item_id}` | Delete Shortcut | Rust (paridade provada) |

## system status / estado do sistema

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/system` | Get System Metrics | Rust (paridade provada) |
| GET | `/api/system/sensors` | Get System Sensors | Rust (paridade provada) |

## Tailscale host terminal / terminal de hosts Tailscale

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/tailscale/hosts` | Tailnet hosts / Hosts da tailnet | Rust (paridade provada) |
| PUT | `/api/tailscale/hosts/{id}/ssh` | Configure host SSH / Configurar SSH do host | Rust (paridade provada) |
| DELETE | `/api/tailscale/key` | Remove panel SSH key / Remover chave SSH do painel | Rust (paridade provada) |
| PUT | `/api/tailscale/key` | Save panel SSH key / Guardar chave SSH do painel | Rust (paridade provada) |
| POST | `/api/tailscale/key/generate` | Generate panel SSH key / Gerar chave SSH do painel | Rust (paridade provada) |
| GET | `/api/tailscale/sessions` | Terminal sessions / Sessões do terminal | Rust (paridade provada) |

## to-do items / tarefas

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/todos` | Get Todos | Rust (paridade provada) |
| POST | `/api/todos` | Save Todos | Rust (paridade provada) |

## users / usuários

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/users` | Users List | Python |
| POST | `/api/users` | Users Create | Python |
| DELETE | `/api/users/{username}` | Users Delete | Python |

## wallpapers / papéis de parede

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/wallpapers` | Wallpapers List | Rust (paridade provada) |
| POST | `/api/wallpapers` | Wallpapers Upload | Rust (paridade provada) |
| DELETE | `/api/wallpapers/{key}` | Wallpapers Delete | Rust (paridade provada) |
| GET | `/api/wallpapers/{key}` | Wallpapers File | Rust (paridade provada) |

## weather / clima

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/weather` | Get Weather | Rust (paridade provada) |

## widgets / widgets

| Método | Rota | Resumo | Backend hoje |
|---|---|---|---|
| GET | `/api/widgets` | Widgets List | Rust (paridade provada) |
| POST | `/api/widgets` | Widgets Create | Rust (paridade provada) |
| PUT | `/api/widgets/order` | Widgets Order | Rust (paridade provada) |
| GET | `/api/widgets/places` | Widgets Places | Rust (paridade provada) |
| DELETE | `/api/widgets/{widget_id}` | Widgets Delete | Rust (paridade provada) |
| GET | `/api/widgets/{widget_id}/calendar` | Widgets Calendar | Rust (paridade provada) |
| GET | `/api/widgets/{widget_id}/feed` | Widgets Feed | Rust (paridade provada) |
| GET | `/api/widgets/{widget_id}/github` | Widgets Github | Rust (paridade provada) |
| PUT | `/api/widgets/{widget_id}/height` | Widgets Height | Rust (paridade provada) |
| GET | `/api/widgets/{widget_id}/minecraft` | Widgets Minecraft | Rust (paridade provada) |
| PUT | `/api/widgets/{widget_id}/note` | Widgets Note | Rust (paridade provada) |
| PUT | `/api/widgets/{widget_id}/place` | Widgets Place | Rust (paridade provada) |
| GET | `/api/widgets/{widget_id}/rates` | Widgets Rates | Rust (paridade provada) |
| PUT | `/api/widgets/{widget_id}/span` | Widgets Span | Rust (paridade provada) |
| PUT | `/api/widgets/{widget_id}/tasks` | Widgets Tasks | Rust (paridade provada) |
| GET | `/api/widgets/{widget_id}/trello` | Widgets Trello | Rust (paridade provada) |
| GET | `/api/widgets/{widget_id}/uptime-kuma` | Widgets Uptime Kuma | Rust (paridade provada) |
| GET | `/api/widgets/{widget_id}/vikunja` | Widgets Vikunja | Rust (paridade provada) |
| GET | `/api/widgets/{widget_id}/weather` | Widgets Weather | Rust (paridade provada) |
