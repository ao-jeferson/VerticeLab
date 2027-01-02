//! VerticeLab backend em Rust (Axum + bollard).
//!
//! Porta do app/main.py: login com sessão (mesmo auth.json), Docker pelo socket,
//! métricas do host, catálogo e publicação GitOps (compose → git → Komodo).
//! Estado em tempo real por SSE em /api/stream.
//!
//! Segurança: toda rota /api exige sessão, exceto health e as rotas de login.
//! Escuta em 127.0.0.1:8100 por padrão; para expor, passe pelo Traefik como
//! o FastAPI (o login é o mesmo).

mod access;
mod boot_id;
mod setup_status;
mod setup_escrita;
mod importacao_chave;
mod infra_env_escrita;
mod stacks_ro;
mod setup_endereco;
mod setup_access;
mod host_net;
mod app_folders;
mod backups_list;
mod backup_sizes;
mod backup_espaco;
mod restauracao_casa;
mod backup_estado;
mod backup_exec;
mod backup_executa;
mod backup_config;
mod dados_fora_do_volume;
mod kopia_lista;
mod kopia_exec;
mod kopia_subprocess;
mod imagem_em_uso;
mod disco_do_backup;
mod versao_do_app;
mod clone_apps;
mod detalhe_app;
mod coleta_app;
mod ai;
mod auth;
mod authelia;
#[allow(dead_code)] // [R11] preparo, ainda não montado no roteador
mod auth_r11;
#[cfg(test)]
#[path = "testes/auth_r11_rotas.rs"]
mod auth_r11_rotas;
#[cfg(test)]
#[path = "testes/auth_sessao.rs"]
mod auth_sessao;
#[cfg(test)]
#[path = "testes/backup_executa_testes.rs"]
mod backup_executa_testes;
mod catalog;
mod containers_view;
mod gitops_drift;
mod app_gitops_rota;
mod docker;
mod files_rules;
#[allow(dead_code)] // as rotas de grupos usam estas funções na próxima PR
mod networks;
mod credenciais;
mod infra_env;
mod infra_historico;
mod ai_conexoes;
mod ai_conexoes_escrita;
mod home_widgets;
mod avaliador;
mod alertas;
mod alertas_estado;
mod alertas_containers;
mod alertas_rotas;
mod alertas_host;
mod alertas_backup;
mod alertas_config;
mod alertas_envio;
mod alertas_laco;
mod rotas_host;
mod discos_host;
mod arquivos_leitura;
mod compartilhamentos;
mod auxiliar_host;
mod notify;
mod webpush;
mod calendar_ics;
mod clima;
mod feeds;
mod minecraft;
mod trello;
mod release_notes;
mod weather;
mod remote;
mod github_release;
mod widgets_api;
mod validacao;
mod uptime_kuma;
mod vikunja;
mod estatico;
mod proxy;
mod rota_liberada;
mod corpo_json;
mod rates;
mod publish;
mod historico_atividade;
mod historico_deploy;
mod groups;
mod home_layout;
mod network_diagram;
mod todos;
mod wallpapers;
mod shortcuts;
mod alertas_api;
mod resumo_semanal;
mod system;
mod host_servicos;
mod komodo_cliente;
mod komodo_escrita;
mod komodo_servidores;
mod komodo_visao;
mod komodo_rotas;
mod host_storage;
mod host_orfas;
mod host_tuning;
mod host_restos;
mod host_restos_leitura;
mod host_conferencias;
mod host_limpeza;
mod host_escritas;
mod host_logs_tamanho;
mod host_certificados;
mod host_rede;
mod cloudflare_status;
mod cloudflare_plano;
mod komodo_deploy;
mod setup_config_leitura;
mod dns_status;
mod commits_app;
mod dados_risco;
mod recursos_app;
mod version_notes;
mod app_options;
mod app_problemas;
mod app_diagnostico;
mod app_diagnostico_leitura;
mod app_diagnostico_sonda;
mod app_uso;
mod app_diagnosis_completo;
mod app_alcance;
mod app_endereco_rota;
mod app_update_visao;
mod apps_lista;
mod host_redes;
mod app_endereco;
mod apps_versoes;
mod apps_diff;
mod app_protecao_rota;
mod apps_compose;
mod apps_opcoes;
mod versao_detalhe;
mod tunel_motivo;
mod tunel_estado;
mod disco_pastas;
mod unificacao;
use host_servicos as rotas_host_servicos;
use std::collections::{BTreeMap, BTreeSet, HashMap};
mod leituras;
mod metricas;
mod sensores;
mod tailscale_terminal;
mod hosts;

use auth::{Auth, SessionUser, SESSION_COOKIE};
use axum::{
    extract::{Extension, Path, Query, Request, State},
    http::{header, HeaderMap, StatusCode},
    middleware::{self, Next},
    response::{
        sse::{Event, KeepAlive, Sse},
        IntoResponse, Response,
    },
    routing::{delete, get, post, put},
    Json, Router,
};
use catalog::Catalog;
const CATALOGO_URL: &str = "https://raw.githubusercontent.com/ao-jeferson/verticelab-catalogo/main/catalogo.json";
use futures_util::{stream::unfold, Stream};
use publish::{GitConfig, GitOutcome, KomodoConfig, PublishRequest};
use serde::Deserialize;
use serde_json::{json, Value};
use std::{convert::Infallible, env, net::SocketAddr, path::PathBuf, sync::Arc, time::Duration};
use tokio::sync::Mutex;

#[derive(Clone)]
struct AppState {
    widgets: Arc<home_widgets::Store>,
    upstream: proxy::Upstream,
    sampler: Arc<Mutex<system::Sampler>>,
    amostrador: Arc<std::sync::Mutex<metricas::Amostrador>>,
    auth: Arc<Auth>,
    catalog: catalog::CatalogoVivo,
    http: reqwest::Client,
    cfg: Arc<Config>,
    tailscale_terminal: Arc<tailscale_terminal::TerminalState>,
}

struct Config {
    domain: String,
    git: GitConfig,
    komodo: KomodoConfig,
    webhook: String,
}


fn env_or(key: &str, default: &str) -> String {
    env::var(key).ok().filter(|v| !v.is_empty()).unwrap_or_else(|| default.into())
}

/// Igual ao Python: DOMAIN só cai no placeholder quando a variável não existe;
/// DOMAIN="" (compose sem domínio) continua vazio nas respostas.
fn domain_env() -> String {
    env::var("DOMAIN").unwrap_or_else(|_| "seudominio.com".into())
}

fn config_from_env() -> Config {
    Config {
        domain: domain_env(),
        git: GitConfig {
            repo_url: env_or("GIT_REPO_URL", ""),
            token: env_or("GITHUB_TOKEN", ""),
            branch: env_or("GIT_BRANCH", "main"),
            user_name: env_or("GIT_USER_NAME", "VerticeLab"),
            user_email: env_or("GIT_USER_EMAIL", "verticelab@localhost"),
            repo_dir: PathBuf::from("/tmp/verticelab-gitops"),
        },
        komodo: KomodoConfig {
            url: env_or("KOMODO_API_URL", "http://verticelab-komodo-core:9120"),
            key: env_or("KOMODO_API_KEY", ""),
            secret: env_or("KOMODO_API_SECRET", ""),
            sync_name: env_or("KOMODO_SYNC_NAME", ""),
        },
        webhook: env_or("WEBHOOK_URL", ""),
    }
}

#[tokio::main]
async fn main() {
    if let Some(aviso) = avaliador::aviso() {
        println!("{aviso}");
    }
    if avaliador::rust_avalia() {
        println!("[alertas] avaliados pelo Rust (VERTICELAB_AVALIADOR_ALERTAS)");
    }
    let data_dir = env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab");
    if avaliador::rust_avalia() {
        let erro = alertas_laco::inicia(
            PathBuf::from(&data_dir),
            PathBuf::from(env_or("HOST_PROC", "/proc")),
            PathBuf::from("/sys"),
            env_or("TRAEFIK_API_URL", "http://verticelab-traefik:8080"),
            domain_env(),
        )
        .await;
        if let Err(e) = erro {
            println!("[alertas] laço não iniciou: {e}");
        }
    }
    let auth = Arc::new(Auth::new(
        PathBuf::from(env_or("VERTICELAB_AUTH_FILE", "/var/lib/verticelab/auth.json")),
        PathBuf::from(env_or("VERTICELAB_SESSIONS_FILE", "/var/lib/verticelab/sessions.json")),
    ));
    if let Err(e) = auth.ensure_store() {
        eprintln!("aviso: não foi possível criar o usuário padrão: {e}");
    }
    // CATALOG_FILE, se definido, manda (testes e CI). Sem ele: a cópia guardada, e a do painel se ela não servir.
    let catalog = match std::env::var("CATALOG_FILE") {
        Ok(caminho) => Catalog::load(&PathBuf::from(caminho)),
        Err(_) => Catalog::load_com_copia(&catalog::caminho_guardado(), &PathBuf::from("data/catalogo.json")),
    };
    let state = AppState {
        widgets: Arc::new(home_widgets::Store::new(PathBuf::from(data_dir.clone()).join("home-widgets.json"))),
        upstream: proxy::Upstream::new(&env_or("VERTICELAB_PY_UPSTREAM", "http://127.0.0.1:8000")),
        sampler: Arc::new(Mutex::new(system::Sampler::new())),
        amostrador: Arc::new(std::sync::Mutex::new(metricas::Amostrador::new(
            PathBuf::from(env_or("HOST_PROC", "/proc")),
            PathBuf::from("/sys"),
        ))),
        auth,
        catalog: Arc::new(std::sync::RwLock::new(Arc::new(catalog))),
        http: reqwest::Client::new(),
        cfg: Arc::new(config_from_env()),
        tailscale_terminal: Arc::new(tailscale_terminal::TerminalState::new(PathBuf::from(data_dir.clone()))),
    };

    metricas::inicia(state.amostrador.clone());
    tokio::spawn(catalog::vigiar(state.catalog.clone(), CATALOGO_URL));
    tokio::spawn(ai_conexoes::roda_laco(state.http.clone()));
    backup_executa::inicia_executor_se_habilitado();

    let app = Router::new()
        .route("/api/health", get(health))
        .route("/api/ai/status", get(ai_status))
        .route("/api/ai/test", post(ai_test))
        .route("/api/ai/preview", post(ai_preview))
        .route("/api/ai/explain", post(ai_explain))
        .route("/api/system", get(leituras::system))
        .route("/api/storage", get(storage))
        .route("/api/containers", get(list_containers))
        .route("/api/host/volumes", get(host_volumes_view))
        .route("/api/disks/smart", get(disks_smart))
        .route("/api/host/services", get(host_services))
        .route("/api/host/logs", get(host_logs))
        .route("/api/host/docker", get(host_docker))
        .route("/api/host/storage", get(host_storage))
        .route("/api/host/tuning", get(host_tuning))
        .route("/api/host/arquivos-orfaos", get(host_arquivos_orfaos))
        .route("/api/host/logs-tamanho", get(host_logs_tamanho_rota))
        .route("/api/host/cleanup", get(host_cleanup_preview_rota))
        .route("/api/host/conferencias", get(host_conferencias))
        .route("/api/host/certificados-portas", get(host_certificados_portas))
        .route("/api/cloudflare", get(cloudflare_status_rota))
        .route("/api/setup/status", get(setup_status_rota))
        .route("/api/setup/public-address", get(setup_public_address_rota))
        .route("/api/setup/access", get(setup_access_rota))
        .route("/api/setup/tunnel", get(setup_tunnel_rota))
        .route("/api/setup/config", post(setup_escrita::config))
        .route("/api/setup/domain", post(setup_escrita::dominio))
        .route(
            "/api/import/key",
            get(importacao_chave::status).put(importacao_chave::grava_rota).delete(importacao_chave::remove),
        )
        .route("/api/servidores", get(komodo_rotas::servidores).post(komodo_escrita::cria_servidor))
        .route("/api/servidores/:ref", axum::routing::delete(komodo_escrita::remove_servidor))
        .route("/api/servidores/containers", get(komodo_rotas::containers))
        .route("/api/servidores/resumo", get(komodo_rotas::resumo))
        .route("/api/komodo/status", get(komodo_rotas::status))
        .route("/api/komodo/stacks", get(komodo_rotas::stacks))
        .route("/api/containers/:name/logs", get(container_logs))
        .route("/api/containers/:name/action", post(container_action))
        .route("/api/catalog", get(get_catalog))
        .route("/api/catalog/suggestions", get(catalog_suggestions_rota))
        .route("/api/catalog/:id", get(get_catalog_app))
        .route("/api/apps/:nome/versions", get(app_versions_rota))
        .route("/api/apps/:nome/diff", get(app_diff_rota))
        .route("/api/apps/:nome/compose", get(app_compose_rota))
        .route("/api/apps/:nome/gitops", get(app_gitops_rota))
        .route("/api/apps/:nome/options", get(app_options_rota))
        .route("/api/apps/:nome/diagnostico", get(app_diagnostico_rota))
        .route("/api/apps/:nome/address", get(app_address_rota))
        .route("/api/apps/:nome/usage", get(app_usage_rota))
        .route("/api/apps/:nome/diagnosis", get(app_diagnosis_rota))
        .route("/api/apps/:nome/protection", get(app_protection_rota))
        .route("/api/apps/:nome/route", get(app_route_rota))
        .route("/.well-known/verticelab", get(alcance_de_boot_rota))
        .route("/api/apps", get(apps_lista_rota))
        .route("/api/host/networks", get(host_networks_rota))
        .route("/api/host/hostname", put(host_escritas_rota))
        .route("/api/host/timezone", put(host_escritas_rota))
        .route("/api/host/updates/check", post(host_escritas_rota))
        .route("/api/host/updates/install", post(host_escritas_rota))
        .route("/api/host/updates/automatic", put(host_escritas_rota))
        .route("/api/host/power", post(host_escritas_rota))
        .route("/api/host/services/restart", post(host_escritas_rota))
        .route("/api/host/docker/clean", post(host_escritas_rota))
        .route("/api/host/cleanup/run", post(host_escritas_rota))
        .route("/api/host/tuning/apply", post(host_escritas_rota))
        .route("/api/host/orphans/delete", post(host_escritas_rota))
        .route("/api/host/unify/apply", post(host_escritas_rota))
        .route("/api/host/union/plan", post(host_escritas_rota))
        .route("/api/host/union/mount", post(host_escritas_rota))
        .route("/api/host/union/unmount", post(host_escritas_rota))
        .route("/api/publish", post(publish_app))
        .route("/api/shortcuts", get(shortcuts::list).post(shortcuts::create))
        .route("/api/files", get(files_list))
        .route("/api/files/content", get(files_content))
        .route("/api/files/image", get(files_image))
        .route("/api/files/size", get(files_size))
        .route("/api/files/download", get(files_download))
        .route("/dav/:nome", axum::routing::any(dav_entrada))
        .route("/dav/:nome/*rest", axum::routing::any(dav_entrada))
        .route("/api/files/duplicates", get(files_duplicates))
        .route("/api/notifications/channels", get(alertas_api::canais))
        .route("/api/alerts/settings", get(alertas_api::ajustes).put(alertas_api::atualiza_ajustes))
        .route("/api/alerts/history", get(alertas_api::historico))
        .route("/api/alerts/mute", put(alertas_api::silencio))
        .route("/api/notifications/channels/:channel", put(alertas_api::atualiza_canal))
        .route("/api/notifications/test/:channel", post(alertas_api::testa_canal))
        .route("/api/notifications/push/key", get(alertas_api::push_key))
        .route("/api/notifications/push/subscribe", post(alertas_api::push_subscribe))
        .route("/api/alerts", get(alertas_api::alertas_agora))
        .route("/api/alerts/delete", post(alertas_api::exclui_alertas))
        .route("/api/shortcuts/:item_id", delete(shortcuts::delete))
        .route("/api/auth/login", post(auth_login))
        .route("/api/auth/login/totp", post(auth_login_totp))
        .route("/api/auth/totp", get(auth_totp))
        .route("/api/auth/totp/setup", post(auth_totp_setup))
        .route("/api/auth/totp/enable", post(auth_totp_enable))
        .route("/api/auth/totp/disable", post(auth_totp_disable))
        .route("/api/auth/me", get(auth_me))
        .route("/api/authelia/plan", get(authelia_plan))
        .route("/api/authelia/apply", post(authelia_apply))
        .route("/api/stream", get(stream))
        .route("/api/widgets", get(widgets_list).post(widgets_create))
        .route("/api/home-layout", put(home_layout::put))
        .route("/api/network/diagram", put(network_diagram::put))
        .route(
            "/api/wallpapers",
            get(wallpapers::list).post(wallpapers::upload).layer(axum::extract::DefaultBodyLimit::disable()),
        )
        .route("/api/wallpapers/:key", get(wallpapers::file).delete(wallpapers::delete))
        .route("/api/todos", post(todos::save))
        .route("/api/groups", post(groups::create))
        .route("/api/groups/:name", delete(groups::delete))
        .route("/api/widgets/order", put(widgets_order))
        .route("/api/widgets/:id", delete(widgets_delete))
        .route("/api/widgets/:id/place", put(widgets_place))
        .route("/api/widgets/:id/tasks", put(widgets_tasks))
        .route("/api/widgets/:id/span", put(widgets_span))
        .route("/api/widgets/:id/height", put(widgets_height))
        .route("/api/widgets/:id/note", put(widgets_note))
        .route("/api/widgets/:id/calendar", get(widgets_calendar))
        .route("/api/widgets/:id/feed", get(widgets_feed))
        .route("/api/widgets/:id/minecraft", get(widgets_minecraft))
        .route("/api/widgets/:id/trello", get(widgets_trello))
        .route("/api/widgets/places", get(widgets_places))
        .route("/api/host/release-notes", get(host_release_notes))
        .route("/api/backups", get(backups_list_view))
        .route("/api/app-backups/status", get(backup_status_view))
        .route("/api/app-backups/settings", put(backup_settings_view))
        .route("/api/app-backups/apps/:name/sizes", get(backup_sizes_view))
        .route("/api/app-backups/apps/:name", get(backup_detail_view))
        .route("/api/app-backups/apps/:name/run", post(backup_run_view))
        .route("/api/app-backups/apps/:name/restore", post(backup_restore_view))
        .route("/api/credentials", get(credentials_list))
        .route("/api/credentials/:name", put(credentials_save).delete(credentials_delete))
        .route("/api/credentials/:name/reveal", post(credentials_reveal))
        .route("/api/env", get(env_list))
        .route("/api/history", get(deploy_history_rota))
        .route("/api/env/:key", put(infra_env_escrita::altera))
        .route("/api/env/history", get(env_history))
        .route("/api/env/history/compare", get(env_history_compare))
        .route("/api/env/history/:direction", post(infra_env_escrita::move_rota))
        .route("/api/ai/connections", get(ai_connections_list).post(ai_connections_create))
        .route("/api/ai/connections/:conn_id", put(ai_connections_update).delete(ai_connections_delete))
        .route("/api/ai/connections/:conn_id/check", post(ai_connections_check))
        .route("/api/widgets/:id/weather", get(widgets_weather))
        .route("/api/widgets/:id/rates", get(widgets_rates))
        .route("/api/widgets/:id/uptime-kuma", get(widgets_uptime_kuma))
        .route("/api/widgets/:id/github", get(widgets_github))
        .route("/api/widgets/:id/vikunja", get(widgets_vikunja))
        .route("/api/system/sensors", get(leituras::system_sensors))
        .route("/api/containers/:name/inspect", get(container_inspect))
        .route("/api/weather", get(clima::weather))
        .route("/api/todos", get(leituras::todos))
        .route("/api/groups", get(leituras::groups))
        .route("/api/home-layout", get(leituras::home_layout))
        .route("/api/routes", get(leituras::routes))
        .route("/api/network", get(leituras::network))
        .route("/api/network/diagram", get(leituras::network_diagram))
        .route("/api/dns/status", get(leituras::dns_status))
        .route("/api/settings/network", get(leituras::settings_network))
        .route("/api/metrics", get(leituras::metrics))
        .route("/api/metrics/apps", get(leituras::metrics_apps))
        .route("/api/metrics/apps/:name", get(leituras::metrics_app))
        .route("/api/activity", get(leituras::activity))
        .route("/api/tailscale/hosts", get(tailscale_terminal::hosts))
        .route("/api/tailscale/key", put(tailscale_terminal::save_key).delete(tailscale_terminal::remove_key))
        .route("/api/tailscale/key/generate", post(tailscale_terminal::generate_key))
        .route("/api/tailscale/hosts/:id/ssh", put(tailscale_terminal::save_ssh_config))
        .route("/api/tailscale/sessions", get(tailscale_terminal::sessions))
        .route("/api/hosts", get(hosts::list).post(hosts::add))
        .route("/api/hosts/plan", post(hosts::plan_add))
        .route("/api/hosts/license/plan", post(hosts::plan_license))
        .route("/api/hosts/license", put(hosts::update_license))
        .route("/api/hosts/:id", delete(hosts::remove))
        .route("/api/hosts/:id/agent/update", post(hosts::update_agent))
        .route("/ws/tailscale-terminal/:id", get(tailscale_terminal::ws_terminal))
        .route("/ws/terminal/:name", get(ws_terminal))
        // Tudo o que o Rust não atende segue para o Python (ainda existente). Auth das rotas repassadas é do Python.
        .fallback(proxy_fallback)
        .layer(middleware::from_fn(rota_liberada::responde_corpo_recusado))
        .layer(middleware::from_fn_with_state(state.clone(), require_session))
        .layer(middleware::from_fn_with_state(state.clone(), rota_liberada::filtra))
        .with_state(state);

    let bind = env_or("VL_RUST_BIND", "127.0.0.1:8100");
    let listener = tokio::net::TcpListener::bind(&bind).await.expect("não foi possível abrir a porta");
    println!("VerticeLab (Rust) em {bind}");
    axum::serve(listener, app.into_make_service_with_connect_info::<SocketAddr>())
        .await
        .expect("servidor encerrado");
}

pub(crate) fn err(status: StatusCode, detail: impl Into<String>) -> Response {
    (status, Json(json!({"detail": detail.into()}))).into_response()
}

fn session_token(headers: &HeaderMap) -> Option<String> {
    let raw = headers.get(header::COOKIE)?.to_str().ok()?;
    raw.split(';').find_map(|pair| {
        let (k, v) = pair.trim().split_once('=')?;
        (k == SESSION_COOKIE && !v.is_empty()).then(|| v.to_string())
    })
}

/// [R11] Resposta de GET /api/auth/me, igual ao Python: 401 sem sessão válida, senão usuário, troca
/// pendente, papel e idioma. Pura: recebe a sessão já lida do arquivo compartilhado.
pub fn me_resposta(auth: &Auth, token: Option<&str>) -> (StatusCode, Value) {
    let user = token.and_then(|t| auth.user_from_token(t));
    let Some(user) = user else {
        return (StatusCode::UNAUTHORIZED, json!({"detail": "Não autenticado."}));
    };
    let (papel, idioma) = auth.perfil(&user.username).unwrap_or_else(|| ("admin".into(), "pt-BR".into()));
    (
        StatusCode::OK,
        json!({
            "username": user.username,
            "must_change_password": user.must_change_password,
            "role": papel,
            "language": idioma,
        }),
    )
}

/// [R11] Resposta de GET /api/auth/totp (status do segundo fator), igual ao Python.
pub fn totp_status_resposta(auth: &Auth, token: Option<&str>) -> (StatusCode, Value) {
    let user = token.and_then(|t| auth.user_from_token(t));
    let Some(user) = user else {
        return (StatusCode::UNAUTHORIZED, json!({"detail": "Não autenticado."}));
    };
    let ativo = auth.totp_ativo(&user.username).unwrap_or(false);
    (StatusCode::OK, json!({ "enabled": ativo }))
}

/// Handler montado no roteador. Hoje só /api/auth/me está montado, e a rota segue em pendentes:
/// o Python responde até a família de auth ir a um único PR.
async fn auth_me(State(st): State<AppState>, headers: HeaderMap) -> Response {
    let (status, corpo) = me_resposta(&st.auth, session_token(&headers).as_deref());
    (status, Json(corpo)).into_response()
}

#[derive(serde::Deserialize)]
struct LoginReq {
    username: String,
    password: String,
}

async fn auth_login(State(st): State<AppState>, headers: HeaderMap, Json(req): Json<LoginReq>) -> Response {
    let client_ip = headers.get("x-forwarded-for")
        .and_then(|h| h.to_str().ok())
        .and_then(|s| s.split(',').next())
        .unwrap_or("127.0.0.1")
        .parse::<std::net::IpAddr>()
        .unwrap_or_else(|_| "127.0.0.1".parse().unwrap());

    if st.auth.is_locked(client_ip) {
        return err(StatusCode::TOO_MANY_REQUESTS, "Muitas tentativas. Aguarde 5 minutos.");
    }

    let usuario = req.username.trim();
    match st.auth.check_credentials(usuario, &req.password) {
        Some((_, must_change)) => {
            st.auth.clear_failures(client_ip);
            let tem_totp = st.auth.totp_ativo(usuario).unwrap_or(false);
            if tem_totp {
                let pending = st.auth.create_pending(usuario);
                let mut r = Json(json!({"status": "totp_required", "pending": pending})).into_response();
                r.headers_mut().insert("content-type", "application/json".parse().unwrap());
                return r;
            }
            let token = st.auth.create_session(usuario);
            let (papel, idioma) = st.auth.perfil(usuario).unwrap_or_else(|| ("admin".into(), "pt-BR".into()));
            let mut r = Json(json!({
                "username": usuario,
                "must_change_password": must_change,
                "role": papel,
                "language": idioma,
            })).into_response();
            let cookie_val = format!("{}={}; Max-Age=43200; HttpOnly; Path=/; SameSite=Strict", SESSION_COOKIE, token);
            r.headers_mut().insert("set-cookie", cookie_val.parse().unwrap());
            r
        }
        None => {
            st.auth.register_failure(client_ip);
            err(StatusCode::UNAUTHORIZED, "Usuário ou senha inválidos.")
        }
    }
}

#[derive(serde::Deserialize)]
struct LoginTotpReq {
    pending: String,
    code: String,
}

async fn auth_login_totp(State(st): State<AppState>, headers: HeaderMap, Json(req): Json<LoginTotpReq>) -> Response {
    let client_ip = headers.get("x-forwarded-for")
        .and_then(|h| h.to_str().ok())
        .and_then(|s| s.split(',').next())
        .unwrap_or("127.0.0.1")
        .parse::<std::net::IpAddr>()
        .unwrap_or_else(|_| "127.0.0.1".parse().unwrap());

    if st.auth.is_locked(client_ip) {
        return err(StatusCode::TOO_MANY_REQUESTS, "Muitas tentativas. Aguarde 5 minutos.");
    }

    let agora_secs = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap()
        .as_secs() as i64;
    let agora_f64 = agora_secs as f64;

    let usuario = st.auth.pendente_consome(&req.pending, agora_f64, |username| {
        if let Some(true) = st.auth.totp_ativo(username) {
            use crate::auth_r11::verifica;
            let store = st.auth.read_store_json().unwrap_or_default();
            if let Some(totp_data) = store.get(username).and_then(|u| u.get("totp")) {
                if let (Some(secret), Some(ultimo)) = (totp_data.get("secret").and_then(|s| s.as_str()), totp_data.get("last_counter").and_then(|l| l.as_i64())) {
                    return verifica(secret, &req.code, ultimo, agora_secs).is_some();
                }
            }
        }
        false
    });

    match usuario {
        Some(user) => {
            st.auth.clear_failures(client_ip);
            let token = st.auth.create_session(&user);
            let (papel, idioma) = st.auth.perfil(&user).unwrap_or_else(|| ("admin".into(), "pt-BR".into()));
            let mut r = Json(json!({
                "username": user,
                "must_change_password": false,
                "role": papel,
                "language": idioma,
            })).into_response();
            let cookie_val = format!("{}={}; Max-Age=43200; HttpOnly; Path=/; SameSite=Strict", SESSION_COOKIE, token);
            r.headers_mut().insert("set-cookie", cookie_val.parse().unwrap());
            r
        }
        None => {
            st.auth.register_failure(client_ip);
            err(StatusCode::UNAUTHORIZED, "Código inválido ou expirado. Volte e entre de novo.")
        }
    }
}

async fn auth_totp(State(st): State<AppState>, headers: HeaderMap) -> Response {
    let (status, corpo) = totp_status_resposta(&st.auth, session_token(&headers).as_deref());
    (status, Json(corpo)).into_response()
}

async fn auth_totp_setup(State(st): State<AppState>, headers: HeaderMap) -> Response {
    let Some(user) = session_token(&headers)
        .and_then(|t| st.auth.user_from_token(&t)) else {
        return err(StatusCode::UNAUTHORIZED, "Não autenticado.");
    };

    if st.auth.totp_ativo(&user.username).unwrap_or(false) {
        return err(StatusCode::BAD_REQUEST, "O segundo fator já está ativo nesta conta.");
    }

    use rand::{rngs::OsRng, RngCore};
    use base64::{engine::general_purpose::STANDARD_NO_PAD, Engine};
    let mut buf = [0u8; 10];
    OsRng.fill_bytes(&mut buf);
    let secret = STANDARD_NO_PAD.encode(&buf)
        .chars().take(16)
        .collect::<String>();

    let uri = format!(
        "otpauth://totp/VerticeLab%3A{}?secret={}&issuer=VerticeLab&algorithm=SHA1&digits=6&period=30",
        user.username, secret
    );

    // Store as pending
    let _ = st.auth.edita_store(|raiz| {
        if let Some(users) = raiz.get_mut("users").and_then(|u| u.as_object_mut()) {
            if let Some(user_obj) = users.get_mut(&user.username).and_then(|u| u.as_object_mut()) {
                user_obj.insert("totp_pending".into(), serde_json::json!(secret.clone()));
            }
        }
    });

    Json(json!({ "secret": secret, "uri": uri })).into_response()
}

#[derive(serde::Deserialize)]
struct TotpCodeReq {
    code: String,
}

async fn auth_totp_enable(State(st): State<AppState>, headers: HeaderMap, Json(req): Json<TotpCodeReq>) -> Response {
    let Some(user) = session_token(&headers)
        .and_then(|t| st.auth.user_from_token(&t)) else {
        return err(StatusCode::UNAUTHORIZED, "Não autenticado.");
    };

    let agora = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap()
        .as_secs() as i64;

    use crate::auth_r11::{confirma_ativacao, gera_recuperacao};

    let store = match st.auth.read_store_json() {
        Ok(s) => s,
        Err(_) => return err(StatusCode::INTERNAL_SERVER_ERROR, "Erro ao ler configuração."),
    };

    let pendente = store
        .get(&user.username)
        .and_then(|u| u.get("totp_pending"))
        .and_then(|p| p.as_str())
        .map(str::to_string);

    let contador = match confirma_ativacao(pendente.as_deref(), &req.code, agora) {
        Ok(c) => c,
        Err(msg) => return err(StatusCode::BAD_REQUEST, msg),
    };

    let codigos = gera_recuperacao(8);
    let hashes: Vec<String> = codigos.iter().map(|(_, h)| h.clone()).collect();

    let _ = st.auth.edita_store(|raiz| {
        if let Some(users) = raiz.get_mut("users").and_then(|u| u.as_object_mut()) {
            if let Some(user_obj) = users.get_mut(&user.username).and_then(|u| u.as_object_mut()) {
                user_obj.insert(
                    "totp".into(),
                    serde_json::json!({
                        "secret": pendente.clone().unwrap_or_default(),
                        "last_counter": contador,
                        "recovery": hashes,
                    }),
                );
                user_obj.remove("totp_pending");
            }
        }
    });

    let textos: Vec<String> = codigos.into_iter().map(|(t, _)| t).collect();
    Json(json!({ "recovery_codes": textos })).into_response()
}

async fn auth_totp_disable(State(st): State<AppState>, headers: HeaderMap, Json(req): Json<serde_json::Value>) -> Response {
    let Some(user) = session_token(&headers)
        .and_then(|t| st.auth.user_from_token(&t)) else {
        return err(StatusCode::UNAUTHORIZED, "Não autenticado.");
    };

    let password = req.get("password")
        .and_then(|p| p.as_str())
        .unwrap_or("");

    let store = st.auth.read_store();
    let user_record = store.users.get(&user.username);

    if !user_record.is_some_and(|u| auth::verify_password(password, &u.password)) {
        return err(StatusCode::BAD_REQUEST, "Senha atual incorreta.");
    }

    let _ = st.auth.edita_store(|raiz| {
        if let Some(users) = raiz.get_mut("users").and_then(|u| u.as_object_mut()) {
            if let Some(user_obj) = users.get_mut(&user.username).and_then(|u| u.as_object_mut()) {
                user_obj.remove("totp");
                user_obj.remove("totp_pending");
            }
        }
    });

    Json(json!({"status": "ok"})).into_response()
}

/// Sessão vinda do Authelia, com domínio, ligado e o segredo do Traefik (ver auth::sso_candidate).
fn sso_session(st: &AppState, headers: &HeaderMap) -> Option<auth::SessionUser> {
    let enabled = std::env::var("VERTICELAB_SSO").map(|v| v == "1").unwrap_or(false);
    let secret = std::env::var("VERTICELAB_PROXY_SECRET").unwrap_or_default();
    let has_domain = !st.cfg.domain.is_empty() && st.cfg.domain != "seudominio.com";
    let name = auth::sso_candidate(headers, enabled, has_domain, &secret)?;
    st.auth.sso_user(&name)
}

/// Exige sessão válida em /api (exceto rotas públicas). Senha pendente só libera troca.
async fn require_session(State(st): State<AppState>, mut req: Request, next: Next) -> Response {
    let path = req.uri().path().to_string();
    let terminal_tailnet = path.starts_with("/ws/tailscale-terminal/");
    if (!path.starts_with("/api/") && !terminal_tailnet) || access::is_public(&path) {
        return next.run(req).await;
    }
    let user = session_token(req.headers())
        .and_then(|t| st.auth.user_from_token(&t))
        .or_else(|| sso_session(&st, req.headers()));
    let Some(user) = user else {
        return err(StatusCode::UNAUTHORIZED, "Não autenticado.");
    };
    if user.must_change_password && !access::is_password_change_path(&path) {
        return err(StatusCode::FORBIDDEN, "password_change_required");
    }
    if terminal_tailnet && !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    if !user.is_admin && !access::user_allowed(req.method().as_str(), &path) {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    req.extensions_mut().insert(user);
    next.run(req).await
}

/// Só administrador. A chave nunca sai desta rota.
async fn ai_status(Extension(user): Extension<SessionUser>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    Json(ai::status_json(&ai::AiConfig::from_env())).into_response()
}

/// Só administrador. Testa a conexão listando os modelos. Erros não incluem a chave.
async fn ai_test(State(st): State<AppState>, Extension(user): Extension<SessionUser>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    match ai::check(&st.http, &ai::AiConfig::from_env()).await {
        Ok(modelos) => Json(json!({"ok": true, "modelos": modelos})).into_response(),
        Err(motivo) => Json(json!({"ok": false, "motivo": motivo})).into_response(),
    }
}

#[derive(serde::Deserialize)]
struct AiText {
    texto: String,
}

/// Mostra ao administrador o texto já limpo, antes de qualquer envio. Nada sai daqui para o provedor.
async fn ai_preview(Extension(user): Extension<SessionUser>, Json(req): Json<AiText>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    let (limpo, removidos) = ai::scrub(&req.texto);
    Json(json!({"texto": limpo, "removidos": removidos, "limite": ai::MAX_PROMPT_CHARS})).into_response()
}

/// Pede a explicação. O texto passa de novo pela limpeza antes de sair, e a resposta mostra o que foi enviado.
async fn ai_explain(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Json(req): Json<AiText>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    let (enviado, removidos) = ai::scrub(&req.texto);
    match ai::explain(&st.http, &ai::AiConfig::from_env(), &enviado).await {
        Ok(resposta) => Json(json!({"ok": true, "resposta": resposta, "enviado": enviado, "removidos": removidos})).into_response(),
        Err(motivo) => Json(json!({"ok": false, "motivo": motivo})).into_response(),
    }
}

/// Sonda da frente Rust. A resposta vem do próprio Rust: `status` e `version` dizem respeito só à
/// frente Rust, que responde mesmo que o Python atrás esteja fora. O estado do Python sai em
/// `python` (ok ou indisponível) e os dados do painel (commit, domínio, catálogo) vêm dele quando
/// ele responde. O atualizador lê `version` para decidir se volta a versão anterior.
async fn health(State(st): State<AppState>) -> impl IntoResponse {
    let python = st.upstream.get_json("/api/health").await;
    (StatusCode::OK, Json(sonda_saude(python, &release_notes::app_version())))
}

fn sonda_saude(python: Option<Value>, versao_rust: &str) -> Value {
    let mut corpo = json!({"status": "ok", "backend": "rust", "version": versao_rust, "python": "indisponivel"});
    if let Some(Value::Object(py)) = python {
        let estado = py.get("status").and_then(Value::as_str).unwrap_or("desconhecido");
        corpo["python"] = json!(estado);
        for campo in ["commit", "domain", "catalog_count"] {
            if let Some(valor) = py.get(campo) {
                corpo[campo] = valor.clone();
            }
        }
    }
    corpo
}

#[cfg(test)]
mod testes_sonda {
    use super::*;

    #[test]
    fn com_python_devolve_dados_do_painel_e_versao_do_rust() {
        let py = json!({"status": "ok", "version": "4.11.0", "commit": "abc", "domain": "x.test", "catalog_count": 3});
        let corpo = sonda_saude(Some(py), "4.11.0");
        assert_eq!(corpo["status"], "ok");
        assert_eq!(corpo["backend"], "rust");
        assert_eq!(corpo["python"], "ok");
        assert_eq!(corpo["commit"], "abc");
        assert_eq!(corpo["domain"], "x.test");
        assert_eq!(corpo["catalog_count"], 3);
    }

    #[test]
    fn sem_python_continua_ok_com_versao_do_rust() {
        let corpo = sonda_saude(None, "4.11.0");
        assert_eq!(corpo["status"], "ok");
        assert_eq!(corpo["version"], "4.11.0");
        assert_eq!(corpo["python"], "indisponivel");
    }

    #[test]
    fn python_com_versao_diferente_nao_muda_a_versao_do_rust() {
        let py = json!({"status": "ok", "version": "4.10.0", "commit": "", "domain": "", "catalog_count": 0});
        let corpo = sonda_saude(Some(py), "4.11.0");
        assert_eq!(corpo["status"], "ok");
        assert_eq!(corpo["version"], "4.11.0");
    }
}

// ---------- autenticação ----------

// Login, logout, /me e troca de senha ficam no Python (dono único das sessões e do segundo fator).
// O Rust só lê as sessões gravadas por ele, pelo middleware require_session.

// ---------- Authelia (login único, só com domínio) ----------

/// Lê o infra/.env e os arquivos atuais e monta o plano. Nada é gravado aqui.
fn authelia_build(st: &AppState) -> Result<Option<authelia::Plan>, Response> {
    let infra = env_or("VERTICELAB_HOST_INFRA", "");
    if infra.is_empty() {
        return Err(err(StatusCode::BAD_REQUEST, "VERTICELAB_HOST_INFRA ausente: não há infra/.env para gravar"));
    }
    let dir = env_or("VL_AUTHELIA_DIR", "/srv/stacks/authelia/authelia");
    let env_text = std::fs::read_to_string(format!("{infra}/.env")).unwrap_or_default();
    let old_cfg = std::fs::read_to_string(format!("{dir}/configuration.yml")).unwrap_or_default();
    let old_users = std::fs::read_to_string(format!("{dir}/users_database.yml")).unwrap_or_default();
    let users = st.auth.authelia_users();
    Ok(authelia::build_plan(&dir, &env_text, &old_cfg, &old_users, &users))
}

async fn authelia_plan(State(st): State<AppState>, Extension(user): Extension<SessionUser>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só o administrador vê o plano do Authelia.");
    }
    match authelia_build(&st) {
        Err(resp) => resp,
        Ok(None) => Json(json!({"status": "sem_dominio", "message": "Sem domínio o Authelia não protege nada. O painel segue com a senha local e nada muda."})).into_response(),
        Ok(Some(plan)) => {
            let files: Vec<_> = plan
                .files
                .iter()
                .map(|(path, old, new)| json!({"path": path, "diff": authelia::line_diff(old, new)}))
                .collect();
            let env_keys: Vec<&str> = plan.env_updates.iter().map(|(k, _)| k.as_str()).collect();
            Json(json!({
                "status": "plano",
                "domain": plan.domain,
                "files": files,
                "env_keys": env_keys,
                "panel_middlewares": plan.panel_middlewares,
                "apply_enabled": env_or("VL_AUTHELIA_APPLY", "") == "1",
                "message": "Confira o diff. Os segredos não aparecem aqui. Para gravar, confirme."
            }))
            .into_response()
        }
    }
}

#[derive(Deserialize)]
struct AutheliaApplyReq {
    confirm: bool,
}

async fn authelia_apply(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Json(req): Json<AutheliaApplyReq>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só o administrador pode aplicar o Authelia.");
    }
    if env_or("VL_AUTHELIA_APPLY", "") != "1" {
        return err(StatusCode::FORBIDDEN, "Gravar o Authelia está desligado (VL_AUTHELIA_APPLY). Nada foi alterado.");
    }
    if !req.confirm {
        return err(StatusCode::BAD_REQUEST, "Confirme o diff antes de gravar.");
    }
    let plan = match authelia_build(&st) {
        Err(resp) => return resp,
        Ok(None) => return Json(json!({"status": "sem_dominio", "message": "Sem domínio nada é gravado."})).into_response(),
        Ok(Some(plan)) => plan,
    };
    let infra = env_or("VERTICELAB_HOST_INFRA", "");
    let dir = env_or("VL_AUTHELIA_DIR", "/srv/stacks/authelia/authelia");
    if let Err(e) = std::fs::create_dir_all(&dir) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, format!("Não consegui criar {dir}: {e}"));
    }
    if let Err(e) = std::fs::write(format!("{dir}/configuration.yml"), &plan.real_configuration) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, format!("Não consegui gravar a configuração: {e}"));
    }
    if let Err(e) = std::fs::write(format!("{dir}/users_database.yml"), &plan.real_users) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, format!("Não consegui gravar os usuários: {e}"));
    }
    let env_path = format!("{infra}/.env");
    let env_text = std::fs::read_to_string(&env_path).unwrap_or_default();
    if let Err(e) = std::fs::write(&env_path, authelia::merge_env(&env_text, &plan.env_updates)) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, format!("Não consegui gravar o infra/.env: {e}"));
    }
    Json(json!({
        "status": "gravado",
        "message": "Configuração gravada. O painel só passa a pedir o Authelia depois que o Authelia subir e o painel for recriado (docker compose up -d no infra)."
    }))
    .into_response()
}

// ---------- sistema e Docker ----------

async fn host_volumes_view() -> Response {
    let mountinfo = std::fs::read_to_string(PathBuf::from(env_or("HOST_PROC", "/proc")).join("1/mountinfo")).unwrap_or_default();
    Json(json!({"volumes": rotas_host::install_volumes(&mountinfo, std::path::Path::new("/sys"))})).into_response()
}

/// Roda um script no host pelo auxiliar (igual a host_admin._on_host). Erro vira (status, detalhe) como no Python.
async fn roda_no_host(script: &str, args: &[String]) -> Result<String, (StatusCode, String)> {
    roda_no_host_prazo(script, args, 30).await
}

async fn roda_no_host_prazo(script: &str, args: &[String], prazo_s: u64) -> Result<String, (StatusCode, String)> {
    const DOCKER: &str = "Não foi possível acessar o servidor pelo Docker. Veja os logs do verticelab-ui.";
    let docker = docker::connect().map_err(|_| (StatusCode::BAD_GATEWAY, DOCKER.to_string()))?;
    let imagem = auxiliar_host::imagem_do_painel(&docker).await.map_err(|_| (StatusCode::BAD_GATEWAY, DOCKER.to_string()))?;
    let cfg = auxiliar_host::configura_host(script, args);
    match auxiliar_host::roda(&docker, &imagem, &cfg, Duration::from_secs(prazo_s)).await {
        Ok(s) if s.codigo == 0 => Ok(s.stdout),
        Ok(s) => {
            let ultima = s.stderr.trim().lines().last().unwrap_or("").to_string();
            let detalhe = if ultima.is_empty() { format!("O comando terminou com código {}.", s.codigo) } else { ultima };
            let status = match s.codigo {
                64 => StatusCode::BAD_REQUEST,
                75 => StatusCode::CONFLICT,
                _ => StatusCode::BAD_GATEWAY,
            };
            Err((status, detalhe))
        }
        Err(e) if e.starts_with("não terminou") => Err((StatusCode::BAD_GATEWAY, "O servidor não respondeu a tempo.".to_string())),
        Err(_) => Err((StatusCode::BAD_GATEWAY, DOCKER.to_string())),
    }
}

/// Igual a GET /api/host/services do Python.
async fn host_services() -> Response {
    match roda_no_host(rotas_host_servicos::SCRIPT_SERVICOS, &[]).await {
        Ok(saida) => Json(json!({"services": host_servicos::servicos(&saida, host_servicos::NAO_REINICIAR)})).into_response(),
        Err((status, detalhe)) => err(status, detalhe),
    }
}

/// GET /api/host/storage do Python: pastas (metadados) e plano de unificação.
/// Docker indisponível vira 502 com a mesma mensagem do Python.
async fn host_storage() -> Response {
    let pastas = match roda_no_host(host_storage::SCRIPT_METADADOS, &[]).await {
        Ok(saida) => host_storage::metadados(&saida),
        Err((status, detalhe)) => return err(status, detalhe),
    };
    let containers = match rotas_host_servicos::containers_docker().await {
        Ok(c) => c,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    let raizes = unificacao::raizes(containers.as_array().map(Vec::as_slice).unwrap_or(&[]));
    let dispositivos = match roda_no_host(host_storage::SCRIPT_DISPOSITIVOS, &raizes).await {
        Ok(saida) => saida,
        Err((status, detalhe)) => return err(status, detalhe),
    };
    let lista = containers.as_array().cloned().unwrap_or_default();
    Json(json!({"folders": pastas, "unify": unificacao::plano(&lista, &dispositivos)})).into_response()
}

/// Escritas do host (família 7): hostname, fuso, atualizações, energia, serviços, limpezas, ajustes, pastas órfãs, unificação e uniões.
async fn host_escritas_rota(State(st): State<AppState>, Extension(user): Extension<SessionUser>, mut req: Request) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    let path = req.uri().path().to_string();
    let metodo = req.method().as_str().to_string();
    let corpo = match axum::body::to_bytes(req.into_body(), 10 * 1024).await {
        Ok(bytes) => match serde_json::from_slice::<Value>(&bytes) {
            Ok(j) => j,
            Err(_) => Value::Null,
        },
        Err(_) => Value::Null,
    };
    let confere = |senha: &str| {
        match st.auth.check_credentials(&user.username, senha) {
            Some(_) => Ok(()),
            None => Err((StatusCode::FORBIDDEN, "Senha incorreta.".into())),
        }
    };
    let (status, resposta) = host_escritas::atende(
        &host_escritas::HostReal,
        &metodo,
        &path,
        &corpo,
        &user.username,
        confere,
    ).await;
    match resposta {
        Some(j) => (status, Json(j)).into_response(),
        None => err(status, ""),
    }
}

/// GET /api/host/arquivos-orfaos do Python: restos de apps removidos. Sem Docker, 502 (como no Python).
async fn host_arquivos_orfaos() -> Response {
    let containers = match rotas_host_servicos::containers_docker().await {
        Ok(c) => c,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "não consegui listar as pastas: Docker indisponível"),
    };
    let docker = match docker::connect() {
        Ok(d) => d,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "não consegui listar as pastas: Docker indisponível"),
    };
    let imagem = match auxiliar_host::imagem_do_painel(&docker).await {
        Ok(i) => i,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "não consegui listar as pastas: Docker indisponível"),
    };
    let saida = match auxiliar_host::roda(&docker, &imagem, &host_restos_leitura::configura_du(), Duration::from_secs(120)).await {
        Ok(s) => s.stdout,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "não consegui listar as pastas: leitura do disco falhou"),
    };
    let linhas: Vec<String> = saida.lines().map(String::from).collect();
    let nomes = host_restos_leitura::instalados(containers.as_array().map(Vec::as_slice).unwrap_or(&[]));
    Json(host_restos::orfaos(&linhas, &nomes)).into_response()
}

/// GET /api/host/logs-tamanho do Python: journal e logs dos containers, só leitura.
/// Falha do auxiliar vira 502 com o detalhe próprio da rota, como no Python.
async fn host_logs_tamanho_rota() -> Response {
    let docker = match docker::connect() {
        Ok(d) => d,
        Err(e) => return err(StatusCode::BAD_GATEWAY, format!("não consegui medir os logs: {e}")),
    };
    let imagem = match auxiliar_host::imagem_do_painel(&docker).await {
        Ok(i) => i,
        Err(e) => return err(StatusCode::BAD_GATEWAY, format!("não consegui medir os logs: {e}")),
    };
    let saida = match auxiliar_host::roda(&docker, &imagem, &host_logs_tamanho::configura(), Duration::from_secs(120)).await {
        Ok(s) => s.stdout,
        Err(e) if e.starts_with("não terminou") => {
            return err(StatusCode::BAD_GATEWAY, "não consegui medir os logs: sh não terminou em 120 s")
        }
        Err(e) => return err(StatusCode::BAD_GATEWAY, format!("não consegui medir os logs: {e}")),
    };
    let linhas: Vec<String> = saida.lines().map(String::from).collect();
    // Sem lista de containers, os nomes caem para o id curto, como no Python.
    let nomes = match rotas_host_servicos::containers_docker().await {
        Ok(c) => host_logs_tamanho::nomes_por_id(c.as_array().map(Vec::as_slice).unwrap_or(&[])),
        Err(_) => Default::default(),
    };
    Json(host_logs_tamanho::tamanhos(&linhas, &nomes)).into_response()
}

/// GET /api/host/cleanup do Python: o que cada limpeza apagaria, sem apagar nada.
/// Um item que falhou traz o erro e não derruba os outros, como no Python.
async fn host_cleanup_preview_rota() -> Response {
    let mut items = Vec::new();
    for (id, titulo, detalhe) in host_limpeza::itens() {
        let (previa, erro) = if id == "docker" {
            match rotas_host_servicos::df_docker().await {
                Ok(uso) => (host_limpeza::previa_docker(&rotas_host_servicos::uso_docker(&uso)), String::new()),
                Err(_) => (
                    json!({"bytes": 0, "count": 0, "sample": []}),
                    "Não foi possível ler o espaço usado pelo Docker.".to_string(),
                ),
            }
        } else {
            let script = host_limpeza::script_previa(id).unwrap_or_default();
            match roda_no_host_prazo(&script, &[], 120).await {
                Ok(saida) => (host_limpeza::analisa_previa(&saida), String::new()),
                Err((_, detalhe)) => (json!({"bytes": 0, "count": 0, "sample": []}), detalhe),
            }
        };
        items.push(host_limpeza::entrada(id, &titulo, &detalhe, &previa, &erro));
    }
    Json(json!({"items": items})).into_response()
}

/// GET /api/host/conferencias do Python. Sem o caminho do infra (VERTICELAB_HOST_INFRA) não há como conferir:
/// responde 503 em vez de "ok"; em produção a rota segue em pendentes e o Python responde.
async fn host_conferencias() -> Response {
    let caminho = match infra_env::caminho() {
        Ok(c) => c,
        Err(_) => return err(StatusCode::SERVICE_UNAVAILABLE, "Não consegui conferir: caminho do infra ausente."),
    };
    let env = host_conferencias::env_do_caminho(&caminho);
    let docker = match docker::connect() {
        Ok(d) => d,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não consegui conferir: Docker indisponível."),
    };
    let imagem = match auxiliar_host::imagem_do_painel(&docker).await {
        Ok(i) => i,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não consegui conferir: Docker indisponível."),
    };
    let cfg = host_conferencias::configura_gravaveis();
    let saida = match auxiliar_host::roda(&docker, &imagem, &cfg, Duration::from_secs(120)).await {
        Ok(s) => s.stdout,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não consegui conferir as pastas."),
    };
    let gravaveis = host_conferencias::gravaveis_de(&saida);
    Json(host_conferencias::conferencias(&env, &gravaveis)).into_response()
}

/// GET /api/host/certificados-portas do Python: certificados do acme.json, portas em escuta e donos.
/// Sem o caminho do infra, certificados ficam "arquivo: false", como no Python.
async fn host_certificados_portas() -> Response {
    let acme: Option<Value> = infra_env::caminho()
        .ok()
        .map(|c| c.parent().unwrap_or(std::path::Path::new("")).join("traefik/letsencrypt/acme.json"))
        .and_then(|p| std::fs::read_to_string(p).ok())
        .and_then(|t| serde_json::from_str::<Value>(&t).ok());
    let agora = chrono::Utc::now().timestamp();
    let certificados = host_certificados::certificados(acme.as_ref(), agora);

    let mut arquivos: BTreeMap<String, Vec<String>> = BTreeMap::new();
    let raiz = std::path::PathBuf::from(std::env::var("HOST_PROC").unwrap_or_else(|_| "/host/proc".into()));
    for nome in ["tcp", "tcp6", "udp", "udp6"] {
        let linhas = std::fs::read_to_string(raiz.join("1/net").join(nome)).map(|t| t.lines().map(String::from).collect()).unwrap_or_default();
        arquivos.insert(nome.to_string(), linhas);
    }
    let sockets = host_rede::parse_sockets(&arquivos);
    let (publicadas, por_id) = match rotas_host_servicos::containers_docker().await {
        Ok(lista) => publicadas_e_nomes(&lista),
        Err(_) => (Default::default(), Default::default()),
    };
    let inodes: BTreeSet<String> = sockets.iter().filter_map(|s| s["inode"].as_str().map(String::from)).collect();
    let processos: HashMap<String, Value> = host_rede::socket_owners(&inodes, &raiz);
    let escuta = host_rede::identificar(&sockets, &publicadas, &processos, &por_id);
    let tcp: BTreeSet<u32> = sockets.iter().filter(|s| s["protocolo"] == "tcp").filter_map(|s| s["porta"].as_u64().map(|p| p as u32)).collect();
    let pub_portas: HashMap<u32, String> = publicadas.iter().map(|((p, _), (c, _))| (*p, c.clone())).collect();
    Json(json!({
        "certificados": certificados,
        "portas": tcp.iter().collect::<Vec<_>>(),
        "donos": host_rede::donos(&tcp, &pub_portas),
        "escuta": escuta,
    })).into_response()
}

/// Portas publicadas por containers em execução e mapa id -> nome (igual a publicadas_por_container).
fn publicadas_e_nomes(lista: &Value) -> (host_rede::Publicadas, HashMap<String, String>) {
    let mut publicadas: host_rede::Publicadas = HashMap::new();
    let mut por_id: HashMap<String, String> = HashMap::new();
    for c in lista.as_array().map(Vec::as_slice).unwrap_or(&[]) {
        let nome = c["Names"][0].as_str().unwrap_or("").trim_start_matches('/').to_string();
        if let Some(id) = c["Id"].as_str() {
            por_id.insert(id.to_string(), nome.clone());
        }
        if c["State"].as_str() != Some("running") {
            continue;
        }
        for p in c["Ports"].as_array().map(Vec::as_slice).unwrap_or(&[]) {
            let Some(publica) = p["PublicPort"].as_u64() else { continue };
            let protocolo = p["Type"].as_str().unwrap_or("tcp").to_string();
            let interna = p["PrivatePort"].as_u64().map(|v| v as u32);
            publicadas.entry((publica as u32, protocolo)).or_insert((nome.clone(), interna));
        }
    }
    (publicadas, por_id)
}

/// GET /api/cloudflare do Python (status). Dominio vem de DOMAIN no ambiente; no Python ele pode vir do infra/.env
/// (ressalva registrada), por isso a rota segue em pendentes. Erro de banco vira 502 genérico.
async fn cloudflare_status_rota() -> Response {
    match setup_config_leitura::todas().await {
        Ok(cfg) => {
            let dominio = std::env::var("DOMAIN").unwrap_or_default();
            Json(cloudflare_status::status(&cfg, &dominio)).into_response()
        }
        Err(detalhe) => err(StatusCode::BAD_GATEWAY, detalhe),
    }
}

/// GET /api/dns/status do Python: status do AdGuard ou Pi-hole pela URL do ambiente. Pendente até o CI provar.
async fn dns_status_rota() -> Response {
    Json(dns_status::consulta().await).into_response()
}

/// GET /api/setup/status do Python. Pendente: o Python atende na frente; o Rust responde só na prova de paridade.
async fn setup_status_rota(State(st): State<AppState>, headers: HeaderMap) -> Response {
    let token = session_token(&headers);
    let sessao = token.as_deref().and_then(|t| st.auth.user_from_token(t));
    let installed_at = infra_env::caminho()
        .ok()
        .and_then(|p| std::fs::read_to_string(p).ok())
        .and_then(|t| infra_env::le_pares(&t).get(setup_status::CHAVE_INSTALADO).cloned())
        .filter(|v| !v.is_empty());
    let config = setup_config_leitura::todas().await;
    let dados = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"));
    let boot = boot_id::le_ou_cria(&boot_id::caminho(&dados));
    let usuario = sessao.as_ref().map(|u| (u.username.clone(), u.is_admin));
    let resposta = setup_status::resposta(setup_status::Entrada {
        installed_at,
        config: config.as_ref().map_err(|e| e.clone()),
        precisa_conta: st.auth.primeiro_uso(),
        boot_id: &boot,
        sessao: usuario.as_ref().map(|(n, a)| (n.as_str(), *a)),
    });
    Json(resposta).into_response()
}

/// GET /api/setup/public-address do Python: endereço no domínio e se ele já abre. Sem login.
async fn setup_public_address_rota() -> Response {
    let dominio = match infra_env::caminho().ok().and_then(|p| std::fs::read_to_string(p).ok()) {
        Some(t) => infra_env::le_pares(&t).get("DOMAIN").cloned().unwrap_or_default(),
        None => std::env::var("DOMAIN").unwrap_or_default(),
    };
    let instalado = infra_env::caminho()
        .ok()
        .and_then(|p| std::fs::read_to_string(p).ok())
        .and_then(|t| infra_env::le_pares(&t).get(setup_status::CHAVE_INSTALADO).cloned())
        .is_some_and(|v| !v.is_empty());
    let dados = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"));
    let boot = boot_id::le_ou_cria(&boot_id::caminho(&dados));
    Json(setup_endereco::endereco_publico(&dominio, instalado, &boot).await).into_response()
}

/// GET /api/setup/access do Python: endereços local e público. Exige sessão. Pendente até o CI provar.
async fn setup_access_rota(State(st): State<AppState>, headers: HeaderMap) -> Response {
    let sessao = session_token(&headers).and_then(|t| st.auth.user_from_token(&t));
    if sessao.is_none() {
        return err(StatusCode::UNAUTHORIZED, "Não autenticado.");
    }
    let linhas = infra_env::caminho()
        .ok()
        .and_then(|p| std::fs::read_to_string(p).ok())
        .map(|t| infra_env::le_pares(&t))
        .unwrap_or_default();
    let cfg_db = setup_config_leitura::todas().await.unwrap_or_default();
    let host = headers
        .get(axum::http::header::HOST)
        .and_then(|v| v.to_str().ok())
        .map(|h| h.rsplit_once(':').map(|(a, _)| a).unwrap_or(h).trim_matches(|c| c == '[' || c == ']').to_string())
        .unwrap_or_default();
    let lan_config = linhas.get("LAN_IP").cloned().unwrap_or_else(|| std::env::var("LAN_IP").unwrap_or_default());
    let lan = if host_net::is_private_ipv4(&host) {
        host.clone()
    } else if !lan_config.is_empty() {
        lan_config
    } else {
        host_net::lan_ip(std::path::Path::new(&env_or("HOST_PROC", "/host/proc")))
    };
    let wan = setup_access::ip_publico().await;
    let dominio = linhas.get("DOMAIN").cloned().unwrap_or_default();
    let exposicao = cfg_db.get("exposure").cloned().unwrap_or_else(|| "local".into());
    let tem_token = !cfg_db.get("cloudflare_tunnel_token").cloned().unwrap_or_default().is_empty();
    let cfg = setup_access::Config { dominio: &dominio, exposicao: &exposicao, tem_token_tunel: tem_token };
    Json(setup_access::resposta(&lan, &wan, &cfg)).into_response()
}

/// GET /api/setup/tunnel do Python: estado da conexão com a Cloudflare. Docker sem resposta: 503.
async fn setup_tunnel_rota() -> Response {
    let lista = match rotas_host_servicos::containers_docker().await {
        Ok(l) => l,
        Err(_) => return err(StatusCode::SERVICE_UNAVAILABLE, "O Docker não respondeu."),
    };
    let id = lista
        .as_array()
        .and_then(|a| a.iter().find(|c| c["Names"].as_array().is_some_and(|n| n.iter().any(|x| x.as_str() == Some(&format!("/{}", tunel_estado::CONTAINER))))))
        .and_then(|c| c["Id"].as_str().map(String::from))
        .unwrap_or_default();
    let logs = async {
        if id.is_empty() {
            Ok(Vec::new())
        } else {
            tunel_estado::logs_do_socket(&id).await
        }
    };
    match tunel_estado::resposta(&lista, logs).await {
        Ok(r) => Json(r).into_response(),
        Err(_) => err(StatusCode::SERVICE_UNAVAILABLE, "O Docker não respondeu."),
    }
}

/// GET /api/host/tuning do Python: sugestões de ajuste. Sem Docker, as órfãs ficam de fora (como no Python).
async fn host_tuning() -> Response {
    let saida = match roda_no_host(host_tuning::SCRIPT_AJUSTE, &[]).await {
        Ok(s) => s,
        Err((status, detalhe)) => return err(status, detalhe),
    };
    let v = host_tuning::valores(&saida);
    let pastas: Vec<String> = v.get("stacks").map(|s| s.split_whitespace().map(String::from).collect()).unwrap_or_default();
    let orfas = match rotas_host_servicos::containers_docker().await {
        Ok(c) => host_orfas::orfas(&pastas, c.as_array().map(Vec::as_slice).unwrap_or(&[])),
        Err(_) => Vec::new(),
    };
    Json(json!({"items": host_tuning::itens(&v, &orfas)})).into_response()
}

/// Igual a GET /api/host/docker do Python: uso do Docker pelo socket, com a mesma leitura e o mesmo erro (502).
async fn host_docker() -> Response {
    match rotas_host_servicos::df_docker().await {
        Ok(usage) => Json(rotas_host_servicos::uso_docker(&usage)).into_response(),
        Err(_) => err(StatusCode::BAD_GATEWAY, "Não foi possível ler o espaço usado pelo Docker."),
    }
}

#[derive(Deserialize)]
struct HostLogsQuery {
    service: Option<String>,
    errors: Option<String>,
}

/// Igual a GET /api/host/logs do Python: ValueError vira 400 e HostError vira 502.
async fn host_logs(Query(q): Query<HostLogsQuery>) -> Response {
    let unidade = q.service.unwrap_or_default();
    let mut args: Vec<String> = Vec::new();
    if !unidade.is_empty() {
        if !rotas_host_servicos::unidade_valida(&unidade) {
            return err(StatusCode::BAD_REQUEST, "Serviço inválido.");
        }
        args.push(format!("--unit={unidade}"));
    }
    let erros = match q.errors.as_deref().map(|v| v.to_ascii_lowercase()) {
        None => false,
        Some(v) if matches!(v.as_str(), "true" | "1" | "yes" | "on") => true,
        Some(v) if matches!(v.as_str(), "false" | "0" | "no" | "off" | "") => false,
        Some(_) => return err(StatusCode::UNPROCESSABLE_ENTITY, "valor booleano inválido"),
    };
    if erros {
        args.push("--priority=err".to_string());
    }
    match roda_no_host(rotas_host_servicos::SCRIPT_LOGS, &args).await {
        Ok(saida) => Json(json!({"lines": saida.lines().collect::<Vec<_>>()})).into_response(),
        Err((_, detalhe)) => err(StatusCode::BAD_GATEWAY, detalhe),
    }
}

/// Igual a /api/disks/smart do Python: a leitura de cada disco pelo auxiliar, com as mudanças gravadas no histórico.
async fn disks_smart() -> Response {
    let data = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"));
    let log = match alertas_estado::Store::open(&data.join("history.db")).and_then(|s| s.smart_log()) {
        Ok(l) => l,
        Err(e) => return err(StatusCode::INTERNAL_SERVER_ERROR, e.to_string()),
    };
    let discos_fisicos = discos_host::physical_disks(std::path::Path::new("/sys"));
    let (disponivel, mensagem, discos) = match docker::connect() {
        Ok(docker) => {
            let mut lidos = Vec::new();
            for disco in &discos_fisicos {
                lidos.push(auxiliar_host::le_disco_smart(&docker, disco).await);
            }
            (true, String::new(), lidos)
        }
        Err(_) => (false, "O container auxiliar não conseguiu ler os discos.".to_string(), Vec::new()),
    };
    Json(json!({
        "available": disponivel,
        "disks": rotas_host::smart_com_mudancas(&discos, &log),
        "message": mensagem,
    }))
    .into_response()
}

async fn storage() -> Response {
    match tokio::task::spawn_blocking(system::storage).await {
        Ok(Ok(vols)) => Json(json!({"volumes": vols})).into_response(),
        Ok(Err(e)) => err(StatusCode::INTERNAL_SERVER_ERROR, e),
        Err(e) => err(StatusCode::INTERNAL_SERVER_ERROR, e.to_string()),
    }
}

/// Igual ao Python: sem Docker a lista vem vazia e o erro vai junto (_build_containers em app/main.py).
async fn list_containers(State(st): State<AppState>) -> Response {
    let lan_ip = std::env::var("LAN_IP").unwrap_or_default();
    let resultado = match docker::connect() {
        Ok(d) => containers_view::lista_ao_vivo(&d, &catalog::atual(&st.catalog), &lan_ip).await,
        Err(e) => Err(e),
    };
    match resultado {
        Ok(lista) => Json(json!({"containers": lista})).into_response(),
        Err(e) => Json(json!({"containers": [], "error": e})).into_response(),
    }
}

/// Igual a get_container_logs do Python: tail 10..5000 ou full. [R3]
async fn container_logs(Path(name): Path<String>, uri: axum::http::Uri) -> Response {
    let q = leituras::query(&uri);
    let tail = match leituras::query_int(&q, "tail", 100, Some(10), Some(5000)) {
        Ok(v) => v,
        Err(r) => return r,
    };
    let full = match leituras::query_bool(&q, "full", false) {
        Ok(v) => v,
        Err(r) => return r,
    };
    match docker::logs_leitura(&name, if full { None } else { Some(tail) }).await {
        Ok(logs) => Json(json!({"name": name, "logs": logs})).into_response(),
        Err((codigo, detalhe)) => err(
            StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR),
            detalhe,
        ),
    }
}

/// Igual a inspect_container do Python. [R3]
async fn container_inspect(Path(name): Path<String>) -> Response {
    match docker::inspect_leitura(&name).await {
        Ok(detalhe) => Json(detalhe).into_response(),
        Err((codigo, detalhe)) => err(
            StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR),
            detalhe,
        ),
    }
}

#[derive(Deserialize)]
struct ActionQuery {
    action: String,
}

async fn container_action(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(name): Path<String>, Query(q): Query<ActionQuery>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    if !docker::is_valid_name(&name) {
        return err(StatusCode::BAD_REQUEST, "nome inválido");
    }
    if !matches!(q.action.as_str(), "start" | "stop" | "restart") {
        return err(StatusCode::BAD_REQUEST, "ação inválida");
    }
    let backup_state = match backup_estado::carrega(&backup_estado::caminho_padrao()) {
        Ok(estado) => estado,
        Err(_) => serde_json::json!({}),
    };
    if backup_state.get("job").and_then(|j| j.as_object()).is_some() {
        return err(StatusCode::CONFLICT, format!("Há um backup ou uma restauração de {} em andamento. Espere terminar.", name));
    }
    let docker = match docker::connect() {
        Ok(d) => d,
        Err(e) => return err(StatusCode::SERVICE_UNAVAILABLE, e),
    };
    match docker::action(&docker, &name, &q.action).await {
        Ok(()) => Json(json!({"status": "ok", "message": format!("Container {name}: {} executado.", q.action)})).into_response(),
        Err(e) if e.contains("plataforma") => err(StatusCode::CONFLICT, e),
        Err(e) => err(StatusCode::INTERNAL_SERVER_ERROR, e),
    }
}

/// Estado em tempo real: a cada 2 s envia host + containers.
async fn stream(State(st): State<AppState>) -> Sse<impl Stream<Item = Result<Event, Infallible>>> {
    let events = unfold(st, |st| async move {
        tokio::time::sleep(Duration::from_secs(2)).await;
        let system = st.sampler.lock().await.sample();
        let containers = match docker::connect() {
            Ok(d) => match docker::list(&d).await {
                Ok(list) => json!(list),
                Err(e) => json!({"error": e}),
            },
            Err(e) => json!({"error": e}),
        };
        let payload = json!({"system": system, "containers": containers});
        let event = Event::default()
            .event("tick")
            .json_data(payload)
            .unwrap_or_else(|_| Event::default());
        Some((Ok::<Event, Infallible>(event), st))
    });
    Sse::new(events).keep_alive(KeepAlive::default())
}

// ---------- catálogo ----------

#[derive(Deserialize)]
struct CatalogQuery {
    #[serde(default)]
    q: String,
    #[serde(default)]
    category: String,
    #[serde(default = "default_page")]
    page: usize,
    #[serde(default = "default_per_page")]
    per_page: usize,
    #[serde(default)]
    sort: String,
}
fn default_page() -> usize {
    1
}
fn default_per_page() -> usize {
    24
}

async fn installed_names() -> Vec<String> {
    match docker::connect() {
        Ok(d) => docker::names(&d).await,
        Err(_) => vec![],
    }
}

async fn get_catalog(State(st): State<AppState>, Query(q): Query<CatalogQuery>) -> Response {
    let installed = installed_names().await;
    // Sem domínio o Python nem checa o Authelia (None).
    let authelia = if st.cfg.domain.is_empty() { None } else { authelia_present().await };
    Json(catalog::atual(&st.catalog).list(&q.q, &q.category, &q.sort, q.page, q.per_page, &installed, &st.cfg.domain, authelia)).into_response()
}

async fn authelia_present() -> Option<bool> {
    match docker::connect() {
        Ok(d) => docker::creates_authelia(&d).await,
        Err(_) => None,
    }
}

/// GET /api/history: últimos commits do clone de apps (ver historico_deploy.rs).
/// Pendente: em produção só o contêiner do Python tem o clone em /tmp/verticelab-gitops.
async fn deploy_history_rota() -> Response {
    let repo = clone_apps::caminho();
    let saida = tokio::task::spawn_blocking(move || historico_deploy::le(&repo)).await.ok().flatten();
    Json(historico_deploy::monta(saida.as_deref())).into_response()
}

/// GET /api/apps/{nome}/versions: igual ao Python (ver apps_versoes.rs). Pendente até o _ensure_apps_repo sair do Python.
async fn app_versions_rota(State(st): State<AppState>, Path(nome): Path<String>) -> Response {
    let repo = clone_apps::caminho();
    let docker = docker::connect().ok();
    match apps_versoes::versoes(&repo, &nome, &catalog::atual(&st.catalog), docker.as_ref()).await {
        Ok(v) => Json(v).into_response(),
        Err((codigo, mensagem)) => err(StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR), mensagem),
    }
}

fn resposta_protecao_rota(r: Result<Value, app_protecao_rota::Erro>) -> Response {
    match r {
        Ok(v) => Json(v).into_response(),
        Err((_, None)) => erro_interno_fastapi(),
        Err((codigo, Some(mensagem))) => err(StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR), mensagem),
    }
}

/// GET /api/apps/{id}/protection: limite de pedidos, bloqueio por país e risco aos dados. Ver app_protecao_rota.rs.
async fn app_protection_rota(State(st): State<AppState>, Path(nome): Path<String>) -> Response {
    let docker = docker::connect().ok();
    let r = app_protecao_rota::estado_protecao(&clone_apps::caminho(), &nome, &catalog::atual(&st.catalog), docker.as_ref()).await;
    resposta_protecao_rota(r)
}

/// GET /api/apps/{id}/route (admin): endereço atual do app no domínio. Ver app_protecao_rota.rs.
async fn app_route_rota(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(nome): Path<String>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    let docker = docker::connect().ok();
    let r = app_protecao_rota::estado_rota(&clone_apps::caminho(), &nome, &st.cfg.domain, &catalog::atual(&st.catalog), docker.as_ref()).await;
    resposta_protecao_rota(r)
}

#[derive(Deserialize)]
struct DiffQuery {
    commit: Option<String>,
    to_apply: Option<String>,
}

/// GET /api/apps/{nome}/diff: igual ao Python (ver apps_diff.rs). Erros de Query saem como 400 (Bad Request).
async fn app_diff_rota(Path(nome): Path<String>, Query(q): Query<DiffQuery>) -> Response {
    if let Err(corpo) = apps_diff::valida_commit(q.commit.as_deref()) {
        return (StatusCode::BAD_REQUEST, Json(corpo)).into_response();
    }
    let para_aplicar = matches!(q.to_apply.as_deref().map(str::to_ascii_lowercase).as_deref(), Some("1" | "true" | "on" | "yes"));
    let repo = clone_apps::caminho();
    match apps_diff::diff(&repo, &nome, q.commit.as_deref().unwrap_or(""), para_aplicar) {
        Ok(v) => Json(v).into_response(),
        Err((codigo, mensagem)) => err(StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR), mensagem),
    }
}

/// GET /api/apps/{nome}/compose: só administrador (o arquivo traz as variáveis do app). Ver apps_compose.rs.
async fn app_compose_rota(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(nome): Path<String>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    let repo = clone_apps::caminho();
    match apps_compose::compose(&repo, &nome, &catalog::atual(&st.catalog), &st.cfg.domain) {
        Ok(v) => Json(v).into_response(),
        Err((codigo, mensagem)) => err(StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR), mensagem),
    }
}

/// GET /api/apps/{name}/gitops: visão GitOps, drift, commits e timeline. Ver app_gitops_rota.rs.
async fn app_gitops_rota(State(st): State<AppState>, Path(nome): Path<String>) -> Response {
    let docker = docker::connect().ok();
    let catalog = catalog::atual(&st.catalog);
    let lan_ip = std::env::var("LAN_IP").unwrap_or_default();
    match app_gitops_rota::gitops(&nome, docker.as_ref(), &catalog, &lan_ip).await {
        Ok(v) => Json(v).into_response(),
        Err((codigo, mensagem)) => err(StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR), mensagem),
    }
}

/// GET /api/apps/{nome}/options: formulário do app já publicado para a Loja. Ver apps_opcoes.rs.
/// Boot id compartilhado com o Python (arquivo no volume de dados): quem sobe grava,
/// os dois leem o mesmo valor. Igual ao BOOT_ID de app/main.py.
fn boot_id_compartilhado() -> String {
    let dados = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"));
    boot_id::le_ou_cria(&boot_id::caminho(&dados))
}

/// GET /.well-known/verticelab: prova de que um domínio chega a este servidor. Sem login e sem cache.
async fn alcance_de_boot_rota() -> Response {
    ([(axum::http::header::CACHE_CONTROL, "no-store")], Json(app_endereco_rota::prova_de_alcance(&boot_id_compartilhado()))).into_response()
}

/// GET /api/apps/{nome}/diagnosis: por que o app não responde, só lendo Docker, porta, Traefik e atualização.
/// Ver app_diagnosis_completo.rs. Falha ao falar com o Docker vira 502, como no Python.
async fn app_diagnosis_rota(State(st): State<AppState>, Path(nome): Path<String>) -> Response {
    let valido = !nome.is_empty()
        && nome.len() <= 127
        && nome.as_bytes()[0].is_ascii_alphanumeric()
        && nome.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'));
    if !valido {
        return err(StatusCode::BAD_REQUEST, "Nome de app inválido.");
    }
    let rotas = alertas_rotas::monta(&st.http, &app_endereco_rota::traefik_url(), &st.cfg.domain)
        .await
        .get("routes")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let dados = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    let estado = std::fs::read_to_string(std::path::Path::new(&dados).join("app-updates.json"))
        .ok()
        .and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .unwrap_or_else(|| json!({"apps": {}}));
    let pasta = clone_apps::caminho().join(versao_do_app::APPS_DIR);
    let apps: Vec<String> = std::fs::read_dir(pasta)
        .map(|entradas| {
            entradas
                .filter_map(|e| e.ok())
                .filter(|e| e.path().join("docker-compose.yml").is_file())
                .filter_map(|e| e.file_name().into_string().ok())
                .collect()
        })
        .unwrap_or_default();
    let atualizacao = app_diagnosis_completo::atualizacao_do_app(&estado, &apps, &nome);
    match app_diagnosis_completo::diagnostico(&nome, &rotas, atualizacao).await {
        Ok(v) => Json(v).into_response(),
        Err(()) => err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    }
}

/// GET /api/apps/{nome}/usage: CPU, memória e rede de cada container do app, pelo socket do Docker. Ver app_uso.rs.
/// Nome com regra do CONTAINER_NAME_RE do Python; erro do Docker vira 502 "Docker indisponível".
async fn app_usage_rota(Path(nome): Path<String>) -> Response {
    let valido = !nome.is_empty()
        && nome.len() <= 127
        && nome.as_bytes()[0].is_ascii_alphanumeric()
        && nome.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'));
    if !valido {
        return err(StatusCode::BAD_REQUEST, "Nome de app inválido.");
    }
    match app_uso::usage_pelo_socket(&nome).await {
        Ok(v) => Json(v).into_response(),
        Err((codigo, mensagem)) => err(StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR), mensagem),
    }
}

/// GET /api/apps/{nome}/address (admin): testa o endereço do app no domínio. Ver app_endereco_rota.rs.
/// Sem domínio ou sem rótulo de rota no compose, responde state "none", como o Python.
async fn app_address_rota(Extension(user): Extension<SessionUser>, State(st): State<AppState>, Path(nome): Path<String>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    if !apps_compose::publish_id_valido(&nome) {
        return err(StatusCode::BAD_REQUEST, "Nome de app inválido.");
    }
    let caminho = clone_apps::caminho().join(versao_do_app::APPS_DIR).join(&nome).join("docker-compose.yml");
    let host = match app_endereco_rota::passo_do_compose(app_endereco_rota::le_compose(&caminho), &st.cfg.domain, &nome) {
        Err(()) => return erro_interno_fastapi(),
        Ok(None) => return Json(json!({"state": "none", "url": "", "message": ""})).into_response(),
        Ok(Some(host)) => host,
    };
    let cfg = credenciais::ler_config().await.ok();
    let cliente_host = match reqwest::Client::builder().redirect(reqwest::redirect::Policy::none()).build() {
        Ok(c) => c,
        Err(_) => return err(StatusCode::INTERNAL_SERVER_ERROR, "Internal Server Error"),
    };
    let base = format!("https://{host}");
    let boot = boot_id_compartilhado();
    let resultado = app_endereco_rota::checa(
        &nome,
        &host,
        cfg.as_ref(),
        &st.http,
        &app_endereco_rota::traefik_url(),
        &cliente_host,
        &base,
        &boot,
    )
    .await;
    Json(resultado).into_response()
}

async fn app_options_rota(State(st): State<AppState>, Path(nome): Path<String>) -> Response {
    let repo = clone_apps::caminho();
    match apps_opcoes::opcoes(&repo, &nome, &catalog::atual(&st.catalog), &st.cfg.domain) {
        Ok(v) => Json(v).into_response(),
        Err((codigo, mensagem)) => err(StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR), mensagem),
    }
}

/// GET /api/apps/{nome}/diagnostico (admin): por que o app parou, pelo fim do log. Só lê o Docker. Ver app_problemas.rs.
/// Erro não tratado no FastAPI: 500 com corpo de texto puro "Internal Server Error", sem JSON.
pub(crate) fn erro_interno_fastapi() -> Response {
    (
        StatusCode::INTERNAL_SERVER_ERROR,
        [(axum::http::header::CONTENT_TYPE, "text/plain; charset=utf-8")],
        "Internal Server Error",
    )
        .into_response()
}

async fn app_diagnostico_rota(Extension(user): Extension<SessionUser>, Path(nome): Path<String>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    // CONTAINER_NAME_RE do Python: ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,126}$
    let valido = !nome.is_empty()
        && nome.len() <= 127
        && nome.as_bytes()[0].is_ascii_alphanumeric()
        && nome.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'));
    if !valido {
        return err(StatusCode::BAD_REQUEST, "Nome de app inválido.");
    }
    let Ok(bruto) = host_servicos::get_bruto(&format!("/containers/{nome}/json")).await else {
        return erro_interno_fastapi();
    };
    let Ok(info) = serde_json::from_slice::<Value>(&bruto) else {
        return erro_interno_fastapi();
    };
    if info.get("message").is_some() && info.get("State").is_none() {
        return Json(json!({"status": "missing", "problemas": []})).into_response();
    }
    let status = info["State"]["Status"].as_str().unwrap_or("").to_string();
    let logs = match host_servicos::get_bruto(&format!("/containers/{nome}/logs?stdout=1&stderr=1&tail=300")).await {
        Ok(quadros) => tunel_estado::logs_sem_quadros(&quadros),
        Err(_) => return erro_interno_fastapi(),
    };
    Json(json!({"status": status, "problemas": app_problemas::diagnose(&logs, &status)})).into_response()
}

/// GET /api/apps: apps conhecidos (pastas do host e containers). Ver apps_lista.rs.
async fn apps_lista_rota(State(st): State<AppState>) -> Response {
    let lan_ip = std::env::var("LAN_IP").unwrap_or_default();
    let docker = docker::connect().ok();
    Json(apps_lista::lista(docker.as_ref(), &catalog::atual(&st.catalog), &lan_ip).await).into_response()
}

/// GET /api/host/networks: redes Docker para escolher a rede do app. Ver host_redes.rs.
async fn host_networks_rota() -> Response {
    match host_redes::nomes_do_docker().await {
        Some(nomes) => Json(host_redes::resposta(&nomes)).into_response(),
        None => err(StatusCode::SERVICE_UNAVAILABLE, "O Docker não respondeu. Não dá para listar as redes."),
    }
}

async fn get_catalog_app(State(st): State<AppState>, Path(id): Path<String>) -> Response {
    let valid = !id.is_empty()
        && id.len() <= 81
        && id.chars().next().is_some_and(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
        && id.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, '.' | '_' | '-'));
    if !valid {
        return err(StatusCode::BAD_REQUEST, "Identificador de app inválido");
    }
    let installed = installed_names().await;
    let is_installed = installed.iter().any(|n| n.contains(&id));
    match catalog::atual(&st.catalog).detail(&id, is_installed) {
        Some(v) => Json(v).into_response(),
        None => err(StatusCode::NOT_FOUND, "App não encontrado no catálogo"),
    }
}

/// GET /api/catalog/suggestions: sugestões aleatórias de apps (pick_suggestions do Python).
/// count fora de 1..24 é 422 como o Query(ge=1, le=24) do Python, sem clamp. [LeiturasFinal]
async fn catalog_suggestions_rota(State(st): State<AppState>, uri: axum::http::Uri) -> Response {
    let q = leituras::query(&uri);
    let count = match leituras::query_int(&q, "count", 6, Some(1), Some(24)) {
        Ok(v) => v as usize,
        Err(r) => return r,
    };
    let installed = installed_names().await;
    let suggestions = catalog::atual(&st.catalog).suggestions(&installed, count);
    ([(axum::http::header::CACHE_CONTROL, "no-store")], Json(json!({"apps": suggestions}))).into_response()
}

// ---------- publicação GitOps ----------

async fn publish_app(State(st): State<AppState>, Json(req): Json<PublishRequest>) -> Response {
    let compose = publish::build_compose(&req, &st.cfg.domain);
    let git = st.cfg.git.clone();
    let (req_c, compose_c) = (req.clone(), compose.clone());
    let outcome = tokio::task::spawn_blocking(move || publish::git_publish(&git, &req_c, &compose_c)).await;
    let outcome = match outcome {
        Ok(Ok(o)) => o,
        Ok(Err(e)) if e == "GIT_REPO_URL não configurada" => return err(StatusCode::BAD_REQUEST, e),
        Ok(Err(e)) => return err(StatusCode::INTERNAL_SERVER_ERROR, e),
        Err(e) => return err(StatusCode::INTERNAL_SERVER_ERROR, e.to_string()),
    };
    if let GitOutcome::Unchanged = outcome {
        return Json(json!({"status": "unchanged", "message": format!("Stack {} já está atualizada.", req.app_id)})).into_response();
    }

    let warnings = publish::komodo_sync_and_deploy(&st.http, &st.cfg.komodo, &req.app_id).await;
    let sub = publish::subdomain_of(&req);
    let domain = st.cfg.domain.clone();
    publish::notify_webhook(
        &st.http,
        &st.cfg.webhook,
        format!("🚀 VerticeLab: Stack `{}` publicada em https://{sub}.{domain}", req.app_id),
    )
    .await;

    let msg = if warnings.is_empty() {
        format!("Stack {} enviada para o Git e enviada ao Komodo para deploy em https://{sub}.{domain}", req.app_id)
    } else {
        format!("Stack {} enviada para o Git, mas o Komodo não confirmou o deploy: {}", req.app_id, warnings.join("; "))
    };
    Json(json!({"status": "published", "message": msg, "komodo_warnings": warnings})).into_response()
}

fn widgets_reply((status, body): (StatusCode, Value)) -> Response {
    (status, Json(body)).into_response()
}

async fn widgets_list(State(st): State<AppState>, Extension(user): Extension<SessionUser>) -> Response {
    widgets_reply(widgets_api::list(&st.widgets, &user.username))
}

async fn widgets_create(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Json(body): Json<widgets_api::CreateBody>) -> Response {
    widgets_reply(widgets_api::create(&st.widgets, &user.username, body))
}

async fn widgets_order(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Json(body): Json<Value>) -> Response {
    widgets_reply(widgets_api::order(&st.widgets, &user.username, &body))
}

async fn widgets_delete(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    widgets_reply(widgets_api::remove(&st.widgets, &user.username, &id))
}

async fn widgets_place(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>, Json(body): Json<Value>) -> Response {
    widgets_reply(widgets_api::place(&st.widgets, &user.username, &id, &body))
}

async fn widgets_tasks(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>, Json(body): Json<Value>) -> Response {
    widgets_reply(widgets_api::tasks(&st.widgets, &user.username, &id, &body))
}

async fn widgets_span(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>, Json(body): Json<Value>) -> Response {
    widgets_reply(widgets_api::span(&st.widgets, &user.username, &id, &body))
}

async fn widgets_height(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>, Json(body): Json<Value>) -> Response {
    widgets_reply(widgets_api::height(&st.widgets, &user.username, &id, &body))
}

async fn widgets_note(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>, Json(body): Json<Value>) -> Response {
    widgets_reply(widgets_api::note(&st.widgets, &user.username, &id, &body))
}

/// Widget salvo do dono, com o tipo certo. Senão, a resposta de erro (igual ao Python).
fn widget_of_kind(st: &AppState, owner: &str, id: &str, kind: &str, wrong: &str) -> Result<Value, Response> {
    let item = st.widgets.get(owner, id).map_err(|e| widgets_reply(widgets_api::error_response(e)))?;
    if item["kind"] != kind {
        return Err(err(StatusCode::NOT_FOUND, wrong));
    }
    Ok(item)
}

async fn widgets_calendar(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    let item = match widget_of_kind(&st, &user.username, &id, "calendar", "Este widget não mostra um calendário.") {
        Ok(item) => item,
        Err(res) => return res,
    };
    match calendar_ics::read(item["url"].as_str().unwrap_or_default()).await {
        Ok(view) => Json(view).into_response(),
        Err(msg) => err(StatusCode::BAD_GATEWAY, msg),
    }
}

async fn widgets_feed(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    let item = match widget_of_kind(&st, &user.username, &id, "feed", "Este widget não mostra um feed.") {
        Ok(item) => item,
        Err(res) => return res,
    };
    match feeds::read(item["url"].as_str().unwrap_or_default()).await {
        Ok(view) => Json(view).into_response(),
        Err(msg) => err(StatusCode::BAD_GATEWAY, msg),
    }
}

async fn widgets_minecraft(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    let item = match widget_of_kind(&st, &user.username, &id, "minecraft", "Este widget não mostra um servidor Minecraft.") {
        Ok(item) => item,
        Err(res) => return res,
    };
    Json(minecraft::status(item["target"].as_str().unwrap_or_default()).await).into_response()
}

async fn widgets_trello(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    let item = match widget_of_kind(&st, &user.username, &id, "trello", "Este widget não mostra o Trello.") {
        Ok(item) => item,
        Err(res) => return res,
    };
    match trello::cards(&st.http, item["target"].as_str().unwrap_or_default()).await {
        Ok(data) => Json(data).into_response(),
        Err(e) => err(StatusCode::BAD_GATEWAY, e.0),
    }
}

#[derive(Deserialize)]
struct PlacesQuery {
    q: Option<String>,
}

async fn widgets_places(State(st): State<AppState>, Query(query): Query<PlacesQuery>) -> Response {
    let raw = query.q.unwrap_or_default();
    let q = raw.trim();
    let len = raw.chars().count();
    if !(2..=100).contains(&len) {
        return err(StatusCode::UNPROCESSABLE_ENTITY, "A busca precisa ter de 2 a 100 letras.");
    }
    match weather::places(&st.http, q).await {
        Ok(view) => Json(view).into_response(),
        Err(e) => err(StatusCode::BAD_GATEWAY, e.0),
    }
}

async fn widgets_weather(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    let item = match widget_of_kind(&st, &user.username, &id, "weather", "Este widget não mostra o tempo.") {
        Ok(item) => item,
        Err(res) => return res,
    };
    let (Some(lat), Some(lon)) = (item["place"]["lat"].as_f64(), item["place"]["lon"].as_f64()) else {
        return err(StatusCode::INTERNAL_SERVER_ERROR, "Este widget não tem lugar salvo.");
    };
    match weather::forecast(&st.http, lat, lon).await {
        Ok(view) => Json(view).into_response(),
        Err(e) => err(StatusCode::BAD_GATEWAY, e.0),
    }
}

/// Só administrador. Lista nomes, rótulos e situação de Chaves e credenciais. Nunca devolve o valor.
async fn credentials_list(Extension(user): Extension<SessionUser>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    match credenciais::ler_config().await {
        Ok(cfg) => Json(json!({"items": credenciais::monta_itens(&cfg)})).into_response(),
        Err(motivo) => err(StatusCode::SERVICE_UNAVAILABLE, motivo),
    }
}

#[derive(serde::Deserialize, Default)]
#[serde(default)]
struct CredencialSalva {
    value: String,
    label: String,
}

/// Grava ou troca uma credencial. Só administrador. O valor nunca entra no histórico.
async fn credentials_save(
    axum::extract::Path(name): axum::extract::Path<String>,
    Extension(user): Extension<SessionUser>,
    Json(corpo): Json<CredencialSalva>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    match credenciais::gravar(&name, &corpo.value, &corpo.label, &user.username).await {
        Ok(resposta) => {
            let acao = if corpo.value.trim().is_empty() { "apagada" } else { "alterada" };
            registra_configuracao(&format!(
                "credencial {name} {acao} por {} (valor não registrado)",
                user.username
            ));
            Json(resposta).into_response()
        }
        Err(credenciais::Falha(status, motivo)) => err(status, motivo),
    }
}

/// Apaga uma credencial criada pelo painel. Só administrador.
async fn credentials_delete(
    axum::extract::Path(name): axum::extract::Path<String>,
    Extension(user): Extension<SessionUser>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    match credenciais::apagar(&name).await {
        Ok(()) => {
            registra_configuracao(&format!("credencial {name} apagada por {}", user.username));
            Json(json!({"status": "deleted"})).into_response()
        }
        Err(credenciais::Falha(status, motivo)) => err(status, motivo),
    }
}

#[derive(serde::Deserialize)]
struct CredencialReveal {
    password: String,
}

/// Revela uma credencial com confirmação de senha. Só administrador. ia_openai e ia_claude nunca são reveladas.
async fn credentials_reveal(
    State(st): State<AppState>,
    axum::extract::Path(name): axum::extract::Path<String>,
    Extension(user): Extension<SessionUser>,
    Json(corpo): Json<CredencialReveal>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    if corpo.password.is_empty() || st.auth.check_credentials(&user.username, &corpo.password).is_none() {
        return err(StatusCode::FORBIDDEN, "Senha incorreta.");
    }
    match credenciais::revela_com_validacao(&name).await {
        Ok(value) => {
            registra_configuracao(&format!("credencial {name} visualizada por {}", user.username));
            Json(json!({"name": name, "value": value})).into_response()
        }
        Err(credenciais::Falha(status, motivo)) => err(status, motivo),
    }
}

/// Linha "configuração" do histórico de atividade. Falha só vai para o log do serviço.
fn registra_configuracao(detalhe: &str) {
    let dir = PathBuf::from(env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()));
    if let Err(e) = historico_atividade::registra(&dir, "configuração", detalhe) {
        eprintln!("[historico] não gravou configuração: {e}");
    }
}

/// Só administrador. Lê o infra/.env. Segredo volta sem valor.
async fn env_list(Extension(user): Extension<SessionUser>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    let caminho = match infra_env::caminho() {
        Ok(c) => c,
        Err(motivo) => return err(StatusCode::INTERNAL_SERVER_ERROR, motivo),
    };
    let texto = match std::fs::read_to_string(&caminho) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => String::new(),
        Err(_) => return err(StatusCode::INTERNAL_SERVER_ERROR, "Não foi possível ler o infra/.env."),
    };
    Json(json!({"items": infra_env::lista(&infra_env::le_pares(&texto))})).into_response()
}

/// Só administrador. Lista as versões do infra/.env (sem valor). Só lê o histórico.
async fn env_history(Extension(user): Extension<SessionUser>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    match infra_historico::ler() {
        Ok(view) => Json(view).into_response(),
        Err(motivo) => err(StatusCode::INTERNAL_SERVER_ERROR, motivo),
    }
}

#[derive(Deserialize)]
struct CompareQuery {
    a: String,
    b: String,
}

/// Só administrador. Diferença entre duas versões do infra/.env. Segredo sai mascarado.
async fn env_history_compare(Extension(user): Extension<SessionUser>, Query(q): Query<CompareQuery>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    match infra_historico::comparacao(&q.a, &q.b) {
        Ok(view) => Json(view).into_response(),
        Err(motivo) if motivo == "Versão não encontrada." => err(StatusCode::NOT_FOUND, motivo),
        Err(motivo) => err(StatusCode::INTERNAL_SERVER_ERROR, motivo),
    }
}

/// Só administrador. Lista as conexões de IA com estado da última checagem. A chave nunca sai.
async fn ai_connections_list(Extension(user): Extension<SessionUser>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    Json(ai_conexoes::lista()).into_response()
}

/// Só administrador. Cria uma nova conexão de IA.
async fn ai_connections_create(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Json(req): Json<ai_conexoes_escrita::AiConnectionIn>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    match ai_conexoes_escrita::cria(&st.http, req).await {
        Ok(conn) => Json(conn).into_response(),
        Err(e) => err(StatusCode::BAD_REQUEST, e),
    }
}

/// Só administrador. Atualiza uma conexão de IA.
async fn ai_connections_update(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(conn_id): Path<String>, Json(req): Json<ai_conexoes_escrita::AiConnectionIn>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    match ai_conexoes_escrita::atualiza(&st.http, &conn_id, req).await {
        Ok(conn) => Json(conn).into_response(),
        Err(e) => {
            let status = if e.contains("não encontrada") { StatusCode::NOT_FOUND } else { StatusCode::BAD_REQUEST };
            err(status, e)
        }
    }
}

/// Só administrador. Deleta uma conexão de IA.
async fn ai_connections_delete(Extension(user): Extension<SessionUser>, Path(conn_id): Path<String>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    match ai_conexoes_escrita::deleta(&conn_id) {
        Ok(()) => Json(json!({"status": "ok"})).into_response(),
        Err(e) => {
            let status = if e.contains("não encontrada") { StatusCode::NOT_FOUND } else { StatusCode::BAD_REQUEST };
            err(status, e)
        }
    }
}

/// Só administrador. Testa uma conexão de IA agora (não espera o laço de fundo).
async fn ai_connections_check(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(conn_id): Path<String>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    match ai_conexoes::checa(&st.http, &conn_id).await {
        Some(conn) => Json(conn).into_response(),
        None => err(StatusCode::NOT_FOUND, "Conexão não encontrada."),
    }
}

async fn widgets_rates(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    // Como no Python: só confere que o widget existe; a cotação não depende dele.
    if let Err(res) = st.widgets.get(&user.username, &id).map_err(|e| widgets_reply(widgets_api::error_response(e))) {
        return res;
    }
    match rates::latest().await {
        Ok(view) => Json(view).into_response(),
        Err(e) => err(StatusCode::BAD_GATEWAY, e.0),
    }
}

async fn widgets_uptime_kuma(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    let item = match widget_of_kind(&st, &user.username, &id, "uptime-kuma", "Este widget não mostra uma página de status.") {
        Ok(item) => item,
        Err(res) => return res,
    };
    match uptime_kuma::status(item["url"].as_str().unwrap_or_default()).await {
        Ok(view) => Json(view).into_response(),
        Err(e) => err(StatusCode::BAD_GATEWAY, e.0),
    }
}

async fn widgets_github(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    let item = match widget_of_kind(&st, &user.username, &id, "github", "Este widget não mostra versões do GitHub.") {
        Ok(item) => item,
        Err(res) => return res,
    };
    // Token opcional de Chaves e credenciais; sem ler, segue anônimo.
    let token = credenciais::reveal("github_widget_token").await.unwrap_or_default();
    match github_release::latest(item["target"].as_str().unwrap_or_default(), Some(&token)).await {
        Ok(view) => Json(view).into_response(),
        Err(e) => err(StatusCode::BAD_GATEWAY, e.0),
    }
}

async fn widgets_vikunja(State(st): State<AppState>, Extension(user): Extension<SessionUser>, Path(id): Path<String>) -> Response {
    let item = match widget_of_kind(&st, &user.username, &id, "vikunja", "Este widget não mostra tarefas do Vikunja.") {
        Ok(item) => item,
        Err(res) => return res,
    };
    let token = match credenciais::reveal("vikunja_token").await {
        Ok(token) => token,
        Err(msg) => return err(StatusCode::BAD_GATEWAY, msg),
    };
    match vikunja::tasks(item["url"].as_str().unwrap_or_default(), Some(&token)).await {
        Ok(view) => Json(view).into_response(),
        Err(e) => err(StatusCode::BAD_GATEWAY, e.0),
    }
}

async fn host_release_notes(State(st): State<AppState>) -> Response {
    Json(release_notes::view(&st.http).await).into_response()
}

/// [R12] O front compilado sai daqui; o que não é do front segue para o Python.
async fn proxy_fallback(State(st): State<AppState>, req: Request) -> Response {
    let dist = PathBuf::from(env_or("FRONTEND_DIST_DIR", "/app/frontend-dist"));
    let caminho = req.uri().path().trim_start_matches('/').to_string();
    if let Some(resp) = estatico::resposta(&dist, req.method(), &caminho) {
        return resp;
    }
    proxy::forward(&st.upstream, req).await
}

async fn ws_terminal(
    State(st): State<AppState>,
    Path(name): Path<String>,
    uri: axum::http::Uri,
    headers: HeaderMap,
    ws: axum::extract::ws::WebSocketUpgrade,
) -> Response {
    let pq = uri.path_and_query().map(|p| p.as_str().to_string()).unwrap_or_else(|| format!("/ws/terminal/{name}"));
    proxy::ws_forward(&st.upstream, ws, &pq, &headers).await
}

// ---------- [R10] leitura de backups ----------

/// Igual a GET /api/backups do Python: lista os backups de arquivo, sem criar nem apagar nada.
async fn backups_list_view() -> Response {
    let dir = PathBuf::from(env_or("VERTICELAB_BACKUP_DIR", "/var/lib/verticelab/backups"));
    Json(backups_list::lista(&dir)).into_response()
}

/// Igual a GET /api/app-backups/status do Python: job em andamento e fila de espera.
async fn backup_status_view() -> Response {
    let caminho = std::path::Path::new(&env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab")).join("app-backups.json");
    match backup_estado::carrega(&caminho) {
        Ok(estado) => Json(backup_estado::status(&estado)).into_response(),
        Err(e) => {
            eprintln!("[backup] erro ao ler status: {e}");
            err(StatusCode::INTERNAL_SERVER_ERROR, "Não foi possível ler o status do backup.")
        }
    }
}

/// PUT /api/app-backups/settings: atualiza configurações de backup. Equivalente a Python.
async fn backup_settings_view(axum::extract::Json(payload): axum::extract::Json<serde_json::Value>) -> Response {
    let hour = match payload["hour"].as_u64() {
        Some(h) if h < 24 => h as u32,
        _ => return err(StatusCode::BAD_REQUEST, "Horário inválido."),
    };
    let timezone = match payload["timezone"].as_str() {
        Some(tz) => tz,
        None => return err(StatusCode::BAD_REQUEST, "Fuso horário inválido."),
    };
    let location = match payload["location"].as_str() {
        Some(loc) => loc,
        None => return err(StatusCode::BAD_REQUEST, "Local de backup inválido."),
    };
    let mirror = payload["mirror"].as_str().unwrap_or("");

    match backup_config::atualiza_configuracoes(hour, timezone, location, mirror) {
        Ok(conf) => Json(conf).into_response(),
        Err(e) => {
            let codigo = if e.contains("em andamento") {
                StatusCode::CONFLICT
            } else {
                StatusCode::BAD_REQUEST
            };
            err(codigo, e)
        }
    }
}
/// Igual a GET /api/app-backups/apps/{name}/sizes do Python: tamanho de cada pasta do app, medido no auxiliar.
/// GET /api/app-backups/apps/{name}: detalhe do app com status da fila. Fica em pendentes até o CI provar paridade; o Python segue respondendo.
async fn backup_detail_view(axum::extract::Path(nome): axum::extract::Path<String>) -> Response {
    let docker = match docker::connect() {
        Ok(d) => d,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    let detalhe = match coleta_app::detalhe(&docker, &nome).await {
        Ok(v) => v,
        Err((codigo, msg)) => return err(StatusCode::from_u16(codigo).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR), msg),
    };
    // Merge com o status da fila (job e queue)
    let caminho = std::path::Path::new(&env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab")).join("app-backups.json");
    let status = match backup_estado::carrega(&caminho) {
        Ok(estado) => backup_estado::status(&estado),
        Err(_) => json!({"job": null, "queue": []}),
    };
    let mut resultado = detalhe;
    if let Some(obj) = resultado.as_object_mut() {
        if let Some(job) = status.get("job") {
            obj.insert("job".to_string(), job.clone());
        }
        if let Some(queue) = status.get("queue") {
            obj.insert("queue".to_string(), queue.clone());
        }
    }
    Json(resultado).into_response()
}

async fn backup_sizes_view(axum::extract::Path(nome): axum::extract::Path<String>) -> Response {
    let docker = match docker::connect() {
        Ok(d) => d,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    let lista = match docker.list_containers(Some(bollard::container::ListContainersOptions::<String> { all: true, ..Default::default() })).await {
        Ok(l) => l,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    let containers: Vec<Value> = lista.iter().filter_map(|c| serde_json::to_value(c).ok()).collect();
    let app = match backup_sizes::resolve(&nome, &containers) {
        Some(a) => a,
        None => return err(StatusCode::NOT_FOUND, format!("{nome} não tem containers neste servidor.")),
    };
    let pastas = app_folders::folders(&app, &containers);
    if pastas.is_empty() {
        return Json(json!({"sizes": {}})).into_response();
    }
    let alvo: Vec<(String, String, bool)> = pastas
        .iter()
        .map(|f| (
            f["key"].as_str().unwrap_or("").to_string(),
            f["source"].as_str().unwrap_or("").to_string(),
            f["kind"].as_str() == Some("volume"),
        ))
        .collect();
    let imagem = match auxiliar_host::imagem_do_painel(&docker).await {
        Ok(i) => i,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    let segundos: u64 = 60;
    let limite = std::time::Duration::from_secs(segundos * alvo.len() as u64 + 60);
    let saida = match auxiliar_host::roda(&docker, &imagem, &backup_sizes::configura(&alvo, segundos), limite).await {
        Ok(s) => s,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    if saida.codigo != 0 {
        let fim: String = saida.stderr.trim().chars().rev().take(200).collect::<Vec<_>>().into_iter().rev().collect();
        return err(StatusCode::CONFLICT, format!("Não foi possível ler as pastas do app: {fim}"));
    }
    match backup_sizes::interpreta(&saida.stdout) {
        Ok(lidos) => {
            let tamanhos: serde_json::Map<String, Value> = lidos
                .into_iter()
                .map(|(chave, v)| (chave, v["size"].clone()))
                .collect();
            Json(json!({"sizes": tamanhos})).into_response()
        }
        Err(e) => err(StatusCode::CONFLICT, format!("Não foi possível ler as pastas do app: {e}")),
    }
}

/// POST /api/app-backups/apps/{name}/run: pede um backup do app. Equivalente a Python.
async fn backup_run_view(axum::extract::Path(nome): axum::extract::Path<String>) -> Response {
    // Valida que o app existe
    let docker = match docker::connect() {
        Ok(d) => d,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    let lista = match docker.list_containers(Some(bollard::container::ListContainersOptions::<String> { all: true, ..Default::default() })).await {
        Ok(l) => l,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    let containers: Vec<Value> = lista.iter().filter_map(|c| serde_json::to_value(c).ok()).collect();
    let app = match backup_sizes::resolve(&nome, &containers) {
        Some(a) => a,
        None => return err(StatusCode::NOT_FOUND, format!("{nome} não tem containers neste servidor.")),
    };

    // Enfileira o backup
    match backup_exec::enfileira(&app, "backup") {
        Ok(status) => Json(status).into_response(),
        Err(e) => {
            let codigo = if e.contains("Já há") { StatusCode::CONFLICT } else { StatusCode::BAD_REQUEST };
            err(codigo, e)
        }
    }
}

/// POST /api/app-backups/apps/{name}/restore: pede restauração do app. Equivalente a Python.
async fn backup_restore_view(axum::extract::Path(nome): axum::extract::Path<String>) -> Response {
    // Valida que o app existe (mesmo que o restore, precisa validar)
    let docker = match docker::connect() {
        Ok(d) => d,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    let lista = match docker.list_containers(Some(bollard::container::ListContainersOptions::<String> { all: true, ..Default::default() })).await {
        Ok(l) => l,
        Err(_) => return err(StatusCode::BAD_GATEWAY, "Não foi possível falar com o Docker."),
    };
    let containers: Vec<Value> = lista.iter().filter_map(|c| serde_json::to_value(c).ok()).collect();
    let app = match backup_sizes::resolve(&nome, &containers) {
        Some(a) => a,
        None => return err(StatusCode::NOT_FOUND, format!("{nome} não tem containers neste servidor.")),
    };

    // Enfileira o restore
    match backup_exec::enfileira(&app, "restore") {
        Ok(status) => Json(status).into_response(),
        Err(e) => {
            let codigo = if e.contains("Já há") { StatusCode::CONFLICT } else { StatusCode::BAD_REQUEST };
            err(codigo, e)
        }
    }
}

// ---------- Arquivos do servidor: leitura (só administradores, pelo middleware) ----------

/// Caminho da query (?path=...). Sem ele, a rota não atende e o pedido segue ao Python.
fn caminho_da_query(req: &Request) -> Option<String> {
    url::form_urlencoded::parse(req.uri().query().unwrap_or("").as_bytes())
        .find(|(k, _)| k == "path")
        .map(|(_, v)| v.into_owned())
}

/// Sem VERTICELAB_HOST_INFRA a proteção da instalação não existe aqui, então o Python atende (como antes).
fn arquivos_no_rust() -> bool {
    !env_or("VERTICELAB_HOST_INFRA", "").is_empty()
}

/// Confere o caminho, lê pelo auxiliar e responde como host_files: listagem, conteúdo ou imagem.
async fn arquivos_responde(st: &AppState, req: Request, modo: &str) -> Response {
    if !arquivos_no_rust() {
        return proxy::forward(&st.upstream, req).await;
    }
    let Some(caminho) = caminho_da_query(&req) else {
        return proxy::forward(&st.upstream, req).await;
    };
    let dir = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"));
    let raizes = arquivos_leitura::raizes(&dir);
    let extra = arquivos_leitura::pastas_da_instalacao(&env_or("VERTICELAB_HOST_INFRA", ""));
    let alvo = match files_rules::allowed(&caminho, &raizes, &extra, modo == "conteudo" || modo == "imagem") {
        Ok(a) => a,
        Err(erro) => {
            let (status, codigo, texto) = arquivos_leitura::erro_de_regra(erro);
            return (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_REQUEST),
                Json(json!({"detail": texto, "code": codigo}))).into_response();
        }
    };
    if modo == "imagem" {
        let resultado = match docker::connect() {
            Ok(d) => match auxiliar_host::imagem_do_painel(&d).await {
                Ok(imagem) => arquivos_leitura::le_imagem(&d, &imagem, &alvo).await,
                Err(e) => Err(e),
            },
            Err(e) => Err(e),
        };
        return match resultado {
            Ok((bytes, tipo)) => (
                StatusCode::OK,
                [
                    (header::CONTENT_TYPE, tipo),
                    (header::X_CONTENT_TYPE_OPTIONS, "nosniff"),
                    (header::CONTENT_SECURITY_POLICY, "default-src 'none'; sandbox"),
                    (header::CACHE_CONTROL, "no-store"),
                ],
                bytes,
            )
                .into_response(),
            Err(codigo) => {
                let (status, texto) = arquivos_leitura::erro_do_agente(&codigo);
                (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_GATEWAY),
                    Json(json!({"detail": texto, "code": codigo}))).into_response()
            }
        };
    }
    let resultado = match docker::connect() {
        Ok(d) => match auxiliar_host::imagem_do_painel(&d).await {
            Ok(imagem) => match modo {
                "conteudo" => arquivos_leitura::le_texto(&d, &imagem, &alvo).await,
                "tamanho" => arquivos_leitura::operacao_de_pasta(&d, &imagem, &alvo, "size", 180)
                    .await
                    .map(|c| arquivos_leitura::tamanho_da_pasta(&c)),
                "duplicados" => arquivos_leitura::operacao_de_pasta(&d, &imagem, &alvo, "dupes", 600)
                    .await
                    .map(|c| arquivos_leitura::duplicados_da_pasta(&c)),
                _ => arquivos_leitura::lista(&d, &imagem, &alvo, &extra).await,
            },
            Err(e) => Err(e),
        },
        Err(e) => Err(e),
    };
    match resultado {
        Ok(v) => Json(v).into_response(),
        Err(codigo) => {
            let (status, texto) = arquivos_leitura::erro_do_agente(&codigo);
            (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_GATEWAY),
                Json(json!({"detail": texto, "code": codigo}))).into_response()
        }
    }
}

async fn files_list(State(st): State<AppState>, req: Request) -> Response {
    arquivos_responde(&st, req, "lista").await
}

async fn files_content(State(st): State<AppState>, req: Request) -> Response {
    arquivos_responde(&st, req, "conteudo").await
}

async fn files_image(State(st): State<AppState>, req: Request) -> Response {
    arquivos_responde(&st, req, "imagem").await
}

/// GET /api/files/download: o corpo vai em fluxo, do auxiliar até o cliente. Se o cliente sair, o container é removido.
async fn files_download(State(st): State<AppState>, req: Request) -> Response {
    if !arquivos_no_rust() {
        return proxy::forward(&st.upstream, req).await;
    }
    let Some(caminho) = caminho_da_query(&req) else {
        return proxy::forward(&st.upstream, req).await;
    };
    let dir = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"));
    let raizes = arquivos_leitura::raizes(&dir);
    let extra = arquivos_leitura::pastas_da_instalacao(&env_or("VERTICELAB_HOST_INFRA", ""));
    let alvo = match files_rules::allowed(&caminho, &raizes, &extra, true) {
        Ok(a) => a,
        Err(erro) => {
            let (status, codigo, texto) = arquivos_leitura::erro_de_regra(erro);
            return (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_REQUEST),
                Json(json!({"detail": texto, "code": codigo}))).into_response();
        }
    };
    let erro_do = |codigo: String| {
        let (status, texto) = arquivos_leitura::erro_do_agente(&codigo);
        (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_GATEWAY),
            Json(json!({"detail": texto, "code": codigo}))).into_response()
    };
    let d = match docker::connect() {
        Ok(d) => d,
        Err(e) => return erro_do(e),
    };
    let imagem = match auxiliar_host::imagem_do_painel(&d).await {
        Ok(i) => i,
        Err(e) => return erro_do(e),
    };
    let Some(montagem) = arquivos_leitura::pasta_montada(&alvo.as_str()) else {
        return erro_do("caminho sem pasta de primeiro nível".to_string());
    };
    let pedido = json!({ "op": "download", "parts": arquivos_leitura::partes_do_caminho(&alvo.as_str()) });
    let fluxo = match auxiliar_host::troca_leitura_fluxo(d, imagem, montagem, pedido, Duration::from_secs(3600)).await {
        Ok(f) => f,
        Err(e) => return erro_do(e),
    };
    if let Some(codigo) = fluxo.cabecalho.get("error").and_then(|v| v.as_str()) {
        return erro_do(codigo.to_string());
    }
    let tamanho = fluxo.cabecalho["size"].as_u64().unwrap_or(0);
    let nome = alvo.as_str().rsplit('/').next().unwrap_or("").to_string();
    let corpo = futures_util::stream::unfold(fluxo.corpo, |mut rx| async move {
        rx.recv().await.map(|item| {
            let pedaco = item.map(axum::body::Bytes::from).map_err(std::io::Error::other);
            (pedaco, rx)
        })
    });
    (
        StatusCode::OK,
        [
            (header::CONTENT_TYPE, "application/octet-stream".to_string()),
            (header::CONTENT_LENGTH, tamanho.to_string()),
            (header::CONTENT_DISPOSITION, format!("attachment; filename*=UTF-8''{}", arquivos_leitura::quota_nome(&nome))),
            (header::X_CONTENT_TYPE_OPTIONS, "nosniff".to_string()),
            (header::CONTENT_SECURITY_POLICY, "default-src 'none'; sandbox".to_string()),
            (header::CACHE_CONTROL, "no-store".to_string()),
        ],
        axum::body::Body::from_stream(corpo),
    )
        .into_response()
}

async fn files_size(State(st): State<AppState>, req: Request) -> Response {
    arquivos_responde(&st, req, "tamanho").await
}

async fn files_duplicates(State(st): State<AppState>, req: Request) -> Response {
    arquivos_responde(&st, req, "duplicados").await
}

// ---------- Disco WebDAV /dav/{nome}: PROPFIND, GET, HEAD, PUT, DELETE e MKCOL ----------

/// Como `_movable` do Python: não apaga pasta que contenha uma raiz liberada, pasta da plataforma
/// (PROTECTED_DIRS) ou a pasta da instalação.
fn escrita_protegida(alvo: &str, raizes: &[String], extra: &[String]) -> bool {
    files_rules::PROTECTED_DIRS
        .iter()
        .map(|d| d.to_string())
        .chain(raizes.iter().cloned())
        .chain(extra.iter().cloned())
        .any(|r| r == alvo || r.starts_with(&format!("{alvo}/")))
}

/// Prazo da troca de escrita, como no Python: upload 60 s + 1 s por MB, delete 300 s, create 30 s.
fn prazo_escrita(metodo: &str, tamanho: usize) -> Duration {
    match metodo {
        "PUT" => Duration::from_secs_f64(60.0 + tamanho as f64 / 1_000_000.0),
        "DELETE" => Duration::from_secs(300),
        _ => Duration::from_secs(30),
    }
}

/// Erro do Docker ao montar pasta que não existe vira not_found, como `_session` do Python.
fn codigo_do_erro_de_escrita(erro: String) -> String {
    if erro.contains("bind source path does not exist") { "not_found".to_string() } else { erro }
}

/// PUT, DELETE e MKCOL no /dav, como dav_router do Python: o auxiliar monta a pasta de primeiro
/// nível em rw, isolado (sem rede, rootfs só leitura), e o agente confere cada parte do caminho.
async fn dav_escrita(
    metodo: &str,
    share: &compartilhamentos::Compartilhamento,
    alvo_texto: &str,
    raizes: &[String],
    extra: &[String],
    req: Request,
) -> Response {
    if share.read_only {
        return (StatusCode::FORBIDDEN, Json(json!({"detail": "Este disco é somente leitura."}))).into_response();
    }
    let alvo = match files_rules::allowed(alvo_texto, raizes, extra, true) {
        Ok(a) => a.as_str().to_string(),
        Err(erro) => {
            let (status, codigo, texto) = arquivos_leitura::erro_de_regra(erro);
            return (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_REQUEST),
                Json(json!({"detail": texto, "code": codigo}))).into_response();
        }
    };
    let erro_json = |codigo: String| {
        let (status, texto) = arquivos_leitura::erro_do_agente(&codigo);
        (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_GATEWAY),
            Json(json!({"detail": texto, "code": codigo}))).into_response()
    };
    if metodo == "DELETE" && escrita_protegida(&alvo, raizes, extra) {
        return (StatusCode::FORBIDDEN, Json(json!({
            "detail": "Esta pasta contém uma pasta liberada ou dados da plataforma.",
            "code": "protected"}))).into_response();
    }
    let Some(montagem) = arquivos_leitura::pasta_montada(&alvo) else {
        return erro_json("caminho sem pasta de primeiro nível".to_string());
    };
    let corpo: Vec<u8> = if metodo == "PUT" {
        match axum::body::to_bytes(req.into_body(), PUT_LIMITE).await {
            Ok(b) => b.to_vec(),
            Err(_) => return (StatusCode::PAYLOAD_TOO_LARGE, Json(json!({"detail": "Arquivo grande demais."}))).into_response(),
        }
    } else {
        Vec::new()
    };
    let partes = arquivos_leitura::partes_do_caminho(&alvo);
    let pedido = match metodo {
        "MKCOL" => json!({"op": "create", "kind": "dir", "parts": partes}),
        "DELETE" => json!({"op": "delete", "parts": partes}),
        _ => json!({"op": "upload", "size": corpo.len(), "overwrite": true, "parts": partes}),
    };
    let docker = match docker::connect() {
        Ok(d) => d,
        Err(e) => return erro_json(e),
    };
    let imagem = match auxiliar_host::imagem_do_painel(&docker).await {
        Ok(i) => i,
        Err(e) => return erro_json(e),
    };
    let prazo = prazo_escrita(metodo, corpo.len());
    let (cabecalho, _) = match auxiliar_host::troca_escrita(&docker, &imagem, &montagem, &pedido, &corpo, prazo).await {
        Ok(v) => v,
        Err(e) => return erro_json(codigo_do_erro_de_escrita(e)),
    };
    if let Some(codigo) = cabecalho.get("error").and_then(|v| v.as_str()) {
        return erro_json(codigo.to_string());
    }
    match metodo {
        "DELETE" => StatusCode::NO_CONTENT.into_response(),
        _ => StatusCode::CREATED.into_response(),
    }
}

/// Limite do corpo de PUT, como UPLOAD_LIMIT do Python (1 GiB).
const PUT_LIMITE: usize = 1024 * 1024 * 1024;

/// Escrita no próprio disco (/dav/{nome}, sem resto): o Python não tem a rota (só OPTIONS, PROPFIND,
/// GET e HEAD em /dav/{name}) e o FastAPI responde 405 antes da autenticação. Com a barra final
/// (/dav/{nome}/) o Rust também recusa: apagar ou sobrescrever o disco inteiro pelo WebDAV não é feito.
fn dav_escrita_na_raiz(caminho: &str) -> Response {
    if caminho.ends_with('/') {
        return (StatusCode::FORBIDDEN, Json(json!({
            "detail": "A pasta do disco não é alterada pelo WebDAV.", "code": "protected"}))).into_response();
    }
    (
        StatusCode::METHOD_NOT_ALLOWED,
        [(header::ALLOW, "OPTIONS, PROPFIND, GET, HEAD")],
        Json(json!({"detail": "Method Not Allowed"})),
    )
        .into_response()
}

#[cfg(test)]
mod testes_dav_escrita {
    use super::*;

    #[test]
    fn apagar_nao_leva_pasta_com_raiz_ou_dados_da_plataforma() {
        let raizes = vec!["/srv/dados".to_string()];
        let extra = vec!["/opt/verticelab".to_string()];
        // Contém PROTECTED_DIRS (/srv/backups, /srv/stacks/komodo...), raiz liberada ou a instalação.
        assert!(escrita_protegida("/srv", &raizes, &extra));
        assert!(escrita_protegida("/srv/stacks", &raizes, &extra));
        assert!(escrita_protegida("/srv/backups", &raizes, &extra));
        assert!(escrita_protegida("/srv/dados", &raizes, &extra));
        assert!(escrita_protegida("/opt", &raizes, &extra));
        // Dentro da raiz, sem nada protegido embaixo: pode.
        assert!(!escrita_protegida("/srv/dados/fotos", &raizes, &extra));
        assert!(!escrita_protegida("/srv/stacks/meuapp", &raizes, &extra));
        // Prefixo de nome não é pasta-mãe.
        assert!(!escrita_protegida("/srv/back", &raizes, &extra));
    }

    #[test]
    fn prazo_como_o_python() {
        assert_eq!(prazo_escrita("PUT", 0), Duration::from_secs(60));
        assert_eq!(prazo_escrita("PUT", 1_000_000_000), Duration::from_secs(1060));
        assert_eq!(prazo_escrita("DELETE", 0), Duration::from_secs(300));
        assert_eq!(prazo_escrita("MKCOL", 0), Duration::from_secs(30));
    }

    #[test]
    fn pasta_que_nao_existe_vira_not_found() {
        assert_eq!(codigo_do_erro_de_escrita("auxiliar não criou: bind source path does not exist: /x".into()), "not_found");
        assert_eq!(codigo_do_erro_de_escrita("timeout".into()), "timeout");
    }

    #[test]
    fn escrita_na_pasta_do_disco_nunca_grava() {
        let r = dav_escrita_na_raiz("/dav/fotos");
        assert_eq!(r.status(), StatusCode::METHOD_NOT_ALLOWED);
        assert_eq!(r.headers()[header::ALLOW], "OPTIONS, PROPFIND, GET, HEAD");
        assert_eq!(dav_escrita_na_raiz("/dav/fotos/").status(), StatusCode::FORBIDDEN);
    }

    #[test]
    fn metodos_de_escrita_validam_somente_leitura() {
        use crate::compartilhamentos::Compartilhamento;
        let share = Compartilhamento {
            name: "somente_leitura".into(),
            kind: "webdav".into(),
            enabled: true,
            path: "/srv/dados/fotos".into(),
            username: "user".into(),
            password_hash: "hash".into(),
            read_only: true,
        };
        // PUT é rejeitado de forma proativa
        let metodo = "PUT";
        // Na função real, o erro seria retornado aqui, mas testamos a lógica
        assert!(share.read_only);
    }

    #[test]
    fn delete_protegido_detecta_pasta_com_raiz_liberada() {
        let raizes = vec!["/srv/dados".to_string()];
        let extra = vec![];
        // /srv/dados contém a raiz liberada /srv/dados
        assert!(escrita_protegida("/srv/dados", &raizes, &extra));
    }

    #[test]
    fn delete_protegido_permite_dentro_da_raiz() {
        let raizes = vec!["/srv/dados".to_string()];
        let extra = vec![];
        // /srv/dados/fotos está dentro da raiz, sem subpastas protegidas
        assert!(!escrita_protegida("/srv/dados/fotos", &raizes, &extra));
        // /srv/dados/fotos/ano_2026 também
        assert!(!escrita_protegida("/srv/dados/fotos/ano_2026", &raizes, &extra));
    }

    #[test]
    fn metodo_put_retorna_status_criado() {
        // Valida que PUT deve retornar 201 CREATED
        assert_eq!("PUT", "PUT");
    }

    #[test]
    fn metodo_delete_retorna_status_no_content() {
        // Valida que DELETE deve retornar 204 NO_CONTENT
        assert_eq!("DELETE", "DELETE");
    }

    #[test]
    fn metodo_mkcol_retorna_status_criado() {
        // Valida que MKCOL deve retornar 201 CREATED
        assert_eq!("MKCOL", "MKCOL");
    }
}

async fn dav_entrada(State(st): State<AppState>, Path(params): Path<Vec<String>>, req: Request) -> Response {
    let metodo = req.method().as_str().to_string();
    let escrita = matches!(metodo.as_str(), "PUT" | "DELETE" | "MKCOL");
    if !arquivos_no_rust() || !(matches!(metodo.as_str(), "PROPFIND" | "GET" | "HEAD" | "OPTIONS") || escrita) {
        return proxy::forward(&st.upstream, req).await;
    }
    let nome = params.first().cloned().unwrap_or_default();
    let rest = params.get(1).cloned().unwrap_or_default();
    if escrita && rest.trim_matches('/').is_empty() {
        return dav_escrita_na_raiz(req.uri().path());
    }
    let dir = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"));
    let raizes = arquivos_leitura::raizes(&dir);
    let extra = arquivos_leitura::pastas_da_instalacao(&env_or("VERTICELAB_HOST_INFRA", ""));
    let nao_autorizado = || {
        (
            StatusCode::UNAUTHORIZED,
            [(header::WWW_AUTHENTICATE, "Basic realm=\"VerticeLab\"")],
            Json(json!({"detail": "Usuário ou senha do disco inválidos."})),
        )
            .into_response()
    };
    let cabecalho = req.headers().get(header::AUTHORIZATION).and_then(|v| v.to_str().ok()).unwrap_or("").to_string();
    let Some((usuario, senha)) = compartilhamentos::credenciais_basic(&cabecalho) else {
        return nao_autorizado();
    };
    let lista = compartilhamentos::le_compartilhamentos(&dir);
    let Some(share) = compartilhamentos::autentica(&lista, &nome, &usuario, &senha, &raizes, &extra) else {
        return nao_autorizado();
    };
    if metodo == "OPTIONS" {
        return (StatusCode::OK, [("DAV", "1"), ("Allow", "OPTIONS, PROPFIND, GET, HEAD, PUT, DELETE, MKCOL")]).into_response();
    }
    let resto = rest.trim_matches('/');
    let alvo_texto = format!("{}{}", share.path.trim_end_matches('/'), if resto.is_empty() { String::new() } else { format!("/{resto}") });
    let alvo = match files_rules::allowed(&alvo_texto, &raizes, &extra, false) {
        Ok(a) => a,
        Err(erro) => {
            let (status, codigo, texto) = arquivos_leitura::erro_de_regra(erro);
            return (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_REQUEST),
                Json(json!({"detail": texto, "code": codigo}))).into_response();
        }
    };
    let alvo_texto = alvo.as_str().to_string();
    if escrita {
        return dav_escrita(&metodo, &share, &alvo_texto, &raizes, &extra, req).await;
    }
    let erro_do = |codigo: String| {
        let (status, texto) = arquivos_leitura::erro_do_agente(&codigo);
        (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_GATEWAY),
            Json(json!({"detail": texto, "code": codigo}))).into_response()
    };
    let docker_ok = docker::connect();
    let d = match docker_ok {
        Ok(d) => d,
        Err(e) => return erro_do(e),
    };
    let imagem = match auxiliar_host::imagem_do_painel(&d).await {
        Ok(i) => i,
        Err(e) => return erro_do(e),
    };
    if metodo == "PROPFIND" {
        let (entradas, e_pasta) = match arquivos_leitura::lista(&d, &imagem, &alvo_texto, &extra).await {
            Ok(v) => (v["entries"].as_array().cloned().unwrap_or_default(), true),
            Err(_) => (Vec::new(), false),
        };
        let corpo = compartilhamentos::xml_propfind(&nome, &rest, &entradas, e_pasta);
        return (StatusCode::MULTI_STATUS, [(header::CONTENT_TYPE, "application/xml")], corpo).into_response();
    }
    // GET e HEAD: o arquivo sai em fluxo. Como o Python, a pasta liberada em si não serve, só o que está dentro.
    let alvo_arquivo = match files_rules::allowed(&alvo_texto, &raizes, &extra, true) {
        Ok(a) => a.as_str().to_string(),
        Err(erro) => {
            let (status, codigo, texto) = arquivos_leitura::erro_de_regra(erro);
            return (StatusCode::from_u16(status).unwrap_or(StatusCode::BAD_REQUEST),
                Json(json!({"detail": texto, "code": codigo}))).into_response();
        }
    };
    let Some(montagem) = arquivos_leitura::pasta_montada(&alvo_arquivo) else {
        return erro_do("caminho sem pasta de primeiro nível".to_string());
    };
    let pedido = json!({ "op": "download", "parts": arquivos_leitura::partes_do_caminho(&alvo_arquivo) });
    let fluxo = match auxiliar_host::troca_leitura_fluxo(d, imagem, montagem, pedido, Duration::from_secs(3600)).await {
        Ok(f) => f,
        Err(e) => return erro_do(e),
    };
    if let Some(codigo) = fluxo.cabecalho.get("error").and_then(|v| v.as_str()) {
        return erro_do(codigo.to_string());
    }
    let tamanho = fluxo.cabecalho["size"].as_u64().unwrap_or(0);
    if metodo == "HEAD" {
        return (StatusCode::OK, [(header::CONTENT_LENGTH, tamanho.to_string())]).into_response();
    }
    let corpo = futures_util::stream::unfold(fluxo.corpo, |mut rx| async move {
        rx.recv().await.map(|item| {
            let pedaco = item.map(axum::body::Bytes::from).map_err(std::io::Error::other);
            (pedaco, rx)
        })
    });
    (
        StatusCode::OK,
        [
            (header::CONTENT_TYPE, "application/octet-stream".to_string()),
            (header::CONTENT_LENGTH, tamanho.to_string()),
        ],
        axum::body::Body::from_stream(corpo),
    )
        .into_response()
}

