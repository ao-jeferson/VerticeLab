use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    response::IntoResponse,
    routing::{get, post},
    Json, Router,
};
use bollard::container::{ListContainersOptions, LogsOptions};
use bollard::Docker;
use serde::{Deserialize, Serialize};
use std::{collections::HashMap, env, fs, path::PathBuf, process::Command, sync::Arc};
use tokio::sync::RwLock;
use tower_http::services::ServeDir;

#[derive(Clone)]
struct AppState {
    domain: Arc<RwLock<String>>,
    git_repo_url: Arc<RwLock<String>>,
    github_token: String,
    traefik_url: String,
    catalog: Arc<Vec<CatalogApp>>,
}

#[derive(Clone, Serialize, Deserialize)]
struct CatalogApp {
    id: String,
    name: String,
    category: String,
    image: String,
    port: u16,
    icon: String,
}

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
}
fn default_page() -> usize { 1 }
fn default_per_page() -> usize { 24 }

#[derive(Deserialize)]
struct PublishReq {
    app_id: String,
    image: String,
    port: u16,
    subdomain: Option<String>,
    custom_compose: Option<String>,
}

#[tokio::main]
async fn main() {
    let catalog = load_catalog();
    let state = AppState {
        domain: Arc::new(RwLock::new(env::var("DOMAIN").unwrap_or_else(|_| "seudominio.com".into()))),
        git_repo_url: Arc::new(RwLock::new(env::var("GIT_REPO_URL").unwrap_or_default())),
        github_token: env::var("GITHUB_TOKEN").unwrap_or_default(),
        traefik_url: env::var("TRAEFIK_API_URL").unwrap_or_else(|_| "http://verticelab-traefik:8080".into()),
        catalog: Arc::new(catalog),
    };

    let app = Router::new()
        .route("/api/health", get(health))
        .route("/api/system", get(system_metrics))
        .route("/api/containers", get(list_containers))
        .route("/api/containers/:name/logs", get(container_logs))
        .route("/api/catalog", get(get_catalog))
        .route("/api/publish", post(publish_app))
        .fallback_service(ServeDir::new("static"))
        .with_state(state);

    let listener = tokio::net::TcpListener::bind("0.0.0.0:8000").await.unwrap();
    println!("VerticeLab Rust (Axum) rodando em 0.0.0.0:8000");
    axum::serve(listener, app).await.unwrap();
}

async fn health(State(st): State<AppState>) -> impl IntoResponse {
    Json(serde_json::json!({
        "status": "ok",
        "version": "4.0.0-rust",
        "domain": *st.domain.read().await,
        "catalog_count": st.catalog.len()
    }))
}

async fn system_metrics() -> impl IntoResponse {
    let meminfo = fs::read_to_string("/proc/meminfo").unwrap_or_default();
    let mut mem_total_kb: u64 = 0;
    let mut mem_avail_kb: u64 = 0;
    for line in meminfo.lines() {
        if line.starts_with("MemTotal:") {
            mem_total_kb = line.split_whitespace().nth(1).and_then(|v| v.parse().ok()).unwrap_or(0);
        } else if line.starts_with("MemAvailable:") {
            mem_avail_kb = line.split_whitespace().nth(1).and_then(|v| v.parse().ok()).unwrap_or(0);
        }
    }
    let mem_used_gb = ((mem_total_kb.saturating_sub(mem_avail_kb)) as f64 / 1024.0 / 1024.0 * 10.0).round() / 10.0;
    let mem_total_gb = (mem_total_kb as f64 / 1024.0 / 1024.0 * 10.0).round() / 10.0;
    Json(serde_json::json!({
        "mem_used_gb": mem_used_gb,
        "mem_total_gb": mem_total_gb,
        "cpu_cores": std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1)
    }))
}

async fn list_containers() -> impl IntoResponse {
    let Ok(docker) = Docker::connect_with_socket_defaults() else {
        return Json(serde_json::json!({"containers": []}));
    };
    let opts = Some(ListContainersOptions::<String> { all: true, ..Default::default() });
    let list = docker.list_containers(opts).await.unwrap_or_default();
    let containers: Vec<_> = list.into_iter().map(|c| {
        let name = c.names.and_then(|n| n.into_iter().next()).unwrap_or_default().trim_start_matches('/').to_string();
        serde_json::json!({
            "name": name,
            "image": c.image.unwrap_or_default(),
            "status": c.state.unwrap_or_default()
        })
    }).collect();
    Json(serde_json::json!({"containers": containers}))
}

async fn container_logs(Path(name): Path<String>) -> impl IntoResponse {
    let Ok(docker) = Docker::connect_with_socket_defaults() else {
        return (StatusCode::INTERNAL_SERVER_ERROR, Json(serde_json::json!({"detail": "Docker indisponível"}))).into_response();
    };
    use futures_util::StreamExt;
    let opts = Some(LogsOptions::<String> { stdout: true, stderr: true, tail: "100".into(), ..Default::default() });
    let mut stream = docker.logs(&name, opts);
    let mut out = String::new();
    while let Some(Ok(msg)) = stream.next().await {
        out.push_str(&msg.to_string());
    }
    Json(serde_json::json!({"name": name, "logs": out})).into_response()
}

async fn get_catalog(State(st): State<AppState>, Query(q): Query<CatalogQuery>) -> impl IntoResponse {
    let query = q.q.trim().to_lowercase();
    let mut counts: HashMap<String, usize> = HashMap::new();
    counts.insert("".into(), st.catalog.len());
    for a in st.catalog.iter() {
        *counts.entry(a.category.clone()).or_insert(0) += 1;
    }
    let filtered: Vec<_> = st.catalog.iter().filter(|a| {
        (q.category.is_empty() || a.category == q.category)
            && (query.is_empty() || a.name.to_lowercase().contains(&query) || a.id.contains(&query))
    }).cloned().collect();
    let total = filtered.len();
    let total_pages = (total + q.per_page - 1) / q.per_page.max(1);
    let start = (q.page.saturating_sub(1)) * q.per_page;
    let apps: Vec<_> = filtered.into_iter().skip(start).take(q.per_page).collect();
    Json(serde_json::json!({
        "apps": apps,
        "total": total,
        "page": q.page,
        "total_pages": total_pages.max(1),
        "counts": counts,
        "domain": *st.domain.read().await
    }))
}

async fn publish_app(State(st): State<AppState>, Json(req): Json<PublishReq>) -> impl IntoResponse {
    let domain = st.domain.read().await.clone();
    let sub = req.subdomain.unwrap_or_else(|| req.app_id.clone());
    let compose = req.custom_compose.unwrap_or_else(|| format!(
        "networks:\n  proxy:\n    external: true\n\nservices:\n  {}:\n    image: {}\n    container_name: {}\n    restart: unless-stopped\n    networks:\n      - proxy\n    labels:\n      - \"traefik.enable=true\"\n      - \"traefik.http.routers.{}.rule=Host(`{}.{}`)\"\n      - \"traefik.http.routers.{}.entrypoints=web\"\n      - \"traefik.http.services.{}.loadbalancer.server.port={}\"\n",
        req.app_id, req.image, req.app_id, req.app_id, sub, domain, req.app_id, req.app_id, req.port
    ));
    let repo_dir = PathBuf::from("/tmp/verticelab-gitops");
    let stack_dir = repo_dir.join("stacks").join(&req.app_id);
    let _ = fs::create_dir_all(&stack_dir);
    let _ = fs::write(stack_dir.join("docker-compose.yml"), compose);
    let _ = Command::new("git").args(["add", "."]).current_dir(&repo_dir).status();
    let _ = Command::new("git").args(["commit", "-m", &format!("feat(stack): publica {}", req.app_id)]).current_dir(&repo_dir).status();
    let _ = Command::new("git").args(["push"]).current_dir(&repo_dir).status();
    Json(serde_json::json!({"status": "published", "message": format!("Stack {} enviada via Rust GitOps!", req.app_id)}))
}

fn load_catalog() -> Vec<CatalogApp> {
    let Ok(raw) = fs::read_to_string("data/selfhst-index.json") else {
        return vec![];
    };
    let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) else {
        return vec![];
    };
    let arr = val.as_array().cloned().unwrap_or_default();
    arr.into_iter().filter_map(|v| {
        let name = v.as_str().map(|s| s.to_string())
            .or_else(|| v.as_array().and_then(|a| a.first()).and_then(|x| x.as_str()).map(|s| s.to_string()))
            .or_else(|| v.get("Name").and_then(|x| x.as_str()).map(|s| s.to_string()))?;
        let id = name.to_lowercase().replace(' ', "-");
        Some(CatalogApp {
            icon: format!("https://cdn.jsdelivr.net/gh/selfhst/icons/svg/{id}.svg"),
            image: format!("{id}:latest"),
            port: 8080,
            category: "Self-Hosted".into(),
            id,
            name,
        })
    }).collect()
}
