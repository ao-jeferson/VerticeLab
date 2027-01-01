//! Hosts do homelab, licença por quantidade e agente Komodo Periphery.
//!
//! Um host remoto (ex.: Orfeu) entra no painel do host principal (ex.:
//! Agamemnon) pelo agente Periphery dele, alcançado só pela tailnet. O
//! cadastro pede só nome e endereço da tailnet: a passkey do Periphery fica
//! no host do agente e nunca passa pelo painel, pelo Git ou por log.
//!
//! Quantos hosts existem fica versionado no repositório GitOps de apps, em
//! `verticelab/hosts.json`: quantidade, identidade não secreta (nome, papel,
//! endereço da tailnet e porta do agente), plano e limite. Sem segredo.
//! Licença: gratuito até o limite grátis (padrão 3); acima, plano pago com
//! limite configurável (vazio = sem limite). Quem já está acima do limite
//! continua usando tudo; só o cadastro de host novo é bloqueado.
//!
//! Atualizar o agente: comando fixo por SSH na tailnet (mesma chave e mesma
//! senha do painel do terminal) roda `update.sh` no host do agente, que troca
//! só o container do Periphery, confere a saúde e volta sozinho para a
//! versão anterior se o agente não responder. O resultado fica registrado.

use axum::{
    extract::{Extension, Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{
    collections::BTreeMap,
    net::IpAddr,
    path::{Path as FsPath, PathBuf},
    process::Command,
    sync::Mutex,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

use crate::{auth::SessionUser, AppState};

pub const GITOPS_FILE: &str = "verticelab/hosts.json";
const PERIPHERY_LOCAL: &str = "https://verticelab-komodo-periphery:8120";
const DEFAULT_FREE_LIMIT: u32 = 3;
static GIT_LOCK: Mutex<()> = Mutex::new(());
static UPDATE_LOCK: Mutex<()> = Mutex::new(());

fn admin(user: &SessionUser) -> Result<(), Response> {
    if user.is_admin {
        Ok(())
    } else {
        Err(crate::err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto."))
    }
}

fn data_dir() -> PathBuf {
    PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()))
}

fn now_epoch() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs() as i64).unwrap_or(0)
}

// ---------- configuração (infra/.env vale mais que o ambiente, como o Python) ----------

fn infra_pairs() -> BTreeMap<String, String> {
    crate::infra_env::caminho()
        .ok()
        .and_then(|path| std::fs::read_to_string(path).ok())
        .map(|text| crate::infra_env::le_pares(&text))
        .unwrap_or_default()
}

fn setting(pairs: &BTreeMap<String, String>, key: &str, fallback: &str) -> String {
    pairs
        .get(key)
        .map(|v| v.trim().to_string())
        .filter(|v| !v.is_empty())
        .or_else(|| std::env::var(key).ok().map(|v| v.trim().to_string()).filter(|v| !v.is_empty()))
        .unwrap_or_else(|| fallback.to_string())
}

struct KomodoSettings {
    url: String,
    key: String,
    secret: String,
}

fn komodo_settings(st: &AppState) -> KomodoSettings {
    let pairs = infra_pairs();
    KomodoSettings {
        url: setting(&pairs, "KOMODO_API_URL", &st.cfg.komodo.url).trim_end_matches('/').to_string(),
        key: setting(&pairs, "KOMODO_API_KEY", &st.cfg.komodo.key),
        secret: setting(&pairs, "KOMODO_API_SECRET", &st.cfg.komodo.secret),
    }
}

#[derive(Clone)]
struct GitSettings {
    url: String,
    token: String,
    branch: String,
    user_name: String,
    user_email: String,
    repo_dir: PathBuf,
}

fn git_settings(st: &AppState) -> GitSettings {
    let pairs = infra_pairs();
    GitSettings {
        url: setting(&pairs, "GIT_REPO_URL", &st.cfg.git.repo_url),
        token: setting(&pairs, "GITHUB_TOKEN", &st.cfg.git.token),
        branch: setting(&pairs, "GIT_BRANCH", &st.cfg.git.branch),
        user_name: setting(&pairs, "GIT_USER_NAME", &st.cfg.git.user_name),
        user_email: setting(&pairs, "GIT_USER_EMAIL", &st.cfg.git.user_email),
        repo_dir: PathBuf::from(
            std::env::var("VERTICELAB_GITOPS_DIR").unwrap_or_else(|_| "/tmp/verticelab-gitops".into()),
        ),
    }
}

// ---------- licença ----------

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct License {
    #[serde(default = "default_plan")]
    pub plan: String,
    #[serde(default = "default_free_limit")]
    pub free_limit: u32,
    /// Limite do plano pago; `None` é sem limite.
    #[serde(default)]
    pub paid_limit: Option<u32>,
}

fn default_plan() -> String {
    "free".into()
}
fn default_free_limit() -> u32 {
    DEFAULT_FREE_LIMIT
}

impl Default for License {
    fn default() -> Self {
        Self { plan: default_plan(), free_limit: DEFAULT_FREE_LIMIT, paid_limit: None }
    }
}

impl License {
    pub fn validate(&self) -> Result<(), String> {
        if self.plan != "free" && self.plan != "paid" {
            return Err("Plano inválido: use free ou paid.".into());
        }
        if self.free_limit == 0 || self.free_limit > 10_000 {
            return Err("Limite gratuito precisa ficar entre 1 e 10000.".into());
        }
        if matches!(self.paid_limit, Some(0) | Some(10_001..)) {
            return Err("Limite pago precisa ficar entre 1 e 10000, ou vazio para sem limite.".into());
        }
        Ok(())
    }

    /// Limite que vale agora; `None` é sem limite (plano pago sem teto).
    pub fn effective_limit(&self) -> Option<u32> {
        if self.plan == "paid" {
            self.paid_limit
        } else {
            Some(self.free_limit)
        }
    }

    pub fn can_add(&self, count: usize) -> bool {
        self.effective_limit().map(|limit| (count as u64) < limit as u64).unwrap_or(true)
    }

    pub fn over_limit(&self, count: usize) -> bool {
        self.effective_limit().map(|limit| (count as u64) > limit as u64).unwrap_or(false)
    }

    fn view(&self, count: usize, count_source: &str) -> Value {
        json!({
            "plan": self.plan,
            "free_limit": self.free_limit,
            "paid_limit": self.paid_limit,
            "effective_limit": self.effective_limit(),
            "host_count": count,
            "count_source": count_source,
            "can_add": self.can_add(count),
            "over_limit": self.over_limit(count),
        })
    }
}

// ---------- arquivo GitOps ----------

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct HostRecord {
    pub name: String,
    /// `panel` (host principal) ou `agent` (host remoto com Periphery).
    pub role: String,
    /// Endereço da tailnet do agente; identidade não secreta, só funciona
    /// dentro da tailnet. O host principal não precisa dele aqui.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub tailnet_address: Option<String>,
    #[serde(default = "default_periphery_port")]
    pub periphery_port: u16,
}

fn default_periphery_port() -> u16 {
    8120
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct GitOpsFile {
    #[serde(default = "default_file_version")]
    pub version: u32,
    #[serde(default)]
    pub license: License,
    #[serde(default)]
    pub host_count: usize,
    #[serde(default)]
    pub hosts: Vec<HostRecord>,
}

fn default_file_version() -> u32 {
    1
}

impl Default for GitOpsFile {
    fn default() -> Self {
        Self { version: 1, license: License::default(), host_count: 0, hosts: Vec::new() }
    }
}

impl GitOpsFile {
    /// Ordem e contagem determinísticas: o mesmo cadastro gera o mesmo arquivo.
    fn normalized(mut self) -> Self {
        self.hosts.sort_by(|a, b| {
            a.name.to_lowercase().cmp(&b.name.to_lowercase()).then_with(|| a.role.cmp(&b.role))
        });
        self.hosts.dedup_by(|a, b| a.name.eq_ignore_ascii_case(&b.name));
        self.host_count = self.hosts.len();
        self
    }

    fn render(&self) -> String {
        let mut text = serde_json::to_string_pretty(&self.clone().normalized()).unwrap_or_default();
        text.push('\n');
        text
    }

    fn parse(text: &str) -> Result<Self, String> {
        // O arquivo é versionado: segredo aqui é erro de cadastro, não dado.
        let lower = text.to_lowercase();
        for marker in ["passkey", "password", "secret", "token", "private_key"] {
            if lower.contains(marker) {
                return Err(format!(
                    "{GITOPS_FILE} contém \"{marker}\": esse arquivo é versionado e não pode guardar segredo. Remova e tente de novo."
                ));
            }
        }
        let file: Self = serde_json::from_str(text)
            .map_err(|_| format!("{GITOPS_FILE} não é um JSON válido de hosts."))?;
        file.license.validate()?;
        for host in &file.hosts {
            valid_name(&host.name)?;
            if host.role != "panel" && host.role != "agent" {
                return Err(format!("Papel inválido para o host {}: use panel ou agent.", host.name));
            }
            if let Some(address) = &host.tailnet_address {
                if valid_tailnet_address(address).is_none() {
                    return Err(format!(
                        "O endereço de {} em {GITOPS_FILE} não é da tailnet.",
                        host.name
                    ));
                }
            }
            if host.periphery_port == 0 {
                return Err(format!("Porta do agente inválida para {}.", host.name));
            }
        }
        Ok(file.normalized())
    }
}

pub fn valid_name(raw: &str) -> Result<String, String> {
    let name = raw.trim();
    let ok = !name.is_empty()
        && name.chars().count() <= 40
        && name.chars().next().map(|c| c.is_ascii_alphanumeric()).unwrap_or(false)
        && name.chars().all(|c| c.is_ascii_alphanumeric() || " _.-".contains(c));
    if ok {
        Ok(name.to_string())
    } else {
        Err("O nome aceita letras, números, espaço, ponto, traço e sublinhado, até 40 caracteres.".into())
    }
}

/// Endereço da tailnet: IP 100.64.0.0/10, ULA fd7a:115c:a1e0::/48 ou nome
/// MagicDNS `*.ts.net`. Nada fora da tailnet entra no cadastro novo.
pub fn valid_tailnet_address(raw: &str) -> Option<String> {
    let address = raw.trim().trim_end_matches('.').to_lowercase();
    if address.is_empty() || address.len() > 253 || address.contains(['/', '@', ' ', ':']) && address.parse::<IpAddr>().is_err() {
        // IPv6 da tailnet tem ':' e cai no parse abaixo; o resto com ':' é porta/esquema.
        if address.parse::<IpAddr>().is_err() {
            return None;
        }
    }
    if let Ok(ip) = address.parse::<IpAddr>() {
        return crate::tailscale_terminal::is_tailnet_ip(ip).then(|| address);
    }
    if !address.ends_with(".ts.net") {
        return None;
    }
    let labels_ok = address.split('.').all(|label| {
        !label.is_empty()
            && label.len() <= 63
            && !label.starts_with('-')
            && !label.ends_with('-')
            && label.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
    });
    labels_ok.then_some(address)
}

fn periphery_address(tailnet_address: &str, port: u16) -> String {
    if tailnet_address.contains(':') {
        format!("https://[{tailnet_address}]:{port}")
    } else {
        format!("https://{tailnet_address}:{port}")
    }
}

fn host_of_address(address: &str) -> String {
    address
        .split("://")
        .nth(1)
        .unwrap_or(address)
        .split('/')
        .next()
        .unwrap_or_default()
        .trim_start_matches('[')
        .split(']')
        .next()
        .unwrap_or_default()
        .split(':')
        .next()
        .unwrap_or_default()
        .to_string()
}

// ---------- Komodo ----------

fn scrub(text: &str, secrets: &[&str]) -> String {
    let mut out = text.to_string();
    for secret in secrets.iter().filter(|s| s.len() >= 4) {
        out = out.replace(secret, "<segredo>");
    }
    out.chars().take(300).collect()
}

async fn komodo_call(
    st: &AppState,
    kind: &str,
    type_name: &str,
    params: Value,
) -> Result<Value, String> {
    let cfg = komodo_settings(st);
    if cfg.key.is_empty() || cfg.secret.is_empty() {
        return Err("Komodo sem credenciais: cadastre um app ou defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env.".into());
    }
    let response = st
        .http
        .post(format!("{}/{kind}/{type_name}", cfg.url))
        .header("X-API-KEY", &cfg.key)
        .header("X-API-SECRET", &cfg.secret)
        .timeout(Duration::from_secs(10))
        .json(&params)
        .send()
        .await
        .map_err(|_| "Komodo inacessível a partir do painel.".to_string())?;
    let status = response.status();
    let text = response.text().await.unwrap_or_default();
    if !status.is_success() {
        return Err(scrub(
            &format!("Komodo {type_name} falhou (HTTP {}): {}", status.as_u16(), text.trim()),
            &[&cfg.key, &cfg.secret],
        ));
    }
    Ok(serde_json::from_str(&text).unwrap_or(Value::String(text)))
}

fn version_of(value: &Value) -> String {
    if let Some(text) = value.as_str() {
        return text.trim().trim_start_matches('v').to_string();
    }
    value
        .get("version")
        .and_then(Value::as_str)
        .unwrap_or_default()
        .trim()
        .trim_start_matches('v')
        .to_string()
}

fn stats_view(raw: &Value) -> (Option<f64>, Option<f64>, Option<f64>, Option<f64>, Option<f64>) {
    let num = |key: &str| raw.get(key).and_then(Value::as_f64);
    let disks = raw.get("disks").and_then(Value::as_array).cloned().unwrap_or_default();
    let disk = |key: &str| -> Option<f64> {
        if disks.is_empty() {
            None
        } else {
            Some(disks.iter().filter_map(|d| d.get(key).and_then(Value::as_f64)).sum())
        }
    };
    (num("cpu_perc"), num("mem_used_gb"), num("mem_total_gb"), disk("used_gb"), disk("total_gb"))
}

struct Snapshot {
    available: bool,
    message: String,
    core_version: String,
    hosts: Vec<Value>,
}

async fn collect_hosts(st: &AppState) -> Snapshot {
    let servers = match komodo_call(st, "read", "ListServers", json!({})).await {
        Ok(value) => value.as_array().cloned().unwrap_or_default(),
        Err(message) => {
            return Snapshot { available: false, message, core_version: String::new(), hosts: Vec::new() };
        }
    };
    let core_version = komodo_call(st, "read", "GetVersion", json!({}))
        .await
        .map(|v| version_of(&v))
        .unwrap_or_default();
    let stacks = komodo_call(st, "read", "ListStacks", json!({}))
        .await
        .ok()
        .and_then(|v| v.as_array().cloned())
        .unwrap_or_default();
    let mut apps_by_server: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for stack in &stacks {
        if let (Some(server_id), Some(name)) = (
            stack.pointer("/info/server_id").and_then(Value::as_str),
            stack.get("name").and_then(Value::as_str),
        ) {
            apps_by_server.entry(server_id.to_string()).or_default().push(name.to_string());
        }
    }
    let ids: Vec<String> = servers
        .iter()
        .filter_map(|s| s.get("id").and_then(Value::as_str).map(str::to_string))
        .collect();
    let containers = if ids.is_empty() {
        Some(Vec::new())
    } else {
        komodo_call(st, "read", "ListAllDockerContainers", json!({ "servers": ids }))
            .await
            .ok()
            .and_then(|v| v.as_array().cloned())
    };
    let updates = read_agent_updates();
    let mut hosts = Vec::new();
    for server in &servers {
        let id = server.get("id").and_then(Value::as_str).unwrap_or_default().to_string();
        let name = server.get("name").and_then(Value::as_str).unwrap_or_default().to_string();
        let address = server
            .pointer("/info/address")
            .and_then(Value::as_str)
            .unwrap_or_default()
            .trim_end_matches('/')
            .to_string();
        let state = server.pointer("/info/state").and_then(Value::as_str).unwrap_or_default().to_string();
        let online = state == "Ok";
        let local = address == PERIPHERY_LOCAL;
        let stats = if online {
            komodo_call(st, "read", "GetSystemStats", json!({ "server": id }))
                .await
                .ok()
                .map(|raw| stats_view(&raw))
        } else {
            None
        };
        let (cpu, mem_used, mem_total, disk_used, disk_total) =
            stats.unwrap_or((None, None, None, None, None));
        let agent_version = if online {
            match komodo_call(st, "read", "GetPeripheryVersion", json!({ "server_id": id })).await {
                Ok(value) => version_of(&value),
                Err(_) => komodo_call(st, "read", "GetPeripheryVersion", json!({ "server": id }))
                    .await
                    .map(|v| version_of(&v))
                    .unwrap_or_default(),
            }
        } else {
            String::new()
        };
        let mine: Vec<&Value> = containers
            .as_ref()
            .map(|items| {
                items
                    .iter()
                    .filter(|item| item.get("server_id").and_then(Value::as_str) == Some(id.as_str()))
                    .collect()
            })
            .unwrap_or_default();
        let agent_container = mine.iter().find(|item| {
            let name = item.get("name").and_then(Value::as_str).unwrap_or_default().to_lowercase();
            let image = item.get("image").and_then(Value::as_str).unwrap_or_default().to_lowercase();
            name.contains("periphery") || image.contains("komodo-periphery")
        });
        let mut app_names = apps_by_server.get(&id).cloned().unwrap_or_default();
        app_names.sort_by_key(|n| n.to_lowercase());
        let tailnet_address = {
            let host = host_of_address(&address);
            valid_tailnet_address(&host).unwrap_or_default()
        };
        hosts.push(json!({
            "id": id,
            "name": name,
            "local": local,
            "state": state,
            "online": online,
            "address": address,
            "tailnet_address": tailnet_address,
            "cpu_perc": cpu,
            "mem_used_gb": mem_used,
            "mem_total_gb": mem_total,
            "disk_used_gb": disk_used,
            "disk_total_gb": disk_total,
            "apps": app_names.len(),
            "app_names": app_names,
            "containers": containers.as_ref().map(|_| json!({
                "total": mine.len(),
                "running": mine.iter().filter(|c| c.get("state").and_then(Value::as_str) == Some("running")).count(),
            })),
            "agent": {
                "version": if agent_version.is_empty() { Value::Null } else { json!(agent_version) },
                "health": if !online { "down" } else if agent_version.is_empty() { "unknown" } else { "ok" },
                "container": agent_container.and_then(|c| c.get("name")).cloned().unwrap_or(Value::Null),
                "image": agent_container.and_then(|c| c.get("image")).cloned().unwrap_or(Value::Null),
                "target_version": if core_version.is_empty() { Value::Null } else { json!(core_version) },
                "update_available": if agent_version.is_empty() || core_version.is_empty() {
                    Value::Null
                } else {
                    json!(agent_version != core_version)
                },
                "last_update": updates.get(&id).cloned().unwrap_or(Value::Null),
            },
        }));
    }
    hosts.sort_by(|a, b| {
        let local = |v: &Value| v.get("local").and_then(Value::as_bool).unwrap_or(false);
        local(b).cmp(&local(a)).then_with(|| {
            a.get("name").and_then(Value::as_str).unwrap_or_default().to_lowercase()
                .cmp(&b.get("name").and_then(Value::as_str).unwrap_or_default().to_lowercase())
        })
    });
    Snapshot { available: true, message: String::new(), core_version, hosts }
}

// ---------- GitOps: leitura, diff e gravação ----------

fn auth_repo_url(cfg: &GitSettings) -> Result<String, String> {
    if cfg.url.is_empty() {
        return Err("Repositório GitOps não configurado (GIT_REPO_URL).".into());
    }
    if !cfg.token.is_empty() && cfg.url.starts_with("https://") && !cfg.url.contains('@') {
        return Ok(cfg.url.replacen("https://", &format!("https://x-access-token:{}@", cfg.token), 1));
    }
    Ok(cfg.url.clone())
}

fn run_git(cfg: &GitSettings, args: &[&str], cwd: Option<&FsPath>) -> Result<String, String> {
    let mut command = Command::new("git");
    command.args(args);
    if let Some(dir) = cwd {
        command.current_dir(dir);
    }
    let out = command.output().map_err(|_| "Git indisponível no painel.".to_string())?;
    if out.status.success() {
        Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
    } else {
        Err(scrub(
            &format!("Git: {}", String::from_utf8_lossy(&out.stderr).trim()),
            &[&cfg.token],
        ))
    }
}

/// Deixa o clone igual ao remoto. Recusa com alteração pendente: nada do que
/// a pessoa ainda não publicou é descartado por esta rota.
fn sync_repo(cfg: &GitSettings) -> Result<(), String> {
    let auth_url = auth_repo_url(cfg)?;
    let repo = &cfg.repo_dir;
    if !repo.join(".git").exists() {
        if repo.exists() {
            return Err("A pasta do repositório GitOps existe sem ser um clone; confira no servidor.".into());
        }
        run_git(cfg, &["clone", "--branch", &cfg.branch, &auth_url, &repo.to_string_lossy()], None)
            .or_else(|_| {
                // Repositório ainda vazio: clona sem branch e cria a local.
                run_git(cfg, &["clone", &auth_url, &repo.to_string_lossy()], None)
            })?;
        // O token não fica gravado no clone.
        let _ = run_git(cfg, &["remote", "set-url", "origin", &cfg.url], Some(repo));
        return Ok(());
    }
    let dirty = run_git(cfg, &["status", "--porcelain"], Some(repo))?;
    if !dirty.is_empty() {
        return Err(
            "Há alterações pendentes no repositório GitOps. Publique ou salve antes de mexer nos hosts; nada foi alterado."
                .into(),
        );
    }
    match run_git(cfg, &["fetch", "--prune", &auth_url, &cfg.branch], Some(repo)) {
        Ok(_) => {
            run_git(cfg, &["checkout", "-f", "-B", &cfg.branch, "FETCH_HEAD"], Some(repo))?;
        }
        Err(_) => {
            // Branch ainda não existe no remoto: segue na local.
            run_git(cfg, &["checkout", "-B", &cfg.branch], Some(repo))?;
        }
    }
    Ok(())
}

fn read_gitops_local(cfg: &GitSettings) -> (GitOpsFile, Value) {
    let path = cfg.repo_dir.join(GITOPS_FILE);
    let configured = !cfg.url.is_empty();
    match std::fs::read_to_string(&path) {
        Ok(text) => match GitOpsFile::parse(&text) {
            Ok(file) => {
                let view = json!({
                    "configured": configured, "present": true, "file": GITOPS_FILE,
                    "host_count": file.host_count, "hosts": file.hosts, "message": "",
                });
                (file, view)
            }
            Err(message) => (
                GitOpsFile::default(),
                json!({
                    "configured": configured, "present": true, "file": GITOPS_FILE,
                    "host_count": 0, "hosts": [], "message": message,
                }),
            ),
        },
        Err(_) => (
            GitOpsFile::default(),
            json!({
                "configured": configured, "present": false, "file": GITOPS_FILE,
                "host_count": 0, "hosts": [],
                "message": if configured {
                    "Arquivo de hosts ainda não versionado; ele nasce no primeiro cadastro ou ao salvar a licença."
                } else {
                    "Repositório GitOps não configurado; a quantidade de hosts não está versionada."
                },
            }),
        ),
    }
}

/// Grava o arquivo no clone, commita e envia. Se o envio falhar, o commit
/// local é desfeito e o erro volta sem segredo.
fn write_gitops(cfg: &GitSettings, file: &GitOpsFile, message: &str) -> Result<bool, String> {
    let _guard = GIT_LOCK.lock().unwrap();
    sync_repo(cfg)?;
    let repo = &cfg.repo_dir;
    let target = repo.join(GITOPS_FILE);
    if let Some(parent) = target.parent() {
        std::fs::create_dir_all(parent).map_err(|_| "Não foi possível criar a pasta no repositório GitOps.".to_string())?;
    }
    std::fs::write(&target, file.render()).map_err(|_| "Não foi possível gravar o arquivo de hosts.".to_string())?;
    run_git(cfg, &["add", GITOPS_FILE], Some(repo))?;
    if run_git(cfg, &["status", "--porcelain"], Some(repo))?.is_empty() {
        return Ok(false);
    }
    run_git(cfg, &["config", "user.name", &cfg.user_name], Some(repo))?;
    run_git(cfg, &["config", "user.email", &cfg.user_email], Some(repo))?;
    run_git(cfg, &["commit", "-m", message], Some(repo))?;
    let auth_url = auth_repo_url(cfg)?;
    let push_ref = format!("HEAD:{}", cfg.branch);
    if let Err(error) = run_git(cfg, &["push", &auth_url, &push_ref], Some(repo)) {
        let _ = run_git(cfg, &["reset", "--hard", "HEAD~1"], Some(repo));
        return Err(format!("O arquivo de hosts não foi enviado ao Git: {error}"));
    }
    Ok(true)
}

/// Prévia do diff: sincroniza, monta o arquivo novo e devolve o que mudaria,
/// sem gravar nada.
fn plan_gitops(cfg: &GitSettings, next: &GitOpsFile) -> Result<String, String> {
    let _guard = GIT_LOCK.lock().unwrap();
    sync_repo(cfg)?;
    let old = std::fs::read_to_string(cfg.repo_dir.join(GITOPS_FILE)).unwrap_or_default();
    Ok(crate::authelia::line_diff(&old, &next.render()))
}

// ---------- registro de atualizações do agente ----------

fn agent_updates_path() -> PathBuf {
    data_dir().join("host-agent-updates.json")
}

fn read_agent_updates() -> BTreeMap<String, Value> {
    std::fs::read_to_string(agent_updates_path())
        .ok()
        .and_then(|text| serde_json::from_str(&text).ok())
        .unwrap_or_default()
}

fn record_agent_update(server_id: &str, record: Value) {
    let _guard = UPDATE_LOCK.lock().unwrap();
    let mut all = read_agent_updates();
    all.insert(server_id.to_string(), record);
    if let Ok(text) = serde_json::to_string_pretty(&all) {
        let _ = std::fs::create_dir_all(data_dir());
        let _ = std::fs::write(agent_updates_path(), text);
    }
}

// ---------- rotas ----------

fn merged_file(
    current: &GitOpsFile,
    snapshot: &Snapshot,
    extra: Option<HostRecord>,
    remove_name: Option<&str>,
) -> GitOpsFile {
    let mut hosts = current.hosts.clone();
    // Semeia a partir do Komodo: o arquivo reflete quem já está cadastrado,
    // mesmo quem entrou antes desta tela existir.
    for host in &snapshot.hosts {
        let name = host.get("name").and_then(Value::as_str).unwrap_or_default();
        if name.is_empty() || hosts.iter().any(|h| h.name.eq_ignore_ascii_case(name)) {
            continue;
        }
        let local = host.get("local").and_then(Value::as_bool).unwrap_or(false);
        let tailnet = host.get("tailnet_address").and_then(Value::as_str).unwrap_or_default();
        hosts.push(HostRecord {
            name: name.to_string(),
            role: if local { "panel".into() } else { "agent".into() },
            tailnet_address: if tailnet.is_empty() { None } else { Some(tailnet.to_string()) },
            periphery_port: default_periphery_port(),
        });
    }
    if let Some(record) = extra {
        hosts.retain(|h| !h.name.eq_ignore_ascii_case(&record.name));
        hosts.push(record);
    }
    if let Some(name) = remove_name {
        hosts.retain(|h| !h.name.eq_ignore_ascii_case(name));
    }
    GitOpsFile { version: 1, license: current.license.clone(), host_count: 0, hosts }.normalized()
}

fn gitops_configured(st: &AppState) -> bool {
    !git_settings(st).url.is_empty()
}

async fn gitops_synced(st: &AppState) -> Result<GitOpsFile, String> {
    let cfg = git_settings(st);
    if cfg.url.is_empty() {
        return Ok(GitOpsFile::default());
    }
    tokio::task::spawn_blocking(move || {
        let _guard = GIT_LOCK.lock().unwrap();
        sync_repo(&cfg)?;
        let (file, view) = read_gitops_local(&cfg);
        if view.get("present").and_then(Value::as_bool).unwrap_or(false)
            && !view.get("message").and_then(Value::as_str).unwrap_or_default().is_empty()
        {
            return Err(view["message"].as_str().unwrap_or_default().to_string());
        }
        Ok(file)
    })
    .await
    .map_err(|_| "Leitura do repositório GitOps interrompida.".to_string())?
}

async fn gitops_write(st: &AppState, file: GitOpsFile, message: String) -> Result<bool, String> {
    let cfg = git_settings(st);
    tokio::task::spawn_blocking(move || write_gitops(&cfg, &file, &message))
        .await
        .map_err(|_| "Gravação no repositório GitOps interrompida.".to_string())?
}

async fn gitops_plan(st: &AppState, file: GitOpsFile) -> Result<String, String> {
    let cfg = git_settings(st);
    tokio::task::spawn_blocking(move || plan_gitops(&cfg, &file))
        .await
        .map_err(|_| "Prévia do repositório GitOps interrompida.".to_string())?
}

fn count_and_source(snapshot: &Snapshot, file: &GitOpsFile) -> (usize, &'static str) {
    if snapshot.available {
        (snapshot.hosts.len(), "komodo")
    } else {
        (file.host_count, "gitops")
    }
}

pub async fn list(State(st): State<AppState>, Extension(user): Extension<SessionUser>) -> Response {
    if let Err(res) = admin(&user) {
        return res;
    }
    let snapshot = collect_hosts(&st).await;
    let cfg = git_settings(&st);
    let (file, gitops) = read_gitops_local(&cfg);
    let (count, source) = count_and_source(&snapshot, &file);
    Json(json!({
        "available": snapshot.available,
        "message": snapshot.message,
        "core_version": if snapshot.core_version.is_empty() { Value::Null } else { json!(snapshot.core_version) },
        "hosts": snapshot.hosts,
        "license": file.license.view(count, source),
        "gitops": gitops,
    }))
    .into_response()
}

#[derive(Deserialize)]
pub struct AddHost {
    name: String,
    tailnet_address: String,
    #[serde(default)]
    confirm: bool,
}

fn parse_add(req: &AddHost) -> Result<(String, String), Response> {
    let name = valid_name(&req.name).map_err(|m| crate::err(StatusCode::BAD_REQUEST, m))?;
    let address = valid_tailnet_address(&req.tailnet_address).ok_or_else(|| {
        crate::err(
            StatusCode::BAD_REQUEST,
            "Endereço fora da tailnet recusado. Use o IP 100.x do host ou o nome *.ts.net dele.",
        )
    })?;
    Ok((name, address))
}

pub async fn plan_add(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<AddHost>,
) -> Response {
    if let Err(res) = admin(&user) {
        return res;
    }
    let (name, address) = match parse_add(&req) {
        Ok(pair) => pair,
        Err(res) => return res,
    };
    let snapshot = collect_hosts(&st).await;
    let current = match gitops_synced(&st).await {
        Ok(file) => file,
        Err(message) => return crate::err(StatusCode::BAD_GATEWAY, message),
    };
    let (count, source) = count_and_source(&snapshot, &current);
    let license = current.license.view(count, source);
    if !current.license.can_add(count) {
        return Json(json!({
            "can_add": false, "license": license, "diff": "",
            "message": "Limite de hosts do plano atingido. Os hosts atuais continuam funcionando; para cadastrar outro, aumente o limite ou mude para o plano pago.",
        }))
        .into_response();
    }
    let next = merged_file(
        &current,
        &snapshot,
        Some(HostRecord {
            name: name.clone(),
            role: "agent".into(),
            tailnet_address: Some(address.clone()),
            periphery_port: default_periphery_port(),
        }),
        None,
    );
    if !gitops_configured(&st) {
        return Json(json!({
            "can_add": true, "license": license, "diff": "", "file": GITOPS_FILE,
            "address": periphery_address(&address, default_periphery_port()),
            "message": "Repositório GitOps não configurado: o host entra, mas a quantidade não fica versionada até configurar o repositório de apps.",
        }))
        .into_response();
    }
    match gitops_plan(&st, next).await {
        Ok(diff) => Json(json!({
            "can_add": true, "license": license, "diff": diff, "file": GITOPS_FILE,
            "address": periphery_address(&address, default_periphery_port()),
            "message": "Confira o diff do arquivo versionado. Nenhum segredo entra nele.",
        }))
        .into_response(),
        Err(message) => crate::err(StatusCode::BAD_GATEWAY, message),
    }
}

pub async fn add(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<AddHost>,
) -> Response {
    if let Err(res) = admin(&user) {
        return res;
    }
    if !req.confirm {
        return crate::err(StatusCode::BAD_REQUEST, "Confira a prévia e confirme o cadastro.");
    }
    let (name, address) = match parse_add(&req) {
        Ok(pair) => pair,
        Err(res) => return res,
    };
    let snapshot = collect_hosts(&st).await;
    if !snapshot.available {
        return crate::err(StatusCode::BAD_GATEWAY, snapshot.message);
    }
    let current = match gitops_synced(&st).await {
        Ok(file) => file,
        Err(message) => return crate::err(StatusCode::BAD_GATEWAY, message),
    };
    let (count, source) = count_and_source(&snapshot, &current);
    if !current.license.can_add(count) {
        return (
            StatusCode::FORBIDDEN,
            Json(json!({
                "detail": "Limite de hosts do plano atingido. Os hosts atuais continuam funcionando; para cadastrar outro, aumente o limite ou mude para o plano pago.",
                "code": "license_limit",
                "license": current.license.view(count, source),
            })),
        )
            .into_response();
    }
    let periphery = periphery_address(&address, default_periphery_port());
    for host in &snapshot.hosts {
        if host.get("name").and_then(Value::as_str).map(|n| n.eq_ignore_ascii_case(&name)).unwrap_or(false) {
            return crate::err(StatusCode::CONFLICT, format!("Já existe um host chamado {name}."));
        }
        if host.get("address").and_then(Value::as_str) == Some(periphery.as_str()) {
            return crate::err(StatusCode::CONFLICT, "Esse endereço da tailnet já está cadastrado.");
        }
    }
    let created = match komodo_call(
        &st,
        "write",
        "CreateServer",
        json!({ "name": name, "config": { "address": periphery, "enabled": true } }),
    )
    .await
    {
        Ok(value) => value,
        Err(message) => return crate::err(StatusCode::BAD_GATEWAY, message),
    };
    let created_id = created
        .pointer("/_id/$oid")
        .and_then(Value::as_str)
        .or_else(|| created.get("id").and_then(Value::as_str))
        .unwrap_or_default()
        .to_string();
    let next = merged_file(
        &current,
        &snapshot,
        Some(HostRecord {
            name: name.clone(),
            role: "agent".into(),
            tailnet_address: Some(address),
            periphery_port: default_periphery_port(),
        }),
        None,
    );
    if gitops_configured(&st) {
        if let Err(message) = gitops_write(&st, next, format!("feat(hosts): cadastra {name} via VerticeLab")).await {
        // Sem registro versionado, o cadastro não fica pela metade.
        if !created_id.is_empty() {
            let _ = komodo_call(&st, "write", "DeleteServer", json!({ "id": created_id })).await;
        }
            return crate::err(StatusCode::BAD_GATEWAY, message);
        }
    }
    let _ = crate::historico_atividade::registra(
        &data_dir(),
        "hosts",
        &format!("{} cadastrou o host {name} pela tailnet", user.username),
    );
    Json(json!({ "id": created_id, "name": name, "message": "Host cadastrado. O estado do agente aparece na lista em alguns segundos." }))
        .into_response()
}

pub async fn remove(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Path(id): Path<String>,
) -> Response {
    if let Err(res) = admin(&user) {
        return res;
    }
    let snapshot = collect_hosts(&st).await;
    if !snapshot.available {
        return crate::err(StatusCode::BAD_GATEWAY, snapshot.message);
    }
    let Some(host) = snapshot.hosts.iter().find(|h| h.get("id").and_then(Value::as_str) == Some(id.as_str())) else {
        return crate::err(StatusCode::NOT_FOUND, "Host não encontrado.");
    };
    if host.get("local").and_then(Value::as_bool).unwrap_or(false) {
        return crate::err(StatusCode::BAD_REQUEST, "O host principal não pode ser removido por aqui.");
    }
    let name = host.get("name").and_then(Value::as_str).unwrap_or_default().to_string();
    let apps = host.get("app_names").and_then(Value::as_array).cloned().unwrap_or_default();
    if !apps.is_empty() {
        let names: Vec<&str> = apps.iter().filter_map(Value::as_str).collect();
        return crate::err(
            StatusCode::CONFLICT,
            format!("Ainda há apps neste host: {}. Remova-os antes.", names.join(", ")),
        );
    }
    if let Err(message) = komodo_call(&st, "write", "DeleteServer", json!({ "id": id })).await {
        return crate::err(StatusCode::BAD_GATEWAY, message);
    }
    let mut gitops_error = String::new();
    if gitops_configured(&st) {
        match gitops_synced(&st).await {
        Ok(current) => {
            let next = merged_file(&current, &snapshot, None, Some(&name));
            if let Err(message) =
                gitops_write(&st, next, format!("feat(hosts): remove {name} via VerticeLab")).await
            {
                gitops_error = message;
            }
        }
            Err(message) => gitops_error = message,
        }
    }
    let _ = crate::historico_atividade::registra(
        &data_dir(),
        "hosts",
        &format!("{} removeu o host {name} do Komodo", user.username),
    );
    Json(json!({
        "ok": true,
        "message": format!("{name} saiu do painel. Os containers e as pastas dele não foram tocados."),
        "gitops_error": gitops_error,
    }))
    .into_response()
}

#[derive(Deserialize)]
pub struct LicenseUpdate {
    plan: String,
    free_limit: u32,
    #[serde(default)]
    paid_limit: Option<u32>,
    #[serde(default)]
    confirm: bool,
}

impl LicenseUpdate {
    fn license(&self) -> Result<License, Response> {
        let license = License {
            plan: self.plan.clone(),
            free_limit: self.free_limit,
            paid_limit: self.paid_limit,
        };
        license.validate().map_err(|m| crate::err(StatusCode::BAD_REQUEST, m))?;
        Ok(license)
    }
}

pub async fn plan_license(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<LicenseUpdate>,
) -> Response {
    if let Err(res) = admin(&user) {
        return res;
    }
    let license = match req.license() {
        Ok(license) => license,
        Err(res) => return res,
    };
    let snapshot = collect_hosts(&st).await;
    let current = match gitops_synced(&st).await {
        Ok(file) => file,
        Err(message) => return crate::err(StatusCode::BAD_GATEWAY, message),
    };
    let (count, source) = count_and_source(&snapshot, &current);
    let mut next = merged_file(&current, &snapshot, None, None);
    next.license = license.clone();
    match gitops_plan(&st, next).await {
        Ok(diff) => Json(json!({
            "license": license.view(count, source), "diff": diff, "file": GITOPS_FILE,
            "message": "Confira o diff. Hosts acima do novo limite continuam funcionando; só cadastros novos ficam bloqueados.",
        }))
        .into_response(),
        Err(message) => crate::err(StatusCode::BAD_GATEWAY, message),
    }
}

pub async fn update_license(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<LicenseUpdate>,
) -> Response {
    if let Err(res) = admin(&user) {
        return res;
    }
    if !req.confirm {
        return crate::err(StatusCode::BAD_REQUEST, "Confira a prévia e confirme a licença.");
    }
    let license = match req.license() {
        Ok(license) => license,
        Err(res) => return res,
    };
    let snapshot = collect_hosts(&st).await;
    let current = match gitops_synced(&st).await {
        Ok(file) => file,
        Err(message) => return crate::err(StatusCode::BAD_GATEWAY, message),
    };
    let (count, source) = count_and_source(&snapshot, &current);
    let mut next = merged_file(&current, &snapshot, None, None);
    next.license = license.clone();
    if let Err(message) = gitops_write(&st, next, "feat(hosts): atualiza licença de hosts via VerticeLab".into()).await {
        return crate::err(StatusCode::BAD_GATEWAY, message);
    }
    let _ = crate::historico_atividade::registra(
        &data_dir(),
        "hosts",
        &format!("{} atualizou a licença de hosts (plano {})", user.username, license.plan),
    );
    Json(json!({
        "license": license.view(count, source),
        "message": "Licença salva e versionada. Hosts atuais não foram alterados.",
    }))
    .into_response()
}

#[derive(Deserialize)]
pub struct AgentUpdate {
    password: String,
    #[serde(default)]
    confirm: bool,
}

fn valid_version(raw: &str) -> bool {
    !raw.is_empty()
        && raw.len() <= 32
        && raw.chars().all(|c| c.is_ascii_alphanumeric() || "._-".contains(c))
        && raw.chars().next().map(|c| c.is_ascii_digit()).unwrap_or(false)
}

pub async fn update_agent(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Path(id): Path<String>,
    Json(req): Json<AgentUpdate>,
) -> Response {
    if let Err(res) = st.tailscale_terminal.check_password(&st, &user, &req.password) {
        return res;
    }
    if !req.confirm {
        return crate::err(StatusCode::BAD_REQUEST, "Confirme a atualização do agente.");
    }
    let snapshot = collect_hosts(&st).await;
    if !snapshot.available {
        return crate::err(StatusCode::BAD_GATEWAY, snapshot.message);
    }
    let Some(host) = snapshot.hosts.iter().find(|h| h.get("id").and_then(Value::as_str) == Some(id.as_str())) else {
        return crate::err(StatusCode::NOT_FOUND, "Host não encontrado.");
    };
    if host.get("local").and_then(Value::as_bool).unwrap_or(false) {
        return crate::err(
            StatusCode::BAD_REQUEST,
            "O agente do host principal atualiza junto com o painel, em Configurações > Servidor.",
        );
    }
    let name = host.get("name").and_then(Value::as_str).unwrap_or_default().to_string();
    let address = host.get("tailnet_address").and_then(Value::as_str).unwrap_or_default().to_string();
    if address.is_empty() {
        return crate::err(
            StatusCode::BAD_REQUEST,
            "Este host não foi cadastrado com endereço da tailnet; a atualização do agente só sai pela tailnet.",
        );
    }
    let target = snapshot.core_version.clone();
    if !valid_version(&target) {
        return crate::err(StatusCode::BAD_GATEWAY, "Não consegui ler a versão do Komodo Core para saber a versão alvo do agente.");
    }
    let from = host
        .pointer("/agent/version")
        .and_then(Value::as_str)
        .unwrap_or_default()
        .to_string();
    // Comando fixo: só a versão alvo validada entra, sem texto do navegador.
    let command = format!("/srv/stacks/verticelab-periphery/update.sh {target}");
    let outcome = crate::tailscale_terminal::run_fixed_command(&st.tailscale_terminal, &address, &command).await;
    let (result, detail, status) = match outcome {
        Ok((code, stdout, _stderr)) => {
            let line = stdout.lines().rev().find(|l| l.starts_with("result=")).unwrap_or_default();
            let result = line
                .split_whitespace()
                .find_map(|part| part.strip_prefix("result="))
                .unwrap_or("error")
                .to_string();
            let ok = code == 0 && (result == "updated" || result == "unchanged");
            (
                result,
                scrub(line, &[]),
                if ok { StatusCode::OK } else { StatusCode::BAD_GATEWAY },
            )
        }
        Err(message) => ("error".to_string(), scrub(&message, &[]), StatusCode::BAD_GATEWAY),
    };
    let record = json!({
        "at": now_epoch(),
        "by": user.username,
        "host": name,
        "from_version": if from.is_empty() { Value::Null } else { json!(from) },
        "to_version": target,
        "result": result,
        "detail": detail,
    });
    record_agent_update(&id, record.clone());
    let _ = crate::historico_atividade::registra(
        &data_dir(),
        "hosts",
        &format!("{} atualizou o agente de {name}: {}", user.username, record["result"].as_str().unwrap_or_default()),
    );
    let message = match record["result"].as_str().unwrap_or_default() {
        "updated" => format!("Agente de {name} atualizado e respondendo."),
        "unchanged" => format!("O agente de {name} já estava na versão do Komodo Core."),
        "rolled_back" => format!("O agente de {name} não respondeu na versão nova e voltou sozinho para a anterior."),
        _ => format!("Não consegui atualizar o agente de {name}. Confira o terminal SSH e o update.sh no host."),
    };
    (status, Json(json!({ "message": message, "update": record }))).into_response()
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn licenca_gratis_ate_tres_e_acima_bloqueia_so_novo() {
        let license = License::default();
        assert!(license.can_add(0));
        assert!(license.can_add(2));
        assert!(!license.can_add(3));
        // Quem já está acima continua: over_limit só sinaliza, nada é removido.
        assert!(license.over_limit(5));
        assert!(!license.can_add(5));
    }

    #[test]
    fn licenca_paga_configuravel_e_sem_limite() {
        let paid = License { plan: "paid".into(), free_limit: 3, paid_limit: Some(10) };
        assert!(paid.can_add(9));
        assert!(!paid.can_add(10));
        assert!(paid.over_limit(11));
        let unlimited = License { plan: "paid".into(), free_limit: 3, paid_limit: None };
        assert!(unlimited.can_add(10_000));
        assert!(!unlimited.over_limit(10_000));
        assert!(License { plan: "x".into(), free_limit: 3, paid_limit: None }.validate().is_err());
        assert!(License { plan: "free".into(), free_limit: 0, paid_limit: None }.validate().is_err());
    }

    #[test]
    fn cadastro_so_aceita_tailnet() {
        assert_eq!(valid_tailnet_address("100.73.59.108").as_deref(), Some("100.73.59.108"));
        assert_eq!(valid_tailnet_address("Orfeu.Exemplo.ts.net.").as_deref(), Some("orfeu.exemplo.ts.net"));
        assert!(valid_tailnet_address("fd7a:115c:a1e0::1").is_some());
        assert!(valid_tailnet_address("192.168.1.20").is_none());
        assert!(valid_tailnet_address("8.8.8.8").is_none());
        assert!(valid_tailnet_address("https://100.64.0.1:8120").is_none());
        assert!(valid_tailnet_address("orfeu.local").is_none());
        assert!(valid_tailnet_address("100.64.0.1:8120").is_none());
    }

    #[test]
    fn arquivo_gitops_deterministico_sem_segredo() {
        let file = GitOpsFile {
            version: 1,
            license: License::default(),
            host_count: 99,
            hosts: vec![
                HostRecord { name: "orfeu".into(), role: "agent".into(), tailnet_address: Some("100.64.0.20".into()), periphery_port: 8120 },
                HostRecord { name: "agamemnon".into(), role: "panel".into(), tailnet_address: None, periphery_port: 8120 },
            ],
        };
        let rendered = file.render();
        assert!(rendered.contains("\"host_count\": 2"), "{rendered}");
        assert!(rendered.find("agamemnon").unwrap() < rendered.find("orfeu").unwrap());
        assert_eq!(GitOpsFile::parse(&rendered).unwrap().render(), rendered);
        assert!(GitOpsFile::parse("{\"license\":{\"plan\":\"free\"},\"hosts\":[],\"passkey\":\"x\"}").is_err());
        assert!(GitOpsFile::parse(
            "{\"hosts\":[{\"name\":\"x\",\"role\":\"agent\",\"tailnet_address\":\"192.168.0.2\"}]}"
        )
        .is_err());
    }

    #[test]
    fn versao_alvo_validada_para_comando_fixo() {
        assert!(valid_version("1.19.5"));
        assert!(!valid_version("1.19.5; rm -rf /"));
        assert!(!valid_version(""));
        assert!(!valid_version("-oProxyCommand=x"));
    }

    #[test]
    fn gitops_grava_e_envia_sem_segredo() {
        // Repositório local como remoto: prova commit/push e arquivo limpo.
        let base = std::env::temp_dir().join(format!("vl-hosts-teste-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(&base).unwrap();
        let remote = base.join("remoto.git");
        let seed = base.join("seed");
        let run = |args: &[&str], cwd: Option<&FsPath>| {
            let mut command = Command::new("git");
            command.args(args);
            if let Some(dir) = cwd {
                command.current_dir(dir);
            }
            assert!(command.output().unwrap().status.success(), "{args:?}");
        };
        run(&["init", "--bare", "-b", "main", &remote.to_string_lossy()], None);
        run(&["clone", &remote.to_string_lossy(), &seed.to_string_lossy()], None);
        run(&["config", "user.name", "Teste"], Some(&seed));
        run(&["config", "user.email", "teste@localhost"], Some(&seed));
        std::fs::write(seed.join("README.md"), "apps\n").unwrap();
        run(&["add", "."], Some(&seed));
        run(&["commit", "-m", "inicio"], Some(&seed));
        run(&["push", "origin", "main"], Some(&seed));

        let cfg = GitSettings {
            url: remote.to_string_lossy().to_string(),
            token: String::new(),
            branch: "main".into(),
            user_name: "VerticeLab".into(),
            user_email: "verticelab@localhost".into(),
            repo_dir: base.join("clone"),
        };
        let file = GitOpsFile {
            version: 1,
            license: License::default(),
            host_count: 0,
            hosts: vec![
                HostRecord { name: "agamemnon".into(), role: "panel".into(), tailnet_address: None, periphery_port: 8120 },
                HostRecord { name: "orfeu".into(), role: "agent".into(), tailnet_address: Some("100.64.0.20".into()), periphery_port: 8120 },
            ],
        };
        assert!(write_gitops(&cfg, &file, "feat(hosts): teste".into()).unwrap());
        // Segunda gravação igual não commita de novo.
        assert!(!write_gitops(&cfg, &file, "feat(hosts): teste".into()).unwrap());
        run_git(&cfg, &["fetch", "origin"], Some(&seed)).unwrap();
        let shown = run_git(&cfg, &["show", "origin/main:verticelab/hosts.json"], Some(&seed)).unwrap();
        assert!(shown.contains("\"host_count\": 2"), "{shown}");
        assert!(!shown.to_lowercase().contains("passkey"));
        let _ = std::fs::remove_dir_all(&base);
    }
}
