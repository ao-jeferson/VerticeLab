# Inventário de app/ (Python) para a limpeza

[claude][Limpeza] Só inventário: nenhum arquivo de app/ foi removido. Gerado em 2027-01-01 a partir de origin/feat/extincao-python.

Regra: um arquivo só sai quando nenhum outro módulo do Python o importa, a rota que ele atende já responde no Rust com paridade, e o teste Python tem equivalente Rust com CI verde.

| Arquivo | Importado por (módulos, sem testes) | Testes Python |
|---|---|---|
| `app/access.py` | 1 | 0 |
| `app/admin_sync.py` | 7 | 1 |
| `app/ai_connections.py` | 1 | 1 |
| `app/ai_providers.py` | 2 | 0 |
| `app/alerts.py` | 1 | 0 |
| `app/api_docs.py` | 1 | 0 |
| `app/app_address.py` | 1 | 0 |
| `app/app_backup.py` | 5 | 0 |
| `app/app_control.py` | 2 | 0 |
| `app/app_data.py` | 4 | 0 |
| `app/app_description.py` | 1 | 1 |
| `app/app_diagnosis.py` | 1 | 1 |
| `app/app_folders.py` | 2 | 0 |
| `app/app_icons.py` | 1 | 0 |
| `app/app_login.py` | 1 | 1 |
| `app/app_options.py` | 7 | 0 |
| `app/app_problems.py` | 2 | 0 |
| `app/app_protection.py` | 1 | 0 |
| `app/app_removal.py` | 3 | 1 |
| `app/app_route.py` | 1 | 0 |
| `app/app_update.py` | 2 | 1 |
| `app/auth.py` | 2 | 0 |
| `app/avaliador.py` | 1 | 0 |
| `app/backup_api.py` | 1 | 0 |
| `app/calendar_ics.py` | 2 | 0 |
| `app/catalog.py` | 1 | 0 |
| `app/cloudflare.py` | 1 | 0 |
| `app/cloudflare_api.py` | 1 | 0 |
| `app/compose_check.py` | 1 | 0 |
| `app/compose_images.py` | 1 | 0 |
| `app/config_history.py` | 1 | 0 |
| `app/config_restore.py` | 1 | 0 |
| `app/credentials.py` | 4 | 1 |
| `app/deploys.py` | 1 | 0 |
| `app/disk_usage.py` | 5 | 1 |
| `app/feeds.py` | 3 | 0 |
| `app/file_shares.py` | 1 | 1 |
| `app/files_agent.py` | 0 | 0 |
| `app/files_api.py` | 1 | 0 |
| `app/github_release.py` | 3 | 1 |
| `app/history.py` | 2 | 0 |
| `app/home_layout.py` | 1 | 0 |
| `app/home_widgets.py` | 2 | 0 |
| `app/host_admin.py` | 5 | 1 |
| `app/host_certs.py` | 2 | 1 |
| `app/host_checks.py` | 2 | 0 |
| `app/host_disks.py` | 4 | 0 |
| `app/host_files.py` | 3 | 0 |
| `app/host_helper.py` | 13 | 0 |
| `app/host_info.py` | 2 | 0 |
| `app/host_logs.py` | 2 | 0 |
| `app/host_net.py` | 3 | 0 |
| `app/host_orphans.py` | 2 | 0 |
| `app/host_storage.py` | 1 | 0 |
| `app/host_union.py` | 2 | 1 |
| `app/image_ref.py` | 4 | 0 |
| `app/importer.py` | 1 | 1 |
| `app/infra_apply.py` | 5 | 1 |
| `app/komodo_cliente.py` | 2 | 0 |
| `app/komodo_setup.py` | 2 | 0 |
| `app/kopia.py` | 3 | 0 |
| `app/main.py` | 0 | 0 |
| `app/metrics.py` | 1 | 0 |
| `app/minecraft.py` | 2 | 0 |
| `app/multihost.py` | 1 | 1 |
| `app/network_diagram.py` | 1 | 1 |
| `app/notify.py` | 1 | 0 |
| `app/panel_routes.py` | 3 | 1 |
| `app/panel_update.py` | 2 | 1 |
| `app/panel_updater.py` | 0 | 0 |
| `app/rates.py` | 2 | 0 |
| `app/registry.py` | 2 | 0 |
| `app/release_notes.py` | 2 | 1 |
| `app/safe_fetch.py` | 1 | 1 |
| `app/setup_store.py` | 2 | 0 |
| `app/shortcuts.py` | 2 | 0 |
| `app/suggestions.py` | 1 | 0 |
| `app/terminal.py` | 1 | 0 |
| `app/totp.py` | 1 | 0 |
| `app/trello.py` | 3 | 1 |
| `app/update_api.py` | 1 | 0 |
| `app/uptime_kuma.py` | 2 | 0 |
| `app/version.py` | 3 | 1 |
| `app/version_notes.py` | 1 | 0 |
| `app/vikunja.py` | 2 | 0 |
| `app/wallpapers.py` | 1 | 0 |
| `app/weather.py` | 2 | 0 |
| `app/weekly_summary.py` | 1 | 0 |
| `app/api/clima.py` | 0 | 0 |
| `app/api/deps.py` | 0 | 0 |
| `app/api/dns.py` | 0 | 0 |
| `app/api/host.py` | 0 | 5 |
| `app/api/inicio.py` | 0 | 0 |
| `app/api/komodo.py` | 0 | 1 |
| `app/api/widgets.py` | 0 | 0 |

Rotas: `app/main.py` tem 137 decoradores de rota. Do plano, 32 de 232 rotas têm caminho no Rust (docs/PLANO-API-RUST.md, seção 0c).

Falta para remover qualquer arquivo: portar as rotas que o usam, provar paridade e trocar o padrão para o Rust (o CLAUDE.md exige antes a prova de atualização automática e volta automática).
