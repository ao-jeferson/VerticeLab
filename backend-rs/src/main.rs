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
mod ai;
mod auth;
mod authelia;
#[allow(dead_code)] // [R11] preparo, ainda não montado no roteador
mod auth_r11;
#[cfg(test)]
#[path = "testes/auth_r11_rotas.rs"]
mod auth_r11_rotas;
mod catalog;
mod containers_view;
mod gitops_drift;
mod app_dados_pastas;
mod app_endereco;
mod compose_gerado;
mod publicar;
mod publicar_arquivos;
mod publicar_escrita;
mod previa_publicacao;
mod app_dados_copia;
mod setup_leitura;
mod validacao;
mod app_endereco_compose;
mod app_compose_linhas;
mod app_options;
mod imagens_registro;
mod version_notes;
mod app_route;
mod compose_conferencia;
mod compose_variaveis;
mod portas_host;
mod protecao_app;
mod commits_app;
mod recursos_app;
mod clone_apps;
mod backup_estado;
mod atividade_app;
mod dados_risco;
mod docker;
#[allow(dead_code)] // as rotas de grupos usam estas funções na próxima PR
mod networks;
mod credenciais;
mod infra_env;
mod infra_historico;
mod ai_conexoes;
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
mod auxiliar_host;
mod notify;
mod webpush;
mod calendar_ics;
mod feeds;
mod minecraft;
mod trello;
mod release_notes;
mod weather;
mod clima;
mod corpo_json;
mod remote;
mod github_release;
mod widgets_api;
mod uptime_kuma;
mod vikunja;
mod estatico;
mod proxy;
mod rota_liberada;
mod rates;
mod publish;
#[cfg(test)]
mod alvos_teste;
mod historico_atividade;
mod groups;
mod home_layout;
mod home_integrations;
mod network_diagram;
mod todos;
mod wallpapers;
mod shortcuts;
mod alertas_api;
mod resumo_semanal;
mod system;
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
use futures_util::{stream::unfold, Stream};
use publish::{GitConfig, KomodoConfig};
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
    catalog: Arc<Catalog>,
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
    let catalog = Catalog::load(&PathBuf::from(env_or("CATALOG_FILE", "data/catalogo.json")));
    let state = AppState {
        widgets: Arc::new(home_widgets::Store::new(PathBuf::from(data_dir.clone()).join("home-widgets.json"))),
        upstream: proxy::Upstream::new(&env_or("VERTICELAB_PY_UPSTREAM", "http://127.0.0.1:8000")),
        sampler: Arc::new(Mutex::new(system::Sampler::new())),
        amostrador: Arc::new(std::sync::Mutex::new(metricas::Amostrador::new(
            PathBuf::from(env_or("HOST_PROC", "/proc")),
            PathBuf::from("/sys"),
        ))),
        auth,
        catalog: Arc::new(catalog),
        http: reqwest::Client::new(),
        cfg: Arc::new(config_from_env()),
        tailscale_terminal: Arc::new(tailscale_terminal::TerminalState::new(PathBuf::from(data_dir.clone()))),
    };

    metricas::inicia(state.amostrador.clone());
    tokio::spawn(ai_conexoes::roda_laco(state.http.clone()));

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
        .route("/api/containers/:name/logs", get(container_logs))
        .route("/api/apps/:name/protection", get(app_protection_read))
        .route("/api/apps/:name/gitops", get(app_gitops_read))
        .route("/api/apps/:name/route", get(app_route_read))
        .route("/api/containers/:name/action", post(container_action))
        .route("/api/catalog", get(get_catalog))
        .route("/api/catalog/:id", get(get_catalog_app))
        .route("/api/publish", post(publish_app))
        .route("/api/publish/preview", post(publish_preview))
        .route("/api/shortcuts", get(shortcuts::list).post(shortcuts::create))
        .route("/api/notifications/channels", get(alertas_api::canais))
        .route("/api/alerts/settings", get(alertas_api::ajustes).put(alertas_api::atualiza_ajustes))
        .route("/api/alerts/history", get(alertas_api::historico))
        .route("/api/alerts/mute", put(alertas_api::silencio))
        .route("/api/notifications/channels/:channel", put(alertas_api::atualiza_canal))
        .route("/api/notifications/test/:channel", post(alertas_api::testa_canal))
        .route("/api/shortcuts/:item_id", delete(shortcuts::delete))
        .route("/api/authelia/plan", get(authelia_plan))
        .route("/api/authelia/apply", post(authelia_apply))
        .route("/api/stream", get(stream))
        .route("/api/widgets", get(widgets_list).post(widgets_create))
        .route("/api/home-layout", put(home_layout::put))
        .route("/api/home-integrations", get(home_integrations::list))
        .route("/api/home-integrations/:kind", put(home_integrations::put).delete(home_integrations::delete))
        .route("/api/home-integrations/:kind/test", post(home_integrations::test))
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
        .route("/api/credentials", get(credentials_list))
        .route("/api/credentials/:name", put(credentials_save).delete(credentials_delete))
        .route("/api/env", get(env_list))
        .route("/api/env/history", get(env_history))
        .route("/api/env/history/compare", get(env_history_compare))
        .route("/api/ai/connections", get(ai_connections_list))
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
        // Corpo JSON ilegível: a resposta do FastAPI sai só depois da sessão (responde_corpo_recusado).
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
    let users_ready: Vec<String> = st.auth.authelia_users().into_iter().map(|(name, _, _)| name).collect();
    let users_missing = st.auth.authelia_missing();
    let authelia_on = if st.cfg.domain.is_empty() { None } else { authelia_present().await };
    match authelia_build(&st) {
        Err(resp) => resp,
        Ok(None) => Json(json!({
            "status": "sem_dominio", "domain": "", "sso_on": false, "files": [], "env_keys": [],
            "panel_middlewares": "", "authelia_on": authelia_on,
            "apply_enabled": env_or("VL_AUTHELIA_APPLY", "") == "1",
            "users_ready": users_ready, "users_missing": users_missing,
            "authelia_dir": env_or("VL_AUTHELIA_DIR", "/srv/stacks/authelia/authelia"),
            "message": "Sem domínio o Authelia não protege nada. O painel segue com a senha local e nada muda."
        })).into_response(),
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
                "sso_on": plan.sso_on,
                "authelia_on": authelia_on,
                "files": files,
                "env_keys": env_keys,
                "panel_middlewares": plan.panel_middlewares,
                "apply_enabled": env_or("VL_AUTHELIA_APPLY", "") == "1",
                "users_ready": users_ready,
                "users_missing": users_missing,
                "authelia_dir": env_or("VL_AUTHELIA_DIR", "/srv/stacks/authelia/authelia"),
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
    if st.auth.authelia_users().is_empty() {
        return err(StatusCode::BAD_REQUEST, "Nenhum usuário pronto para o Authelia: entre no painel com a senha local (ou troque a senha) para gerar o hash, depois aplique de novo. Nada foi alterado.");
    }
    let infra = env_or("VERTICELAB_HOST_INFRA", "");
    let dir = env_or("VL_AUTHELIA_DIR", "/srv/stacks/authelia/authelia");
    if let Err(e) = authelia::apply_plan(&dir, &infra, &plan) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, format!("Não consegui gravar a configuração do Authelia: {e}"));
    }
    Json(json!({
        "status": "gravado",
        "message": format!("Configuração gravada. Instale ou reinicie o Authelia, confira o login em auth.{} e só então ligue VERTICELAB_SSO=1 no infra/.env e aplique a configuração do painel.", plan.domain)
    }))
    .into_response()
}

// ---------- sistema e Docker ----------

async fn host_volumes_view() -> Response {
    let mountinfo = std::fs::read_to_string(PathBuf::from(env_or("HOST_PROC", "/proc")).join("1/mountinfo")).unwrap_or_default();
    Json(json!({"volumes": rotas_host::install_volumes(&mountinfo, std::path::Path::new("/sys"))})).into_response()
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
        Ok(d) => containers_view::lista_ao_vivo(&d, &st.catalog, &lan_ip).await,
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

async fn container_action(Path(name): Path<String>, Query(q): Query<ActionQuery>) -> Response {
    if !docker::is_valid_name(&name) {
        return err(StatusCode::BAD_REQUEST, "nome inválido");
    }
    if !matches!(q.action.as_str(), "start" | "stop" | "restart") {
        return err(StatusCode::BAD_REQUEST, "ação inválida");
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
    Json(st.catalog.list(&q.q, &q.category, &q.sort, q.page, q.per_page, &installed, &st.cfg.domain, authelia)).into_response()
}

async fn authelia_present() -> Option<bool> {
    match docker::connect() {
        Ok(d) => docker::creates_authelia(&d).await,
        Err(_) => None,
    }
}

/// Ações de administrador que não aparecem para usuário comum (ADMIN_ACTIVITY em app/api/deps.py).
const ATIVIDADE_ADMIN: [&str; 8] = ["servidor", "auth", "autenticação", "usuários", "setup", "configuração", "terminal", "notificações"];

/// GET /api/apps/{name}/gitops: o que o compose pede contra o que roda, com commits, atividade e backup (app_gitops do Python).
/// Pendente: o Python responde até a paridade do CI; o estado "deploying" depende da fila em memória do Python.
async fn app_gitops_read(State(st): State<AppState>, Path(name): Path<String>) -> Response {
    let valido = !name.is_empty()
        && name.len() <= 127
        && name.chars().next().is_some_and(|c| c.is_ascii_alphanumeric())
        && name.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'));
    if !valido {
        return err(StatusCode::BAD_REQUEST, "Nome de app inválido");
    }
    let dir = clone_apps::caminho();
    let repo_ready = clone_apps::pronto(&dir);
    let compose = clone_apps::compose_do_app(&dir, &name, clone_apps::APPS_DIR);
    let app_exists = repo_ready && compose.is_some();
    let lan_ip = std::env::var("LAN_IP").unwrap_or_default();
    let containers: Vec<Value> = match docker::connect() {
        Ok(d) => containers_view::lista_ao_vivo(&d, &st.catalog, &lan_ip).await.unwrap_or_default(),
        Err(_) => Vec::new(),
    };
    let running = containers.iter().find(|c| c.get("name").and_then(Value::as_str) == Some(name.as_str())).cloned();
    let resources = recursos_app::recursos(&containers, &name);
    let imagens: Option<std::collections::HashMap<String, String>> = compose.as_deref().map(|c| {
        recursos_app::service_images(c)
            .as_object()
            .map(|m| m.iter().map(|(k, x)| (k.clone(), x.as_str().unwrap_or("").to_string())).collect())
            .unwrap_or_default()
    });
    let drift = gitops_drift::drift(&gitops_drift::Estado {
        nome: &name,
        repo_sincronizado: repo_ready,
        pasta_existe: app_exists,
        implantando: false,
        container: running.as_ref(),
        imagens,
    });
    // Commits: o erro do Git vem formatado como _run_git no Python.
    let (commits, commits_error) = if repo_ready {
        match clone_apps::log_do_app(&dir, &name, clone_apps::APPS_DIR, 10) {
            Ok(saida) => (commits_app::parse_commits(&saida), String::new()),
            Err(stderr) => (Vec::new(), clone_apps::formata_erro_git(&stderr)),
        }
    } else {
        (Vec::new(), String::new())
    };
    let banco = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab")).join("history.db");
    let activity = atividade_app::le_do_banco(&banco, 10, &name, "", &ATIVIDADE_ADMIN[..]).unwrap_or_default();
    let last_deploy = atividade_app::le_do_banco(&banco, 1, &format!("publicar {name} "), "publicar", &[])
        .ok()
        .and_then(|v| v.into_iter().next())
        .unwrap_or(Value::Null);
    let volumes = protecao_app::volumes_do_app_catalogo(&st.catalog, &name);
    let data_warning = if running.is_some() && volumes.as_array().is_some_and(|v| !v.is_empty()) {
        dados_risco::data_warning(&name, &volumes.as_array().unwrap().iter().filter_map(|x| x.as_str().map(str::to_string)).collect::<Vec<_>>(), compose.as_deref())
    } else {
        Value::Null
    };
    let backup = match backup_estado::carrega(&backup_estado::caminho_padrao()) {
        Ok(estado) => backup_estado::visao_do_app(&estado, &name),
        Err(_) => json!({"frequency": "off", "last": null, "last_ok": null}),
    };
    let last_commit = commits.first().cloned().unwrap_or(Value::Null);
    Json(json!({
        "app": name,
        "data_warning": data_warning,
        "git": {
            "configured": !st.cfg.git.repo_url.is_empty(),
            "synced": repo_ready,
            "branch": st.cfg.git.branch,
            "app_path": format!("{}/{name}", clone_apps::APPS_DIR),
            "app_exists": app_exists,
            "last_commit": last_commit,
            "error": commits_error,
        },
        "runtime": running,
        "containers": resources,
        "drift": drift,
        "timeline": {"commits": commits, "activity": activity},
        "last_deploy": last_deploy,
        "backup": backup,
    }))
    .into_response()
}

/// GET /api/apps/{name}/protection: proteções do app pelo compose do clone, com data_risk (pendente: o Python responde).
async fn app_protection_read(State(st): State<AppState>, Path(name): Path<String>) -> Response {
    let valido = !name.is_empty()
        && name.len() <= 127
        && name.chars().next().is_some_and(|c| c.is_ascii_alphanumeric())
        && name.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'));
    if !valido {
        return err(StatusCode::BAD_REQUEST, "Nome de app inválido.");
    }
    let dir = clone_apps::caminho();
    if !clone_apps::pronto(&dir) {
        return err(StatusCode::CONFLICT, "Repositório de apps ainda não configurado.");
    }
    let trabalho = clone_apps::compose_do_app(&dir, &name, clone_apps::APPS_DIR);
    let head = clone_apps::compose_do_head(&dir, &name, clone_apps::APPS_DIR);
    let volumes = protecao_app::volumes_do_app_catalogo(&st.catalog, &name);
    // _container_exists do Python: qualquer falha conta como "não existe".
    let em_uso = match docker::connect() {
        Ok(d) => d.inspect_container(&name, None).await.is_ok(),
        Err(_) => false,
    };
    match protecao_app::resposta(trabalho.as_deref(), head.as_deref(), &name, &volumes, em_uso) {
        Ok(v) => Json(v).into_response(),
        Err(msg) => err(StatusCode::NOT_FOUND, msg),
    }
}

/// GET /api/apps/{name}/route: endereço atual do app no domínio (app_route_state).
async fn app_route_read(State(st): State<AppState>, Path(name): Path<String>) -> Response {
    let dir = clone_apps::caminho();
    if !clone_apps::pronto(&dir) {
        return err(StatusCode::CONFLICT, "Repositório de apps ainda não configurado.");
    }
    let trabalho = clone_apps::compose_do_app(&dir, &name, clone_apps::APPS_DIR);
    let head = clone_apps::compose_do_head(&dir, &name, clone_apps::APPS_DIR);
    let volumes = protecao_app::volumes_do_app_catalogo(&st.catalog, &name);
    let em_uso = match docker::connect() {
        Ok(d) => d.inspect_container(&name, None).await.is_ok(),
        Err(_) => false,
    };
    let risco = protecao_app::risco_de_dados(trabalho.as_deref(), head.as_deref(), &name, &volumes, em_uso);
    let dominio = domain_env();
    match app_route::estado(trabalho.as_deref(), &name, &dominio, risco) {
        Some(v) => Json(v).into_response(),
        None => err(StatusCode::NOT_FOUND, "Este app não está no repositório de apps."),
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
    match st.catalog.detail(&id, is_installed) {
        Some(v) => Json(v).into_response(),
        None => err(StatusCode::NOT_FOUND, "App não encontrado no catálogo"),
    }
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

/// POST /api/publish/preview: gera ou confere o docker-compose.yml sem tocar no Git nem no
/// Komodo, na mesma ordem do Python (preview_publish): valida, confere as portas escolhidas
/// (409), monta o compose com o volume escolhido e confere o compose inteiro (_check_compose).
/// Com erro na conferência volta cedo, zerando data_warning, risks, images e changes.
async fn publish_preview(State(st): State<AppState>, Json(corpo): Json<Value>) -> Response {
    let (entrada, do_catalogo) = match valida_pedido(&st, &corpo) {
        Ok(v) => v,
        Err(r) => return r,
    };
    // Um cliente Docker para container, dono da imagem, rede extra, Compose e registro.
    // Sem cliente é o `_registry_client` None do Python.
    let docker = bollard::Docker::connect_with_defaults().ok();
    let container_existe = container_existe(docker.as_ref(), corpo["app_id"].as_str().unwrap_or("")).await;
    let m = match monta_do_pedido(&corpo, entrada, do_catalogo, container_existe).await {
        Ok(m) => m,
        Err(r) => return r,
    };
    let checked = confere_do_pedido(&st, &corpo, &m, docker.as_ref()).await;
    let compose = &m.compose;
    if previa_publicacao::tem_erros(&checked) {
        return Json(previa_publicacao::resposta(compose, checked, None, Vec::new(), Vec::new(), Vec::new())).into_response();
    }
    // Sem erro: aviso de dados, riscos, imagens no registro e diferença com o Git.
    let aviso = app_dados_copia::aviso_de_dados(m.container_existe, m.gravado.as_deref(), &m.app, &pastas_do_aviso(&corpo, &m));
    let riscos = app_options::riscos(compose, &m.app);
    let imagens = imagens_registro::estados(docker.as_ref(), Some(compose), true).await;
    let mudancas: Vec<String> = clone_apps::compose_do_head(&m.clone, &m.app, clone_apps::APPS_DIR)
        .map(|atual| version_notes::mudancas(&atual, compose))
        .unwrap_or_default();
    Json(previa_publicacao::resposta(compose, checked, aviso, riscos, imagens, mudancas)).into_response()
}

/// O que o preview e o publish montam do pedido (_check_host_ports e _build_app_compose).
struct Montado {
    app: String,
    compose: String,
    entrada: Value,
    do_catalogo: Option<Vec<String>>,
    custom: bool,
    container_existe: bool,
    /// Portas do servidor com dono (_host_ports_in_use).
    usadas: std::collections::BTreeSet<i64>,
    clone: PathBuf,
    /// Compose do app no clone antes de gravar.
    gravado: Option<String>,
    curado: bool,
    dominio: String,
    lan: String,
}

fn responde((status, detalhe): (StatusCode, Value)) -> Response {
    (status, Json(detalhe)).into_response()
}

/// Regras do pedido (_validate_publish_request), com as pastas de dados do catálogo.
fn valida_pedido(st: &AppState, corpo: &Value) -> Result<(Value, Option<Vec<String>>), Response> {
    let entrada = st.catalog.entrada(corpo["app_id"].as_str().unwrap_or(""));
    let do_catalogo: Option<Vec<String>> = entrada["volumes"]
        .as_array()
        .map(|a| a.iter().filter_map(|v| v.as_str().map(String::from)).collect());
    publicar::valida(corpo, do_catalogo.as_deref()).map_err(responde)?;
    Ok((entrada, do_catalogo))
}

/// _container_exists: qualquer falha conta como "não existe".
async fn container_existe(docker: Option<&bollard::Docker>, app: &str) -> bool {
    match docker {
        Some(d) => d.inspect_container(app, None).await.is_ok(),
        None => false,
    }
}

/// Portas escolhidas com dono (409), volume escolhido (400), porta do host sem domínio (409) e o compose.
async fn monta_do_pedido(corpo: &Value, entrada: Value, do_catalogo: Option<Vec<String>>, container_existe: bool) -> Result<Montado, Response> {
    let app = corpo["app_id"].as_str().unwrap_or("").to_string();
    let dominio = domain_env();
    let custom = previa_publicacao::custom(corpo).is_some();
    // Portas do servidor: as dos composes do clone, as reservadas e as em escuta (_host_ports_in_use).
    let clone = clone_apps::caminho();
    let composes = portas_host::composes_do_clone(&clone.join(clone_apps::APPS_DIR));
    let escutando = portas_host::le_escutando();
    let (usadas, proprias) = portas_host::em_uso(&composes, &app, &escutando);
    // Porta escolhida pela pessoa que já tem dono: 409 antes de montar o compose.
    let quer = previa_publicacao::portas_escolhidas(corpo, &dominio, container_existe);
    if let Some(detalhe) = previa_publicacao::conflito_de_portas(&quer, &usadas) {
        return Err(err(StatusCode::CONFLICT, detalhe));
    }
    // Volume de instalação/dados escolhido: precisa existir e aceitar escrita (400).
    let mountinfo = std::fs::read_to_string(PathBuf::from(env_or("HOST_PROC", "/proc")).join("1/mountinfo")).unwrap_or_default();
    let volumes: Vec<(String, bool)> = rotas_host::install_volumes(&mountinfo, std::path::Path::new("/sys"))
        .iter()
        .filter_map(|v| Some((v["mount"].as_str()?.to_string(), v["read_only"].as_bool().unwrap_or(false))))
        .collect();
    let raiz = publicar::raiz_do_pedido(corpo, &volumes).map_err(responde)?;
    // Porta do host sem domínio (_app_host_port): só no compose gerado fora da rede do servidor.
    let porta_host = if dominio.is_empty() && !custom && previa_publicacao::rede(corpo) != "host" {
        let extra: std::collections::BTreeSet<i64> = corpo["options"]["ports"]
            .as_array()
            .map(|a| a.iter().filter_map(|p| p["host"].as_i64()).collect())
            .unwrap_or_default();
        match portas_host::porta_do_app(corpo["port"].as_i64().unwrap_or(80), corpo["options"]["host_port"].as_i64(), &usadas, &proprias, &extra) {
            Some(p) => Some(p),
            None => return Err(err(StatusCode::CONFLICT, "Não há porta livre no servidor para este app.")),
        }
    } else {
        None
    };
    // Modo direto do roteador: sem banco, o Python segue como não direto (_router_labels).
    let direta = setup_leitura::valor("exposure").await.map(|v| setup_leitura::direta(v.as_deref())).unwrap_or(false);
    let gravado = clone_apps::compose_do_app(&clone, &app, clone_apps::APPS_DIR);
    let curado = entrada["origin"].as_str() == Some("curado");
    let lan = lan_ip();
    let ctx = publicar::ContextoCompose {
        dominio: &dominio,
        direta,
        porta_host,
        raiz: &raiz,
        mantidas: publicar::mantidas_do_pedido(corpo, gravado.as_deref(), &app),
        https_catalogo: if curado { entrada["https_port"].as_i64() } else { None },
        porta_catalogo: if curado { entrada["port"].as_i64() } else { None },
        lan: &lan,
    };
    let compose = publicar::monta_compose(corpo, do_catalogo.as_deref(), &ctx).map_err(responde)?;
    Ok(Montado { app, compose, entrada, do_catalogo, custom, container_existe, usadas, clone, gravado, curado, dominio, lan })
}

/// Conferência do compose (_check_compose), na ordem do Python.
async fn confere_do_pedido(st: &AppState, corpo: &Value, m: &Montado, docker: Option<&bollard::Docker>) -> Value {
    let (app, compose) = (&m.app, &m.compose);
    let mut checked = compose_conferencia::conferir_com_docker(docker, compose, app).await;
    if !previa_publicacao::tem_erros(&checked) {
        let usuario = usuario_do_app(&m.entrada, m.curado, docker, compose).await;
        let pastas: Vec<String> = app_dados_copia::montadas_do_servico(compose, app).into_iter().map(|(_, host)| host).collect();
        let aviso = previa_publicacao::aviso_de_dono(&usuario, &pastas, previa_publicacao::dono_da_pasta);
        if !aviso.is_empty() {
            previa_publicacao::empurra(&mut checked, "warnings", aviso);
        }
    }
    let extra = previa_publicacao::rede_extra(corpo);
    if !extra.is_empty() && !previa_publicacao::tem_erros(&checked) && !rede_existe(docker, &extra).await {
        previa_publicacao::empurra(
            &mut checked,
            "errors",
            format!("A rede {extra} não existe neste servidor. Escolha outra na lista de redes."),
        );
    }
    if let Some(livre) = previa_publicacao::livre_na_raiz() {
        let baixo = previa_publicacao::disco_baixo(livre);
        if !baixo.is_empty() {
            if let Some(avisos) = checked["warnings"].as_array_mut() {
                avisos.insert(0, json!({"line": null, "message": baixo}));
            }
        }
    }
    if !previa_publicacao::tem_erros(&checked) {
        // Só consulta o Komodo se houver variável sem valor digitado, como no Python.
        let digitados = previa_publicacao::segredos_digitados(corpo);
        let precisa_komodo = compose_variaveis::variaveis_ordenadas(compose).iter().any(|(nome, _)| !digitados.contains(nome));
        let salvas = if precisa_komodo {
            previa_publicacao::variaveis_do_komodo(&st.http, &st.cfg.komodo.url, app).await
        } else {
            Some(std::collections::BTreeSet::new())
        };
        previa_publicacao::confere_variaveis(corpo, compose, salvas.as_ref(), &st.cfg.komodo.sync_name, &mut checked);
    }
    if m.custom && !previa_publicacao::tem_erros(&checked) {
        // No editado à mão confere também portas e pastas, que o formulário já garante.
        let tomadas: Vec<String> = portas_host::portas_do_compose(compose)
            .iter()
            .filter(|p| m.usadas.contains(p))
            .map(|p| p.to_string())
            .collect();
        if !tomadas.is_empty() {
            previa_publicacao::empurra(
                &mut checked,
                "errors",
                format!("A porta {} do servidor já está em uso. Escolha outra.", tomadas.join(", ")),
            );
        }
        let conhecidas: Vec<String> = m.do_catalogo.clone().unwrap_or_default();
        let faltam = app_dados_copia::nao_salvas(&conhecidas, &app_dados_copia::montadas_do_servico(compose, app));
        if !faltam.is_empty() {
            previa_publicacao::empurra(
                &mut checked,
                "warnings",
                format!(
                    "O app guarda dados em {}, e o arquivo não liga isso a uma pasta do servidor. Os dados somem ao recriar o container.",
                    faltam.join(", ")
                ),
            );
        }
    }
    checked
}

/// Pastas do aviso de dados (_publish_data_warning): no editado à mão, as do catálogo.
fn pastas_do_aviso(corpo: &Value, m: &Montado) -> Vec<String> {
    if m.custom {
        m.do_catalogo.clone().unwrap_or_default()
    } else {
        publicar::pastas_do_pedido(corpo, m.do_catalogo.as_deref()).unwrap_or_default()
    }
}

/// Uma publicação por vez no clone, como o _repo_lock do Python dentro deste processo.
static CLONE_EM_USO: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());

fn falha((status, detalhe): publicar_escrita::Falha) -> Response {
    err(StatusCode::from_u16(status).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR), detalhe)
}

/// POST /api/publish: grava o compose do app no Git e pede o deploy ao Komodo, na ordem do
/// Python (publish_app): regras, Authelia, backup em andamento, clone igual ao remoto, aviso de
/// dados (409), portas (409), compose, conferência (400), imagem no registro (409), riscos (403/409),
/// senhas com Resource Sync (409); depois grava, faz commit e push, ajusta as pastas e pede o deploy.
/// Login com a senha do painel (login_mode "panel") confirma a senha e cria a conta no app: isso é da
/// família de auth e segue no Python, que recebe o pedido inteiro.
async fn publish_app(State(st): State<AppState>, Extension(user): Extension<SessionUser>, req: axum::extract::Request) -> Response {
    let (partes, corpo_bruto) = req.into_parts();
    let bytes = match axum::body::to_bytes(corpo_bruto, 1024 * 1024).await {
        Ok(b) => b,
        Err(_) => return err(StatusCode::PAYLOAD_TOO_LARGE, "Corpo grande demais."),
    };
    let Ok(mut corpo) = serde_json::from_slice::<Value>(&bytes) else {
        return proxy::forward(&st.upstream, axum::extract::Request::from_parts(partes, axum::body::Body::from(bytes))).await;
    };
    if corpo["options"]["login_mode"].as_str() == Some("panel") {
        return proxy::forward(&st.upstream, axum::extract::Request::from_parts(partes, axum::body::Body::from(bytes))).await;
    }
    let (entrada, do_catalogo) = match valida_pedido(&st, &corpo) {
        Ok(v) => v,
        Err(r) => return r,
    };
    let app = corpo["app_id"].as_str().unwrap_or("").to_string();
    let dominio = domain_env();
    let custom = previa_publicacao::custom(&corpo).is_some();
    let docker = bollard::Docker::connect_with_defaults().ok();
    let mut nota_authelia = String::new();
    if !dominio.is_empty() && corpo["auth_mode"].as_str().unwrap_or("auth") == "auth" && !custom && authelia_present().await == Some(false) {
        // O Authelia nunca impede a instalação: sem ele ligado, o app sai sem a proteção, com aviso.
        corpo["auth_mode"] = json!("public");
        nota_authelia = "O Authelia não está ligado: o app foi publicado sem o login dele. Ligue o Authelia para proteger o acesso.".into();
    }
    if let Err(f) = publicar_escrita::recusa_durante_backup(docker.as_ref(), &app).await {
        return falha(f);
    }
    let tem_opcoes = !corpo["options"].is_null();
    let repo = publicar_escrita::Repo::da_config();
    let trava = CLONE_EM_USO.lock().await;
    // Antes de montar o compose: a escolha da porta olha os apps já publicados no repositório.
    let r = repo.clone();
    match tokio::task::spawn_blocking(move || publicar_escrita::sincroniza(&r)).await {
        Ok(Ok(())) => {}
        Ok(Err(f)) => return falha(f),
        Err(e) => return err(StatusCode::INTERNAL_SERVER_ERROR, e.to_string()),
    }
    let existe = container_existe(docker.as_ref(), &app).await;
    if !(custom && !tem_opcoes) {
        let gravado = clone_apps::compose_do_app(&repo.dir, &app, clone_apps::APPS_DIR);
        let pastas = if custom { do_catalogo.clone().unwrap_or_default() } else { publicar::pastas_do_pedido(&corpo, do_catalogo.as_deref()).unwrap_or_default() };
        let aviso = app_dados_copia::aviso_de_dados(existe, gravado.as_deref(), &app, &pastas);
        if let Some(aviso) = aviso.filter(|_| !corpo["accept_data_loss"].as_bool().unwrap_or(false)) {
            let pastas: Vec<&str> = aviso["folders"].as_array().map(|a| a.iter().filter_map(Value::as_str).collect()).unwrap_or_default();
            return err(StatusCode::CONFLICT, format!(
                "Os dados de {app} em {} estão só dentro do container e seriam apagados. Copie os dados antes e confirme na tela de instalação.",
                pastas.join(", ")
            ));
        }
    }
    let m = match monta_do_pedido(&corpo, entrada, do_catalogo, existe).await {
        Ok(m) => m,
        Err(r) => return r,
    };
    let compose = m.compose.clone();
    if tem_opcoes {
        let checked = confere_do_pedido(&st, &corpo, &m, docker.as_ref()).await;
        if let Some(primeiro) = checked["errors"].as_array().and_then(|e| e.first()) {
            return err(StatusCode::BAD_REQUEST, format!("Nada foi publicado. {}", primeiro["message"].as_str().unwrap_or("")));
        }
        let consulta = if corpo["accept_image"].as_bool().unwrap_or(false) { None } else { docker.as_ref() };
        let estados = imagens_registro::estados(consulta, Some(&compose), true).await;
        if let Some(falta) = estados.iter().find(|e| e["state"] == "missing") {
            return err(StatusCode::CONFLICT, format!(
                "Nada foi publicado. A imagem {} não foi encontrada no registro. Confira o nome na documentação do app.",
                falta["image"].as_str().unwrap_or("")
            ));
        }
    }
    let riscos = app_options::riscos(&compose, &app);
    if !riscos.is_empty() {
        if !user.is_admin {
            return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
        }
        if tem_opcoes && !corpo["accept_risks"].as_bool().unwrap_or(false) {
            return err(StatusCode::CONFLICT, format!("Confirme o acesso ao servidor antes de publicar. {}", riscos.join(" ")));
        }
    }
    let segredos = if tem_opcoes { publicar_arquivos::segredos(&corpo["options"]) } else { Vec::new() };
    let sync_name = st.cfg.komodo.sync_name.trim().to_string();
    if !segredos.is_empty() && !sync_name.is_empty() {
        let nomes: Vec<&str> = segredos.iter().map(|(n, _)| n.as_str()).collect();
        return err(StatusCode::CONFLICT, format!(
            "Este painel usa um Resource Sync do Komodo, que apagaria a senha. Cadastre {} no Komodo e deixe o valor em branco aqui.",
            nomes.join(", ")
        ));
    }
    let sub = corpo["subdomain"].as_str().filter(|s| !s.trim().is_empty()).unwrap_or(&app).trim().to_lowercase();
    let https = if m.curado { m.entrada["https_port"].as_i64() } else { None };
    let url = app_endereco_compose::url_do_app(&compose, &app, &sub, &m.dominio, &m.lan, https, corpo["port"].as_i64().unwrap_or(0));
    // _fill_address também troca {endereco} e {host} nas variáveis que vão para o .env.example.
    // O endereço sai do compose, e a troca nas variáveis não muda rede nem portas: é o mesmo `url`.
    if let Some(itens) = corpo["options"]["env"].as_array_mut() {
        let marcada = itens.iter().any(|e| e["value"].as_str().is_some_and(|v| v.contains("{endereco}") || v.contains("{host}")));
        if marcada {
            let host = url.split_once("://").map(|(_, h)| h.to_string()).unwrap_or_default();
            for item in itens.iter_mut().filter(|e| !e["secret"].as_bool().unwrap_or(false)) {
                if let Some(v) = item["value"].as_str() {
                    item["value"] = json!(v.replace("{endereco}", &url).replace("{host}", &host));
                }
            }
        }
    }
    let antes = publicar_escrita::compose_publicado(&repo, &app);
    let existe_exemplo = repo.dir.join(clone_apps::APPS_DIR).join(&app).join(".env.example").exists();
    let arquivos = publicar_arquivos::arquivos_do_pedido(&corpo, &compose, existe_exemplo);
    let (r, a, lista) = (repo.clone(), app.clone(), arquivos.clone());
    let mudou = match tokio::task::spawn_blocking(move || publicar_escrita::grava(&r, &a, &lista)).await {
        Ok(Ok(m)) => m,
        Ok(Err(f)) => return falha(f),
        Err(e) => return err(StatusCode::INTERNAL_SERVER_ERROR, e.to_string()),
    };
    if mudou {
        let instalado = publicar_escrita::imagens_rodando(docker.as_ref(), &app).await;
        let entrando = publicar_escrita::com_digests(docker.as_ref(), &version_notes::imagens(&compose)).await;
        let mudancas = if antes.is_empty() { Vec::new() } else { version_notes::mudancas(&antes, &compose) };
        let mensagem = version_notes::mensagem(&format!("feat(app): publica {app} via VerticeLab"), &user.username, "Loja", &instalado, &entrando, &mudancas);
        let r = repo.clone();
        match tokio::task::spawn_blocking(move || publicar_escrita::commit_e_push(&r, &mensagem)).await {
            Ok(Ok(())) => {}
            Ok(Err(f)) => return falha(f),
            Err(e) => return err(StatusCode::INTERNAL_SERVER_ERROR, e.to_string()),
        }
    }
    drop(trava);
    let dados = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"));
    if let Err(e) = historico_atividade::registra(&dados, "publicar", &format!("{app} enviado ao Git e ao Komodo")) {
        eprintln!("[historico] não gravou publicar: {e}");
    }
    let aviso_pastas = if custom && !tem_opcoes {
        String::new()
    } else {
        let usuario = usuario_do_app(&m.entrada, m.curado, docker.as_ref(), &compose).await;
        publicar_escrita::prepara_pastas(docker.as_ref(), &app, &compose, &usuario).await
    };
    // O estado "implantando" do Python (DEPLOYS) fica na memória dele e não vê este deploy.
    let komodo = publicar_escrita::Komodo::da_config(&st.http, &sync_name);
    let (avisos, update_id) = komodo.sincroniza_e_implanta(&repo.dir, &app, &segredos, corpo["server"].as_str().unwrap_or("")).await;
    if !st.cfg.webhook.is_empty() {
        let onde = if url.is_empty() { String::new() } else { format!(" em {url}") };
        let _ = st
            .http
            .post(&st.cfg.webhook)
            .json(&json!({"content": format!("🚀 VerticeLab: App `{app}` publicada{onde}")}))
            .timeout(Duration::from_secs(2))
            .send()
            .await;
    }
    let mut msg = if avisos.is_empty() {
        format!("App {app} enviada para o Git e enviada ao Komodo para deploy")
    } else {
        format!("App {app} enviada para o Git, mas o Komodo não confirmou o deploy: {}", avisos.join("; "))
    };
    if m.dominio.is_empty() && corpo["auth_mode"].as_str().unwrap_or("auth") == "auth" {
        msg.push_str(". Sem domínio, o app abre direto pela porta");
    }
    if !aviso_pastas.is_empty() {
        msg.push_str(&format!(". {aviso_pastas}"));
    }
    if !nota_authelia.is_empty() {
        msg = format!("{msg}. {nota_authelia}");
    }
    Json(json!({
        "status": "published",
        "folder_warning": aviso_pastas,
        "message": msg,
        "url": url,
        "komodo_warnings": avisos,
        "update_id": update_id,
        "aviso": nota_authelia,
    }))
    .into_response()
}

/// IP do servidor na rede local (admin_sync.read_setting("LAN_IP")): infra/.env, senão o ambiente.
fn lan_ip() -> String {
    if let Ok(caminho) = infra_env::caminho() {
        if let Ok(texto) = std::fs::read_to_string(&caminho) {
            if let Some(valor) = infra_env::le_pares(&texto).get("LAN_IP") {
                return valor.trim().to_string();
            }
        }
    }
    std::env::var("LAN_IP").unwrap_or_default().trim().to_string()
}

/// Usuário que o app roda (_app_user): o do catálogo curado, ou o que a primeira imagem
/// do compose declara no servidor. Vazio se não souber, como no Python.
async fn usuario_do_app(entrada: &Value, curado: bool, docker: Option<&bollard::Docker>, compose: &str) -> String {
    if curado {
        if let Some(u) = entrada["user"].as_str().filter(|u| !u.is_empty()) {
            return u.to_string();
        }
    }
    let Some(docker) = docker else { return String::new() };
    for imagem in compose_conferencia::imagens(compose) {
        if imagem.contains('$') {
            continue;
        }
        return match docker.inspect_image(&imagem).await {
            Ok(info) => info.config.and_then(|c| c.user).unwrap_or_default(),
            Err(_) => String::new(),
        };
    }
    String::new()
}

/// A rede existe neste servidor (_network_exists)? Sem Docker não dá para conferir: segue.
async fn rede_existe(docker: Option<&bollard::Docker>, rede: &str) -> bool {
    let Some(docker) = docker else { return true };
    match docker.inspect_network(rede, None::<bollard::network::InspectNetworkOptions<String>>).await {
        Ok(_) => true,
        Err(bollard::errors::Error::DockerResponseServerError { status_code: 404, .. }) => false,
        Err(_) => true,
    }
}
