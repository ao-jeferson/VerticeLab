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
mod remote;
mod github_release;
mod widgets_api;
mod uptime_kuma;
mod vikunja;
mod proxy;
mod rota_liberada;
mod rates;
mod publish;
mod historico_atividade;
mod groups;
mod home_layout;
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
    catalog: Arc<Catalog>,
    http: reqwest::Client,
    cfg: Arc<Config>,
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
        widgets: Arc::new(home_widgets::Store::new(PathBuf::from(data_dir).join("home-widgets.json"))),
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
    };

    metricas::inicia(state.amostrador.clone());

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
        .route("/api/env", get(env_list))
        .route("/api/env/history", get(env_history))
        .route("/api/env/history/compare", get(env_history_compare))
        .route("/api/widgets/:id/weather", get(widgets_weather))
        .route("/api/widgets/:id/rates", get(widgets_rates))
        .route("/api/widgets/:id/uptime-kuma", get(widgets_uptime_kuma))
        .route("/api/widgets/:id/github", get(widgets_github))
        .route("/api/widgets/:id/vikunja", get(widgets_vikunja))
        .route("/api/system/sensors", get(leituras::system_sensors))
        .route("/api/containers/:name/inspect", get(container_inspect))
        .route("/api/weather", get(leituras::weather))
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
        .route("/ws/terminal/:name", get(ws_terminal))
        // Tudo o que o Rust não atende segue para o Python (ainda existente). Auth das rotas repassadas é do Python.
        .fallback(proxy_fallback)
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
    if !path.starts_with("/api/") || access::is_public(&path) {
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

/// Sonda da frente Rust. Devolve tudo o que o Python devolve, com `backend: rust`. Só diz "ok"
/// se o Python atrás responder com status ok e a mesma versão do Rust; senão falha (503).
/// O atualizador lê esta rota para decidir se volta a versão anterior.
async fn health(State(st): State<AppState>) -> impl IntoResponse {
    let python = st.upstream.get_json("/api/health").await;
    let (codigo, corpo) = sonda_saude(python, &release_notes::app_version());
    (codigo, Json(corpo))
}

fn sonda_saude(python: Option<Value>, versao_rust: &str) -> (axum::http::StatusCode, Value) {
    use axum::http::StatusCode;
    let falha = |motivo: &str| {
        (StatusCode::SERVICE_UNAVAILABLE, json!({"status": "erro", "backend": "rust", "motivo": motivo}))
    };
    let Some(Value::Object(mut corpo)) = python else {
        return falha("O Python atrás não respondeu.");
    };
    if corpo.get("status").and_then(Value::as_str) != Some("ok") {
        return falha("O Python atrás não está com status ok.");
    }
    if corpo.get("version").and_then(Value::as_str) != Some(versao_rust) {
        return falha("A versão do Python atrás é diferente da versão da frente Rust.");
    }
    corpo.insert("backend".into(), json!("rust"));
    (StatusCode::OK, Value::Object(corpo))
}

#[cfg(test)]
mod testes_sonda {
    use super::*;

    #[test]
    fn com_python_e_mesma_versao_devolve_todos_os_campos_e_backend() {
        let py = json!({"status": "ok", "version": "4.11.0", "commit": "abc", "domain": "x.test", "catalog_count": 3});
        let (codigo, corpo) = sonda_saude(Some(py), "4.11.0");
        assert_eq!(codigo, axum::http::StatusCode::OK);
        assert_eq!(corpo["backend"], "rust");
        assert_eq!(corpo["commit"], "abc");
        assert_eq!(corpo["domain"], "x.test");
        assert_eq!(corpo["catalog_count"], 3);
    }

    #[test]
    fn sem_python_falha() {
        let (codigo, corpo) = sonda_saude(None, "4.11.0");
        assert_eq!(codigo, axum::http::StatusCode::SERVICE_UNAVAILABLE);
        assert_eq!(corpo["status"], "erro");
    }

    #[test]
    fn versao_diferente_falha() {
        let py = json!({"status": "ok", "version": "4.10.0", "commit": "", "domain": "", "catalog_count": 0});
        let (codigo, _) = sonda_saude(Some(py), "4.11.0");
        assert_eq!(codigo, axum::http::StatusCode::SERVICE_UNAVAILABLE);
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

async fn proxy_fallback(State(st): State<AppState>, req: Request) -> Response {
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

/// POST /api/publish/preview: confere o pedido e mostra o compose, sem tocar no Git nem no Komodo.
/// Parcial: o compose só sai quando há domínio e nenhum volume de instalação ou de dados escolhido.
/// `faltam` lista o que ainda vem do Python (porta escolhida pela pessoa, volume escolhido e o
/// restante de `_check_compose`); a rota segue em `pendentes` até a resposta igualar a do Python.
async fn publish_preview(State(st): State<AppState>, Json(corpo): Json<Value>) -> Response {
    if let Err((status, detalhe)) = publicar::valida(&corpo) {
        return (status, Json(detalhe)).into_response();
    }
    let exposure = match setup_leitura::valor("exposure").await {
        Ok(v) => v,
        Err(e) => return (StatusCode::SERVICE_UNAVAILABLE, Json(json!({"detail": e}))).into_response(),
    };
    let direta = setup_leitura::direta(exposure.as_deref());
    let app = corpo["app_id"].as_str().unwrap_or("").to_string();
    let do_catalogo: Option<Vec<String>> = st.catalog.entrada(&app)["volumes"]
        .as_array()
        .map(|a| a.iter().filter_map(|v| v.as_str().map(String::from)).collect());
    let dominio = domain_env();
    let mut faltam: Vec<&str> = vec!["checagem de portas do host", "checagem do compose pelo Docker", "imagens no registro", "aviso de dados", "riscos", "diferença com o compose do Git"];
    let sem_volume = corpo["install_volume"].as_str().unwrap_or("").is_empty() && corpo["data_volume"].is_null();
    let porta_host = if dominio.is_empty() {
        let clone = clone_apps::caminho();
        let composes = portas_host::composes_do_clone(&clone.join(clone_apps::APPS_DIR));
        let escutando = portas_host::le_escutando();
        let (usadas, proprias) = portas_host::em_uso(&composes, &app, &escutando);
        let extra: std::collections::BTreeSet<i64> = corpo["options"]["ports"]
            .as_array()
            .map(|a| a.iter().filter_map(|p| p["host"].as_i64()).collect())
            .unwrap_or_default();
        let porta = corpo["port"].as_i64().unwrap_or(80);
        let host_port = corpo["options"]["host_port"].as_i64();
        match portas_host::porta_do_app(porta, host_port, &usadas, &proprias, &extra) {
            Some(p) => Some(p),
            None => {
                return (StatusCode::CONFLICT, Json(json!({"detail": "Não há porta livre no servidor para este app."}))).into_response();
            }
        }
    } else {
        None
    };
    if porta_host.is_some() {
        faltam.retain(|f| *f != "checagem de portas do host");
    }
    let compose = if !sem_volume || (dominio.is_empty() && porta_host.is_none()) {
        faltam.insert(0, "volume de instalação ou de dados escolhido");
        Value::Null
    } else {
        match publicar::compose_do_pedido(&corpo, do_catalogo.as_deref(), &dominio, direta, porta_host, app_dados_pastas::RAIZ_STACKS) {
            Some(texto) => json!(texto),
            None => Value::Null,
        }
    };
    // Diferença com o compose gravado no Git (_publish_changes): sem versão anterior, a lista fica vazia.
    let changes: Vec<String> = match compose.as_str() {
        Some(texto) => {
            faltam.retain(|f| *f != "diferença com o compose do Git");
            clone_apps::compose_do_head(&clone_apps::caminho(), &app, clone_apps::APPS_DIR)
                .map(|atual| version_notes::mudancas(&atual, texto))
                .unwrap_or_default()
        }
        None => Vec::new(),
    };
    // Um cliente Docker para o aviso de dados, a conferência do compose e o registro de imagens.
    // Sem cliente é o `_registry_client` None do Python: images [] e erro do Compose "".
    let docker = bollard::Docker::connect_with_defaults().ok();
    // Aviso de dados (_publish_data_warning): só com container do app no Docker e compose gravado.
    let existe = match &docker {
        Some(d) => d.inspect_container(&app, None).await.is_ok(),
        None => false,
    };
    let pastas_pedido = publicar::pastas_do_pedido(&corpo, do_catalogo.as_deref()).unwrap_or_default();
    let gravado = clone_apps::compose_do_app(&clone_apps::caminho(), &app, clone_apps::APPS_DIR);
    let aviso = app_dados_copia::aviso_de_dados(existe, gravado.as_deref(), &app, &pastas_pedido);
    faltam.retain(|f| *f != "aviso de dados");
    // Riscos do app (app_options.risks): só com o compose montado, como no Python.
    let riscos: Vec<String> = match compose.as_str() {
        Some(texto) => {
            faltam.retain(|f| *f != "riscos");
            app_options::riscos(texto, &app)
        }
        None => Vec::new(),
    };
    // Conferência do compose (compose_check.check): estrutural e, só sem erro estrutural, o
    // erro do Docker Compose (erro_do_compose). YAML inválido segue sem mensagem (é do Python),
    // por isso as duas faltas só saem quando a conferência rodou.
    let conferencia = match compose.as_str() {
        Some(texto) => compose_conferencia::conferir_com_docker(docker.as_ref(), texto, &app).await,
        None => None,
    };
    let (erros, avisos, sem_erros) = match &conferencia {
        Some(c) => {
            faltam.retain(|f| *f != "checagem do compose pelo Docker" && *f != "imagens no registro");
            let sem_erros = c["errors"].as_array().is_some_and(|e| e.is_empty());
            (c["errors"].clone(), c["warnings"].clone(), sem_erros)
        }
        None => (json!([]), json!([]), false),
    };
    // Imagens no registro (compose_check.images + image_state): images [] com erro na
    // conferência, sem compose ou sem cliente Docker, como no Python.
    let imagens = imagens_registro::estados(docker.as_ref(), compose.as_str(), sem_erros).await;
    Json(json!({"compose": compose, "changes": changes, "data_warning": aviso, "risks": riscos, "images": imagens, "errors": erros, "warnings": avisos, "parcial": true, "faltam": faltam})).into_response()
}
