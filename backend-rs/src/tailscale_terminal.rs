//! Terminal SSH para hosts da tailnet, só no Rust.
//!
//! Segurança:
//! - o destino nunca vem do navegador: o `id` precisa existir no status atual
//!   do Tailscale (LocalAPI por socket Unix) e o IP precisa ser da tailnet
//!   (100.64.0.0/10 ou fd7a:115c:a1e0::/48);
//! - só administrador, com a senha do painel a cada abertura e a cada troca
//!   de chave;
//! - a chave privada fica no volume de dados com 0600 e nunca sai pela API;
//!   só a chave pública e a impressão digital são mostradas;
//! - abertura, recusa e encerramento ficam no histórico de atividades, sem
//!   registrar comandos nem saída;
//! - nenhuma porta nova é aberta: o terminal usa o WebSocket do próprio
//!   painel e o SSH sai apenas para o IP da tailnet do peer escolhido.

use axum::{
    extract::{
        ws::{Message, WebSocket, WebSocketUpgrade},
        Extension, Path, State,
    },
    http::{header, HeaderMap, StatusCode},
    response::{IntoResponse, Response},
    Json,
};
use futures_util::{SinkExt, StreamExt};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{
    collections::{HashMap, VecDeque},
    fs,
    io::{Read, Write},
    net::IpAddr,
    path::{Path as FsPath, PathBuf},
    process::{Command, Stdio},
    sync::{Arc, Mutex},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

use crate::{auth::SessionUser, AppState};

const MAX_KEY_BYTES: usize = 16_384;
const MAX_ATTEMPTS: usize = 5;
const ATTEMPT_WINDOW: Duration = Duration::from_secs(300);
const IDLE_LIMIT: Duration = Duration::from_secs(30 * 60);
const SESSION_LIMIT: Duration = Duration::from_secs(4 * 3600);

#[derive(Clone, Serialize, Deserialize)]
struct SshConfig {
    user: String,
    port: u16,
}

#[derive(Default, Serialize, Deserialize)]
struct StoredConfig {
    #[serde(default)]
    hosts: HashMap<String, SshConfig>,
}

#[derive(Clone, Serialize)]
struct SessionRecord {
    id: String,
    username: String,
    host_id: String,
    host_name: String,
    address: String,
    started_at: i64,
    #[serde(skip_serializing_if = "Option::is_none")]
    ended_at: Option<i64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    reason: Option<String>,
}

pub struct TerminalState {
    data_dir: PathBuf,
    sessions: Mutex<HashMap<String, SessionRecord>>,
    recent: Mutex<VecDeque<SessionRecord>>,
    attempts: Mutex<HashMap<String, Vec<Instant>>>,
}

impl TerminalState {
    pub fn new(data_dir: PathBuf) -> Self {
        Self {
            data_dir,
            sessions: Mutex::new(HashMap::new()),
            recent: Mutex::new(VecDeque::new()),
            attempts: Mutex::new(HashMap::new()),
        }
    }

    fn dir(&self) -> PathBuf {
        self.data_dir.join("tailscale-terminal")
    }
    fn key_path(&self) -> PathBuf {
        self.dir().join("ssh_key")
    }
    fn public_key_path(&self) -> PathBuf {
        self.dir().join("ssh_key.pub")
    }
    fn known_hosts_path(&self) -> PathBuf {
        self.dir().join("known_hosts")
    }
    fn config_path(&self) -> PathBuf {
        self.dir().join("config.json")
    }

    fn ensure_dir(&self) -> Result<(), String> {
        let dir = self.dir();
        fs::create_dir_all(&dir).map_err(|_| "Não foi possível preparar a pasta do terminal.".to_string())?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let _ = fs::set_permissions(&dir, fs::Permissions::from_mode(0o700));
        }
        Ok(())
    }

    fn config(&self) -> StoredConfig {
        fs::read_to_string(self.config_path())
            .ok()
            .and_then(|raw| serde_json::from_str(&raw).ok())
            .unwrap_or_default()
    }

    fn save_config(&self, config: &StoredConfig) -> Result<(), String> {
        self.ensure_dir()?;
        write_private(
            &self.config_path(),
            serde_json::to_string_pretty(config).map_err(|_| "Configuração inválida.".to_string())?.as_bytes(),
        )
    }

    fn key_status(&self) -> Value {
        let configured = self.key_path().is_file();
        let public_key = if configured {
            fs::read_to_string(self.public_key_path()).unwrap_or_default().trim().to_string()
        } else {
            String::new()
        };
        let fingerprint = if configured { fingerprint(&self.public_key_path()) } else { String::new() };
        json!({
            "configured": configured,
            "public_key": public_key,
            "fingerprint": fingerprint,
        })
    }

    pub(crate) fn check_password(&self, st: &AppState, user: &SessionUser, password: &str) -> Result<(), Response> {
        if !user.is_admin {
            return Err(crate::err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto."));
        }
        {
            let mut attempts = self.attempts.lock().unwrap();
            let now = Instant::now();
            let recent: Vec<Instant> = attempts
                .get(&user.username)
                .map(|v| v.iter().copied().filter(|t| now.duration_since(*t) < ATTEMPT_WINDOW).collect())
                .unwrap_or_default();
            if recent.len() >= MAX_ATTEMPTS {
                attempts.insert(user.username.clone(), recent);
                return Err(crate::err(
                    StatusCode::TOO_MANY_REQUESTS,
                    "Muitas tentativas. Aguarde alguns minutos e tente de novo.",
                ));
            }
            attempts.insert(user.username.clone(), recent);
        }
        if password.is_empty() || st.auth.check_credentials(&user.username, password).is_none() {
            self.attempts
                .lock()
                .unwrap()
                .entry(user.username.clone())
                .or_default()
                .push(Instant::now());
            return Err(crate::err(StatusCode::FORBIDDEN, "Senha incorreta."));
        }
        self.attempts.lock().unwrap().remove(&user.username);
        Ok(())
    }
}

fn write_private(path: &FsPath, bytes: &[u8]) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|_| "Não foi possível gravar o arquivo.".to_string())?;
    }
    let tmp = path.with_extension("tmp");
    {
        let mut file = fs::File::create(&tmp).map_err(|_| "Não foi possível gravar o arquivo.".to_string())?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            file.set_permissions(fs::Permissions::from_mode(0o600))
                .map_err(|_| "Não foi possível proteger o arquivo.".to_string())?;
        }
        file.write_all(bytes).map_err(|_| "Não foi possível gravar o arquivo.".to_string())?;
        file.sync_all().ok();
    }
    fs::rename(&tmp, path).map_err(|_| "Não foi possível gravar o arquivo.".to_string())?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(path, fs::Permissions::from_mode(0o600));
    }
    Ok(())
}

fn fingerprint(public_key: &FsPath) -> String {
    let output = Command::new("ssh-keygen").arg("-lf").arg(public_key).output();
    match output {
        Ok(out) if out.status.success() => String::from_utf8_lossy(&out.stdout)
            .split_whitespace()
            .nth(1)
            .unwrap_or_default()
            .to_string(),
        _ => String::new(),
    }
}

fn derive_public_key(key: &FsPath) -> Result<String, String> {
    let output = Command::new("ssh-keygen")
        .arg("-y")
        .arg("-f")
        .arg(key)
        .stdin(Stdio::null())
        .output()
        .map_err(|_| "O cliente SSH não está disponível no servidor.".to_string())?;
    if !output.status.success() {
        return Err("Chave privada inválida ou protegida por senha. Use uma chave sem senha, guardada só no painel.".into());
    }
    let public = String::from_utf8_lossy(&output.stdout).trim().to_string();
    if public.is_empty() {
        return Err("Chave privada inválida.".into());
    }
    Ok(format!("{public} verticelab-tailscale-terminal\n"))
}

/// IP da tailnet: CGNAT 100.64.0.0/10 ou o ULA fd7a:115c:a1e0::/48 do Tailscale.
pub fn is_tailnet_ip(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v4) => {
            let o = v4.octets();
            o[0] == 100 && (64..=127).contains(&o[1])
        }
        IpAddr::V6(v6) => {
            let s = v6.segments();
            s[0] == 0xfd7a && s[1] == 0x115c && s[2] == 0xa1e0
        }
    }
}

fn valid_user(user: &str) -> bool {
    let user = user.trim();
    !user.is_empty()
        && user.len() <= 32
        && user
            .chars()
            .enumerate()
            .all(|(i, c)| c.is_ascii_lowercase() || c == '_' || (i > 0 && (c.is_ascii_digit() || c == '-')))
}

#[derive(Clone)]
struct Peer {
    id: String,
    name: String,
    dns_name: String,
    os: String,
    addresses: Vec<String>,
    online: bool,
    last_seen: String,
    relay: String,
    exit_node: bool,
    self_host: bool,
}

fn peer_from(value: &Value, self_host: bool) -> Option<Peer> {
    let id = value.get("ID")?.as_str()?.trim().to_string();
    if id.is_empty() || id.len() > 128 || !id.chars().all(|c| c.is_ascii_alphanumeric() || "-_".contains(c)) {
        return None;
    }
    let addresses: Vec<String> = value
        .get("TailscaleIPs")
        .and_then(Value::as_array)
        .map(|items| {
            items
                .iter()
                .filter_map(Value::as_str)
                .filter(|raw| raw.parse::<IpAddr>().map(is_tailnet_ip).unwrap_or(false))
                .map(str::to_string)
                .collect()
        })
        .unwrap_or_default();
    if addresses.is_empty() {
        return None;
    }
    Some(Peer {
        id,
        name: value.get("HostName").and_then(Value::as_str).unwrap_or_default().trim().to_string(),
        dns_name: value
            .get("DNSName")
            .and_then(Value::as_str)
            .unwrap_or_default()
            .trim_end_matches('.')
            .to_string(),
        os: value.get("OS").and_then(Value::as_str).unwrap_or_default().to_string(),
        addresses,
        online: value.get("Online").and_then(Value::as_bool).unwrap_or(false),
        last_seen: value.get("LastSeen").and_then(Value::as_str).unwrap_or_default().to_string(),
        relay: value.get("Relay").and_then(Value::as_str).unwrap_or_default().to_string(),
        exit_node: value.get("ExitNode").and_then(Value::as_bool).unwrap_or(false),
        self_host,
    })
}

fn parse_status(value: &Value) -> Vec<Peer> {
    let mut peers = Vec::new();
    if let Some(self_peer) = value.get("Self").and_then(|v| peer_from(v, true)) {
        peers.push(self_peer);
    }
    if let Some(map) = value.get("Peer").and_then(Value::as_object) {
        for peer in map.values().filter_map(|v| peer_from(v, false)) {
            peers.push(peer);
        }
    }
    peers.sort_by(|a, b| {
        b.online
            .cmp(&a.online)
            .then_with(|| a.name.to_lowercase().cmp(&b.name.to_lowercase()))
            .then_with(|| a.id.cmp(&b.id))
    });
    peers
}

fn decode_chunked(body: &[u8]) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let mut rest = body;
    loop {
        let line_end = rest.windows(2).position(|w| w == b"\r\n")?;
        let size = usize::from_str_radix(std::str::from_utf8(&rest[..line_end]).ok()?.trim(), 16).ok()?;
        rest = &rest[line_end + 2..];
        if size == 0 {
            return Some(out);
        }
        if rest.len() < size + 2 {
            return None;
        }
        out.extend_from_slice(&rest[..size]);
        rest = &rest[size + 2..];
    }
}

#[cfg(unix)]
fn status_from_socket(path: &FsPath) -> Result<Value, String> {
    use std::os::unix::net::UnixStream;
    let mut stream = UnixStream::connect(path)
        .map_err(|_| "Tailscale não encontrado no host do painel. Confira se ele está instalado e conectado.".to_string())?;
    stream
        .set_read_timeout(Some(Duration::from_secs(5)))
        .map_err(|_| "O Tailscale não respondeu.".to_string())?;
    stream
        .set_write_timeout(Some(Duration::from_secs(5)))
        .map_err(|_| "O Tailscale não respondeu.".to_string())?;
    stream
        .write_all(b"GET /localapi/v0/status HTTP/1.1\r\nHost: local-tailscaled.sock\r\nConnection: close\r\n\r\n")
        .map_err(|_| "O Tailscale não respondeu.".to_string())?;
    let mut raw = Vec::new();
    stream
        .take(4 * 1024 * 1024)
        .read_to_end(&mut raw)
        .map_err(|_| "O Tailscale não respondeu.".to_string())?;
    let split = raw
        .windows(4)
        .position(|w| w == b"\r\n\r\n")
        .ok_or_else(|| "Resposta inválida do Tailscale.".to_string())?;
    let headers = String::from_utf8_lossy(&raw[..split]).to_lowercase();
    if !headers.starts_with("http/1.1 200") && !headers.starts_with("http/1.0 200") {
        return Err("O Tailscale recusou a leitura do estado da tailnet.".into());
    }
    let body = &raw[split + 4..];
    let body = if headers.contains("transfer-encoding: chunked") {
        decode_chunked(body).ok_or_else(|| "Resposta inválida do Tailscale.".to_string())?
    } else {
        body.to_vec()
    };
    serde_json::from_slice(&body).map_err(|_| "Resposta inválida do Tailscale.".to_string())
}

#[cfg(not(unix))]
fn status_from_socket(_path: &FsPath) -> Result<Value, String> {
    Err("Terminal Tailscale disponível apenas no servidor Linux do painel.".into())
}

fn tailscale_status() -> Result<Vec<Peer>, String> {
    // Arquivo de estado só para teste/CI, quando o operador o configura.
    if let Ok(file) = std::env::var("VERTICELAB_TAILSCALE_STATUS_FILE") {
        if !file.is_empty() {
            let raw = fs::read_to_string(file).map_err(|_| "Arquivo de estado do Tailscale indisponível.".to_string())?;
            let value: Value = serde_json::from_str(&raw).map_err(|_| "Arquivo de estado do Tailscale inválido.".to_string())?;
            return Ok(parse_status(&value));
        }
    }
    let socket = std::env::var("VERTICELAB_TAILSCALE_SOCKET")
        .unwrap_or_else(|_| "/var/run/tailscale/tailscaled.sock".into());
    Ok(parse_status(&status_from_socket(FsPath::new(&socket))?))
}

fn peer_view(peer: &Peer, config: &StoredConfig) -> Value {
    let ssh = config.hosts.get(&peer.id);
    json!({
        "id": peer.id,
        "name": if peer.name.is_empty() { peer.dns_name.clone() } else { peer.name.clone() },
        "dns_name": peer.dns_name,
        "os": peer.os,
        "addresses": peer.addresses,
        "online": peer.online,
        "last_seen": peer.last_seen,
        "relay": peer.relay,
        "exit_node": peer.exit_node,
        "self": peer.self_host,
        "ssh_user": ssh.map(|c| c.user.clone()).unwrap_or_default(),
        "ssh_port": ssh.map(|c| c.port).unwrap_or(22),
        "ssh_configured": ssh.is_some(),
    })
}

fn admin(user: &SessionUser) -> Result<(), Response> {
    if user.is_admin {
        Ok(())
    } else {
        Err(crate::err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto."))
    }
}

pub async fn hosts(State(st): State<AppState>, Extension(user): Extension<SessionUser>) -> Response {
    if let Err(res) = admin(&user) {
        return res;
    }
    match tailscale_status() {
        Ok(peers) => {
            let config = st.tailscale_terminal.config();
            Json(json!({
                "available": true,
                "hosts": peers.iter().map(|p| peer_view(p, &config)).collect::<Vec<_>>(),
                "key": st.tailscale_terminal.key_status(),
            }))
            .into_response()
        }
        Err(message) => Json(json!({
            "available": false,
            "message": message,
            "hosts": [],
            "key": st.tailscale_terminal.key_status(),
        }))
        .into_response(),
    }
}

#[derive(Deserialize)]
pub struct KeyRequest {
    password: String,
    key: String,
}

pub async fn save_key(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<KeyRequest>,
) -> Response {
    if let Err(res) = st.tailscale_terminal.check_password(&st, &user, &req.password) {
        return res;
    }
    let key = req.key.trim().to_string() + "\n";
    if key.len() > MAX_KEY_BYTES || !key.starts_with("-----BEGIN ") || !key.contains("PRIVATE KEY-----") {
        return crate::err(StatusCode::BAD_REQUEST, "Cole a chave privada inteira (começa com -----BEGIN).");
    }
    if let Err(message) = st.tailscale_terminal.ensure_dir() {
        return crate::err(StatusCode::INTERNAL_SERVER_ERROR, message);
    }
    let tmp = st.tailscale_terminal.dir().join("ssh_key.new");
    if let Err(message) = write_private(&tmp, key.as_bytes()) {
        return crate::err(StatusCode::INTERNAL_SERVER_ERROR, message);
    }
    let public = match derive_public_key(&tmp) {
        Ok(public) => public,
        Err(message) => {
            let _ = fs::remove_file(&tmp);
            return crate::err(StatusCode::BAD_REQUEST, message);
        }
    };
    if fs::rename(&tmp, st.tailscale_terminal.key_path()).is_err() {
        let _ = fs::remove_file(&tmp);
        return crate::err(StatusCode::INTERNAL_SERVER_ERROR, "Não foi possível guardar a chave.");
    }
    if let Err(message) = write_private(&st.tailscale_terminal.public_key_path(), public.as_bytes()) {
        return crate::err(StatusCode::INTERNAL_SERVER_ERROR, message);
    }
    let _ = crate::historico_atividade::registra(
        &st.tailscale_terminal.data_dir,
        "terminal-tailscale",
        &format!("{} cadastrou a chave SSH do terminal Tailscale", user.username),
    );
    Json(st.tailscale_terminal.key_status()).into_response()
}

#[derive(Deserialize)]
pub struct PasswordRequest {
    password: String,
}

pub async fn generate_key(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<PasswordRequest>,
) -> Response {
    if let Err(res) = st.tailscale_terminal.check_password(&st, &user, &req.password) {
        return res;
    }
    if st.tailscale_terminal.key_path().is_file() {
        return crate::err(
            StatusCode::CONFLICT,
            "Já existe uma chave. Remova a atual antes de gerar outra, para não perder o acesso aos hosts.",
        );
    }
    if let Err(message) = st.tailscale_terminal.ensure_dir() {
        return crate::err(StatusCode::INTERNAL_SERVER_ERROR, message);
    }
    let tmp = st.tailscale_terminal.dir().join("ssh_key.new");
    let _ = fs::remove_file(&tmp);
    let _ = fs::remove_file(tmp.with_extension("new.pub"));
    let output = Command::new("ssh-keygen")
        .args(["-t", "ed25519", "-N", "", "-C", "verticelab-tailscale-terminal", "-f"])
        .arg(&tmp)
        .stdin(Stdio::null())
        .output();
    match output {
        Ok(out) if out.status.success() => {}
        _ => return crate::err(StatusCode::INTERNAL_SERVER_ERROR, "Não foi possível gerar a chave SSH."),
    }
    let public_tmp = tmp.with_extension("new.pub");
    if fs::rename(&tmp, st.tailscale_terminal.key_path()).is_err()
        || fs::rename(&public_tmp, st.tailscale_terminal.public_key_path()).is_err()
    {
        return crate::err(StatusCode::INTERNAL_SERVER_ERROR, "Não foi possível guardar a chave gerada.");
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(st.tailscale_terminal.key_path(), fs::Permissions::from_mode(0o600));
    }
    let _ = crate::historico_atividade::registra(
        &st.tailscale_terminal.data_dir,
        "terminal-tailscale",
        &format!("{} gerou a chave SSH do terminal Tailscale", user.username),
    );
    Json(st.tailscale_terminal.key_status()).into_response()
}

pub async fn remove_key(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<PasswordRequest>,
) -> Response {
    if let Err(res) = st.tailscale_terminal.check_password(&st, &user, &req.password) {
        return res;
    }
    let _ = fs::remove_file(st.tailscale_terminal.key_path());
    let _ = fs::remove_file(st.tailscale_terminal.public_key_path());
    let _ = crate::historico_atividade::registra(
        &st.tailscale_terminal.data_dir,
        "terminal-tailscale",
        &format!("{} removeu a chave SSH do terminal Tailscale", user.username),
    );
    Json(st.tailscale_terminal.key_status()).into_response()
}

#[derive(Deserialize)]
pub struct SshConfigRequest {
    user: String,
    port: u16,
}

pub async fn save_ssh_config(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Path(id): Path<String>,
    Json(req): Json<SshConfigRequest>,
) -> Response {
    if let Err(res) = admin(&user) {
        return res;
    }
    if !valid_user(&req.user) {
        return crate::err(StatusCode::BAD_REQUEST, "Usuário SSH inválido.");
    }
    if req.port == 0 {
        return crate::err(StatusCode::BAD_REQUEST, "Porta SSH inválida.");
    }
    match tailscale_status() {
        Ok(peers) if peers.iter().any(|p| p.id == id) => {}
        Ok(_) => return crate::err(StatusCode::NOT_FOUND, "Host não encontrado na tailnet."),
        Err(message) => return crate::err(StatusCode::BAD_GATEWAY, message),
    }
    let mut config = st.tailscale_terminal.config();
    config.hosts.insert(id, SshConfig { user: req.user.trim().to_string(), port: req.port });
    if let Err(message) = st.tailscale_terminal.save_config(&config) {
        return crate::err(StatusCode::INTERNAL_SERVER_ERROR, message);
    }
    Json(json!({"ok": true})).into_response()
}

pub async fn sessions(State(st): State<AppState>, Extension(user): Extension<SessionUser>) -> Response {
    if let Err(res) = admin(&user) {
        return res;
    }
    let active: Vec<SessionRecord> = st.tailscale_terminal.sessions.lock().unwrap().values().cloned().collect();
    let recent: Vec<SessionRecord> = st.tailscale_terminal.recent.lock().unwrap().iter().cloned().collect();
    Json(json!({"active": active, "recent": recent})).into_response()
}

fn ssh_args(peer: &Peer, config: &SshConfig, key: &FsPath, known_hosts: &FsPath) -> Result<Vec<String>, String> {
    if !valid_user(&config.user) || config.port == 0 {
        return Err("Configuração SSH inválida.".into());
    }
    let address = peer
        .addresses
        .iter()
        .find(|raw| raw.parse::<IpAddr>().map(|ip| ip.is_ipv4() && is_tailnet_ip(ip)).unwrap_or(false))
        .or_else(|| peer.addresses.first())
        .ok_or_else(|| "Host sem endereço da tailnet.".to_string())?;
    let ip: IpAddr = address.parse().map_err(|_| "Endereço da tailnet inválido.".to_string())?;
    if !is_tailnet_ip(ip) {
        return Err("Destino fora da tailnet recusado.".into());
    }
    Ok(vec![
        "-tt".into(),
        "-o".into(),
        "BatchMode=yes".into(),
        "-o".into(),
        "IdentitiesOnly=yes".into(),
        "-o".into(),
        "StrictHostKeyChecking=accept-new".into(),
        "-o".into(),
        format!("UserKnownHostsFile={}", known_hosts.display()),
        "-o".into(),
        "GlobalKnownHostsFile=/dev/null".into(),
        "-o".into(),
        "ConnectTimeout=10".into(),
        "-o".into(),
        "ServerAliveInterval=30".into(),
        "-o".into(),
        "ServerAliveCountMax=3".into(),
        "-o".into(),
        "ClearAllForwardings=yes".into(),
        "-o".into(),
        "ForwardAgent=no".into(),
        "-o".into(),
        "ForwardX11=no".into(),
        "-o".into(),
        "RequestTTY=force".into(),
        "-p".into(),
        config.port.to_string(),
        "-i".into(),
        key.display().to_string(),
        format!("{}@{}", config.user.trim(), address),
    ])
}


/// Roda um comando fixo (montado pelo painel, nunca pelo navegador) num host
/// da tailnet, com a mesma chave, o mesmo usuário e a mesma conferência de
/// destino do terminal. Devolve (código, stdout, stderr).
pub(crate) async fn run_fixed_command(
    state: &TerminalState,
    address: &str,
    command: &str,
) -> Result<(i32, String, String), String> {
    let peers = tailscale_status()?;
    let peer = peers
        .iter()
        .find(|p| p.addresses.iter().any(|a| a == address) || p.dns_name == address)
        .ok_or_else(|| "Host não encontrado na tailnet agora.".to_string())?;
    let config = state.config();
    let ssh_config = config
        .hosts
        .get(&peer.id)
        .ok_or_else(|| "Configure o usuário SSH deste host no terminal da tailnet antes.".to_string())?;
    if !state.key_path().is_file() {
        return Err("A chave SSH do painel ainda não foi cadastrada no terminal da tailnet.".into());
    }
    let mut args = ssh_args(peer, ssh_config, &state.key_path(), &state.known_hosts_path())?;
    // Sem terminal interativo para comando fixo.
    args.retain(|a| a != "-tt" && a != "RequestTTY=force");
    args.push(command.to_string());
    let output = tokio::time::timeout(
        Duration::from_secs(240),
        tokio::process::Command::new("ssh").args(&args).stdin(Stdio::null()).output(),
    )
    .await
    .map_err(|_| "O comando no host demorou demais e foi interrompido.".to_string())?
    .map_err(|_| "O cliente SSH não está disponível no servidor.".to_string())?;
    Ok((
        output.status.code().unwrap_or(-1),
        String::from_utf8_lossy(&output.stdout).to_string(),
        String::from_utf8_lossy(&output.stderr).to_string(),
    ))
}

fn now_epoch() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs() as i64).unwrap_or(0)
}

fn session_id() -> String {
    use rand::RngCore;
    let mut bytes = [0u8; 12];
    rand::rngs::OsRng.fill_bytes(&mut bytes);
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn origin_allowed(headers: &HeaderMap) -> bool {
    let Some(origin) = headers.get(header::ORIGIN).and_then(|v| v.to_str().ok()) else {
        return true;
    };
    let Some(host) = headers.get(header::HOST).and_then(|v| v.to_str().ok()) else {
        return false;
    };
    origin
        .split_once("://")
        .map(|(_, rest)| rest.split('/').next().unwrap_or_default() == host)
        .unwrap_or(false)
}

pub async fn ws_terminal(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Path(id): Path<String>,
    headers: HeaderMap,
    ws: WebSocketUpgrade,
) -> Response {
    if !user.is_admin || user.must_change_password {
        return crate::err(StatusCode::FORBIDDEN, "Só administradores podem abrir o terminal.");
    }
    if !origin_allowed(&headers) {
        return crate::err(StatusCode::FORBIDDEN, "Origem recusada.");
    }
    ws.on_upgrade(move |socket| terminal_socket(st, user, id, socket))
}

#[derive(Deserialize)]
struct OpenRequest {
    password: String,
    #[serde(default)]
    cols: Option<u16>,
    #[serde(default)]
    rows: Option<u16>,
}

#[derive(Deserialize)]
struct InputMessage {
    #[serde(rename = "type")]
    kind: String,
    #[serde(default)]
    data: String,
    #[serde(default)]
    cols: Option<u16>,
    #[serde(default)]
    rows: Option<u16>,
}

async fn refuse(socket: &mut WebSocket, message: &str) {
    let _ = socket.send(Message::Text(json!({"error": message}).to_string())).await;
    let _ = socket.close().await;
}

async fn terminal_socket(st: AppState, user: SessionUser, id: String, mut socket: WebSocket) {
    let first = tokio::time::timeout(Duration::from_secs(15), socket.next()).await;
    let open: OpenRequest = match first {
        Ok(Some(Ok(Message::Text(text)))) => match serde_json::from_str(&text) {
            Ok(value) => value,
            Err(_) => {
                refuse(&mut socket, "Digite a sua senha para abrir o terminal.").await;
                return;
            }
        },
        _ => {
            refuse(&mut socket, "Digite a sua senha para abrir o terminal.").await;
            return;
        }
    };
    if let Err(res) = st.tailscale_terminal.check_password(&st, &user, &open.password) {
        let _ = crate::historico_atividade::registra(
            &st.tailscale_terminal.data_dir,
            "terminal-tailscale",
            &format!("abertura recusada para {} no host {id}", user.username),
        );
        let message = if res.status() == StatusCode::TOO_MANY_REQUESTS {
            "Muitas tentativas. Aguarde alguns minutos e tente de novo."
        } else {
            "Senha incorreta."
        };
        refuse(&mut socket, message).await;
        return;
    }
    let peers = match tailscale_status() {
        Ok(peers) => peers,
        Err(message) => {
            refuse(&mut socket, &message).await;
            return;
        }
    };
    let Some(peer) = peers.into_iter().find(|p| p.id == id) else {
        refuse(&mut socket, "Host não encontrado na tailnet. Atualize a lista e tente de novo.").await;
        return;
    };
    if !peer.online {
        refuse(&mut socket, "Este host está offline na tailnet.").await;
        return;
    }
    let config = st.tailscale_terminal.config();
    let Some(ssh_config) = config.hosts.get(&peer.id).cloned() else {
        refuse(&mut socket, "Configure o usuário SSH deste host antes de abrir o terminal.").await;
        return;
    };
    if !st.tailscale_terminal.key_path().is_file() {
        refuse(&mut socket, "Cadastre ou gere a chave SSH do painel antes de abrir o terminal.").await;
        return;
    }
    if let Err(message) = st.tailscale_terminal.ensure_dir() {
        refuse(&mut socket, &message).await;
        return;
    }
    let args = match ssh_args(
        &peer,
        &ssh_config,
        &st.tailscale_terminal.key_path(),
        &st.tailscale_terminal.known_hosts_path(),
    ) {
        Ok(args) => args,
        Err(message) => {
            refuse(&mut socket, &message).await;
            return;
        }
    };
    let address = peer.addresses.first().cloned().unwrap_or_default();
    let host_name = if peer.name.is_empty() { peer.dns_name.clone() } else { peer.name.clone() };
    // Registra antes de abrir: sem registro, não há terminal.
    if crate::historico_atividade::registra(
        &st.tailscale_terminal.data_dir,
        "terminal-tailscale",
        &format!("{} abriu terminal SSH em {} ({})", user.username, host_name, address),
    )
    .is_err()
    {
        refuse(&mut socket, "Não foi possível registrar a sessão; terminal não aberto.").await;
        return;
    }

    let cols = open.cols.unwrap_or(80).clamp(20, 400);
    let rows = open.rows.unwrap_or(24).clamp(5, 200);
    let pty_system = portable_pty::native_pty_system();
    let pair = match pty_system.openpty(portable_pty::PtySize {
        rows,
        cols,
        pixel_width: 0,
        pixel_height: 0,
    }) {
        Ok(pair) => pair,
        Err(_) => {
            refuse(&mut socket, "Não foi possível criar o terminal.").await;
            return;
        }
    };
    let mut command = portable_pty::CommandBuilder::new("ssh");
    command.args(&args);
    command.env("TERM", "xterm-256color");
    let mut child = match pair.slave.spawn_command(command) {
        Ok(child) => child,
        Err(_) => {
            refuse(&mut socket, "O cliente SSH não está disponível no servidor.").await;
            return;
        }
    };
    drop(pair.slave);
    let mut reader = match pair.master.try_clone_reader() {
        Ok(reader) => reader,
        Err(_) => {
            let _ = child.kill();
            refuse(&mut socket, "Não foi possível ler o terminal.").await;
            return;
        }
    };
    let writer = match pair.master.take_writer() {
        Ok(writer) => Arc::new(Mutex::new(writer)),
        Err(_) => {
            let _ = child.kill();
            refuse(&mut socket, "Não foi possível escrever no terminal.").await;
            return;
        }
    };
    let master = Arc::new(Mutex::new(pair.master));
    let record = SessionRecord {
        id: session_id(),
        username: user.username.clone(),
        host_id: peer.id.clone(),
        host_name: host_name.clone(),
        address: address.clone(),
        started_at: now_epoch(),
        ended_at: None,
        reason: None,
    };
    st.tailscale_terminal
        .sessions
        .lock()
        .unwrap()
        .insert(record.id.clone(), record.clone());
    if socket
        .send(Message::Text(json!({"ready": true, "session_id": record.id}).to_string()))
        .await
        .is_err()
    {
        let _ = child.kill();
        finish_session(&st, record, "cliente desconectou");
        return;
    }

    let (tx, mut rx) = tokio::sync::mpsc::channel::<Vec<u8>>(64);
    std::thread::spawn(move || {
        let mut buf = [0u8; 8192];
        loop {
            match reader.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(n) => {
                    if tx.blocking_send(buf[..n].to_vec()).is_err() {
                        break;
                    }
                }
            }
        }
    });

    let started = Instant::now();
    let mut last_activity = Instant::now();
    let mut reason = "encerrado";
    loop {
        if started.elapsed() >= SESSION_LIMIT {
            reason = "limite de duração";
            break;
        }
        if last_activity.elapsed() >= IDLE_LIMIT {
            reason = "inatividade";
            break;
        }
        tokio::select! {
            output = rx.recv() => {
                match output {
                    Some(bytes) => {
                        last_activity = Instant::now();
                        if socket.send(Message::Text(String::from_utf8_lossy(&bytes).into_owned())).await.is_err() {
                            reason = "cliente desconectou";
                            break;
                        }
                    }
                    None => {
                        reason = "ssh encerrado";
                        break;
                    }
                }
            }
            incoming = socket.next() => {
                match incoming {
                    Some(Ok(Message::Text(text))) => {
                        last_activity = Instant::now();
                        if let Ok(message) = serde_json::from_str::<InputMessage>(&text) {
                            match message.kind.as_str() {
                                "input" => {
                                    let writer = writer.clone();
                                    let data = message.data.into_bytes();
                                    let _ = tokio::task::spawn_blocking(move || {
                                        let mut guard = writer.lock().unwrap();
                                        guard.write_all(&data).and_then(|_| guard.flush())
                                    }).await;
                                }
                                "resize" => {
                                    let cols = message.cols.unwrap_or(cols).clamp(20, 400);
                                    let rows = message.rows.unwrap_or(rows).clamp(5, 200);
                                    if let Ok(master) = master.lock() {
                                        let _ = master.resize(portable_pty::PtySize { rows, cols, pixel_width: 0, pixel_height: 0 });
                                    }
                                }
                                _ => {}
                            }
                        }
                    }
                    Some(Ok(Message::Ping(bytes))) => {
                        let _ = socket.send(Message::Pong(bytes)).await;
                    }
                    Some(Ok(Message::Close(_))) | None => {
                        reason = "cliente desconectou";
                        break;
                    }
                    Some(Err(_)) => {
                        reason = "cliente desconectou";
                        break;
                    }
                    _ => {}
                }
            }
            _ = tokio::time::sleep(Duration::from_secs(15)) => {}
        }
        match child.try_wait() {
            Ok(Some(_)) => {
                reason = "ssh encerrado";
                break;
            }
            Ok(None) => {}
            Err(_) => break,
        }
    }
    let _ = child.kill();
    let _ = child.wait();
    finish_session(&st, record, reason);
    let _ = socket
        .send(Message::Close(Some(axum::extract::ws::CloseFrame {
            code: 1000,
            reason: reason.into(),
        })))
        .await;
}

fn finish_session(st: &AppState, mut record: SessionRecord, reason: &str) {
    st.tailscale_terminal.sessions.lock().unwrap().remove(&record.id);
    record.ended_at = Some(now_epoch());
    record.reason = Some(reason.to_string());
    {
        let mut recent = st.tailscale_terminal.recent.lock().unwrap();
        recent.push_front(record.clone());
        recent.truncate(50);
    }
    let _ = crate::historico_atividade::registra(
        &st.tailscale_terminal.data_dir,
        "terminal-tailscale",
        &format!(
            "{} encerrou terminal SSH em {} ({}) · {reason}",
            record.username, record.host_name, record.address
        ),
    );
}

#[cfg(test)]
mod tests {
    use super::*;

    fn peer(address: &str) -> Peer {
        Peer {
            id: "node1".into(),
            name: "agamemnon".into(),
            dns_name: "agamemnon.tail.ts.net".into(),
            os: "linux".into(),
            addresses: vec![address.into()],
            online: true,
            last_seen: String::new(),
            relay: String::new(),
            exit_node: false,
            self_host: false,
        }
    }

    #[test]
    fn so_ip_da_tailnet() {
        assert!(is_tailnet_ip("100.64.0.1".parse().unwrap()));
        assert!(is_tailnet_ip("100.127.255.254".parse().unwrap()));
        assert!(!is_tailnet_ip("100.128.0.1".parse().unwrap()));
        assert!(!is_tailnet_ip("192.168.1.10".parse().unwrap()));
        assert!(!is_tailnet_ip("8.8.8.8".parse().unwrap()));
        assert!(is_tailnet_ip("fd7a:115c:a1e0::1".parse().unwrap()));
        assert!(!is_tailnet_ip("fd00::1".parse().unwrap()));
    }

    #[test]
    fn status_ignora_peer_sem_ip_da_tailnet_e_ordena_online() {
        let status = json!({
            "Self": {"ID":"self1","HostName":"painel","TailscaleIPs":["100.64.0.2"],"Online":true},
            "Peer": {
                "a": {"ID":"off1","HostName":"zzz","TailscaleIPs":["100.64.0.3"],"Online":false},
                "b": {"ID":"on1","HostName":"aaa","TailscaleIPs":["100.64.0.4","192.168.1.4"],"Online":true},
                "c": {"ID":"lan1","HostName":"lan","TailscaleIPs":["192.168.1.5"],"Online":true}
            }
        });
        let peers = parse_status(&status);
        assert_eq!(peers.len(), 3);
        assert_eq!(peers[0].name, "aaa");
        assert_eq!(peers[1].name, "painel");
        assert_eq!(peers[0].addresses, vec!["100.64.0.4"]);
    }

    #[test]
    fn comando_ssh_sem_shell_e_sem_encaminhamento() {
        let args = ssh_args(
            &peer("100.79.25.63"),
            &SshConfig { user: "jao".into(), port: 22 },
            FsPath::new("/data/ssh_key"),
            FsPath::new("/data/known_hosts"),
        )
        .unwrap();
        assert_eq!(args.last().unwrap(), "jao@100.79.25.63");
        assert!(args.iter().any(|a| a == "ClearAllForwardings=yes"));
        assert!(args.iter().any(|a| a == "ForwardAgent=no"));
        assert!(args.iter().any(|a| a == "StrictHostKeyChecking=accept-new"));
        assert!(ssh_args(
            &peer("192.168.1.10"),
            &SshConfig { user: "jao".into(), port: 22 },
            FsPath::new("/data/ssh_key"),
            FsPath::new("/data/known_hosts"),
        )
        .is_err());
        assert!(!valid_user("root;rm"));
        assert!(!valid_user("-oProxyCommand=x"));
    }

    #[test]
    fn chunked_do_localapi() {
        assert_eq!(decode_chunked(b"4\r\nWiki\r\n5\r\npedia\r\n0\r\n\r\n").unwrap(), b"Wikipedia");
        assert!(decode_chunked(b"zz\r\nx").is_none());
    }
}
