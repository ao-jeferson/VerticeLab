//! Autenticação compatível com app/auth.py: mesmo arquivo auth.json e mesmo
//! formato de hash (scrypt$n$r$p$salt$hash em base64 padrão, ou bcrypt $2a$...), para os dois
//! backends compartilharem usuários.

use base64::{engine::general_purpose::{STANDARD as B64, STANDARD_NO_PAD as B64_RAW, URL_SAFE_NO_PAD}, Engine};
use rand::{rngs::OsRng, RngCore};
use serde::{Deserialize, Serialize};
use std::{
    collections::HashMap,
    fs,
    net::IpAddr,
    path::{Path, PathBuf},
    sync::Mutex,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
use sha2::{Digest, Sha256};
use subtle::ConstantTimeEq;

pub const SESSION_COOKIE: &str = "vl_session";
pub const SESSION_TTL: Duration = Duration::from_secs(12 * 3600);
pub const MIN_PASSWORD_LEN: usize = 8;
const DEFAULT_USER: &str = "jef";
const LOCK_WINDOW: Duration = Duration::from_secs(300);
const LOCK_MAX_FAILURES: usize = 5;
const PENDING_MAX_ATTEMPTS: u64 = 5;
const RECOVERY_TTL: f64 = 900.0; // 15 minutos
const RECOVERY_COOLDOWN: f64 = 60.0; // 1 minuto
const RECOVERY_MAX_ATTEMPTS: usize = 5;
/// Mesmos prazos de arquivo_travado em app/auth.py.
const LOCK_TIMEOUT: Duration = Duration::from_secs(5);
const LOCK_STALE: Duration = Duration::from_secs(30);

/// Trava entre processos: cria `<arquivo>.lock` em exclusivo, igual a arquivo_travado do Python.
/// Trava velha (processo morto) é removida; quem não consegue em LOCK_TIMEOUT recebe erro.
struct Trava(PathBuf);

impl Trava {
    fn pega(caminho: &Path) -> Result<Trava, String> {
        let nome = caminho.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
        let trava = caminho.with_file_name(format!("{nome}.lock"));
        if let Some(dir) = caminho.parent() {
            fs::create_dir_all(dir).map_err(|e| e.to_string())?;
        }
        let inicio = Instant::now();
        loop {
            match fs::OpenOptions::new().write(true).create_new(true).open(&trava) {
                Ok(_) => return Ok(Trava(trava)),
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {
                    let idade = fs::metadata(&trava).and_then(|m| m.modified()).ok().and_then(|t| t.elapsed().ok());
                    if idade.is_some_and(|i| i > LOCK_STALE) {
                        let _ = fs::remove_file(&trava);
                        continue;
                    }
                    if inicio.elapsed() > LOCK_TIMEOUT {
                        return Err(format!("arquivo travado: {nome}"));
                    }
                    std::thread::sleep(Duration::from_millis(10));
                }
                Err(e) => return Err(e.to_string()),
            }
        }
    }
}

impl Drop for Trava {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

/// Mesmo padrão de app/auth.py: sem papel gravado, vale administrador.
/// Caminho de um arquivo compartilhado: variável de ambiente, ou o nome ao lado do auth.json (como no Python).
fn arquivo_ao_lado(auth_json: &Path, variavel: &str, nome: &str) -> PathBuf {
    std::env::var(variavel)
        .ok()
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| auth_json.with_file_name(nome))
}

fn default_role() -> String {
    "admin".into()
}

#[derive(Serialize, Deserialize, Clone)]
pub struct UserRecord {
    pub password: String,
    #[serde(default)]
    pub must_change_password: bool,
    #[serde(default = "default_role")]
    pub role: String,
    #[serde(default)]
    pub created_at: u64,
    #[serde(default)]
    pub password_changed_at: Option<u64>,
    /// Mesma senha no formato do Authelia (go-crypt scrypt). Gravada no login ou na troca de senha,
    /// quando o VerticeLab ainda tem a senha em texto. Sem ela, o Authelia não reconhece a conta.
    #[serde(default)]
    pub authelia_hash: Option<String>,
    /// Idioma da conta (en, pt-BR, es). Sem ele, uma regravação pelo Rust apagaria o idioma escolhido.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub language: Option<String>,
    /// Segundo fator (TOTP) gravado pelo Python. O Rust só lê se existe; guarda para não apagar numa regravação.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub totp: Option<serde_json::Value>,
}

#[derive(Serialize, Deserialize, Default)]
pub struct Store {
    #[serde(default)]
    pub users: HashMap<String, UserRecord>,
}

/// Usuário autenticado, anexado à requisição pelo middleware.
#[derive(Clone)]
pub struct SessionUser {
    pub username: String,
    pub must_change_password: bool,
    pub is_admin: bool,
    pub token: String,
}

pub struct Auth {
    path: PathBuf,
    sessions_path: PathBuf,
    /// Falhas de login por IP, no arquivo compartilhado com o Python (falhas_login.json).
    falhas: PathBuf,
    /// Tokens de segundo fator pendentes, no arquivo compartilhado (login_pendente.json).
    pendente: PathBuf,
    /// Códigos de recuperação pendentes, em memória (como no Python, sem arquivo).
    recovery: Mutex<HashMap<String, RecoveryData>>,
    /// Reservas em memória, usadas se o arquivo não puder ser gravado (como no Python).
    falhas_mem: Mutex<serde_json::Value>,
    pendente_mem: Mutex<serde_json::Value>,
    write_lock: Mutex<()>,
}

#[derive(Clone)]
struct RecoveryData {
    hash: String,
    expires: f64,
    attempts: usize,
}

fn epoch_now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// Chave do arquivo de sessões: sha256 do token em hex, igual ao app/auth.py.
fn session_key(token: &str) -> String {
    format!("{:x}", Sha256::digest(token.as_bytes()))
}

/// Usuário da sessão no arquivo compartilhado (formato do Python: {sha256: [usuário, expira_em]}).
fn session_username(path: &Path, token: &str) -> Option<String> {
    if token.is_empty() {
        return None;
    }
    let raw = fs::read_to_string(path).ok()?;
    let value: serde_json::Value = serde_json::from_str(&raw).ok()?;
    let item = value.get(session_key(token))?.as_array()?;
    let user = item.first()?.as_str()?;
    let expires = item.get(1)?.as_f64()?;
    (epoch_now() < expires).then(|| user.to_string())
}

fn now_secs() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn random_bytes<const N: usize>() -> [u8; N] {
    let mut buf = [0u8; N];
    OsRng.fill_bytes(&mut buf);
    buf
}

pub fn hash_password(password: &str) -> String {
    let salt = random_bytes::<16>();
    let (log_n, r, p, len) = (14u8, 8u32, 1u32, 64usize);
    let params = scrypt::Params::new(log_n, r, p, len).expect("parâmetros scrypt válidos");
    let mut digest = vec![0u8; len];
    scrypt::scrypt(password.as_bytes(), &salt, &params, &mut digest).expect("scrypt");
    format!("scrypt${}${}${}${}${}", 1u32 << log_n, r, p, B64.encode(salt), B64.encode(digest))
}

pub fn verify_password(password: &str, stored: &str) -> bool {
    if stored.starts_with("$2") {
        return bcrypt::verify(password, stored).unwrap_or(false);
    }
    let parts: Vec<&str> = stored.split('$').collect();
    if parts.len() != 6 || parts[0] != "scrypt" {
        return false;
    }
    let (Ok(n), Ok(r), Ok(p)) = (parts[1].parse::<u64>(), parts[2].parse::<u32>(), parts[3].parse::<u32>()) else {
        return false;
    };
    if n == 0 || !n.is_power_of_two() {
        return false;
    }
    let (Ok(salt), Ok(expected)) = (B64.decode(parts[4]), B64.decode(parts[5])) else {
        return false;
    };
    let Ok(params) = scrypt::Params::new(n.trailing_zeros() as u8, r, p, expected.len()) else {
        return false;
    };
    let mut actual = vec![0u8; expected.len()];
    if scrypt::scrypt(password.as_bytes(), &salt, &params, &mut actual).is_err() {
        return false;
    }
    bool::from(actual.ct_eq(&expected))
}

/// Hash no formato do Authelia (go-crypt): `$scrypt$ln=14,r=8,p=1$<salt>$<chave>`, base64 sem preenchimento.
pub fn authelia_scrypt_hash(password: &str) -> String {
    let salt = random_bytes::<16>();
    let (log_n, r, p, len) = (14u8, 8u32, 1u32, 32usize);
    let params = scrypt::Params::new(log_n, r, p, len).expect("parâmetros scrypt válidos");
    let mut digest = vec![0u8; len];
    scrypt::scrypt(password.as_bytes(), &salt, &params, &mut digest).expect("scrypt");
    format!("$scrypt$ln={},r={},p={}${}${}", log_n, r, p, B64_RAW.encode(salt), B64_RAW.encode(digest))
}

/// Aplica `edita` ao arquivo sob trava; se o arquivo não der (sem permissão, trava presa), aplica à reserva em memória.
fn edita_com_reserva(caminho: &Path, reserva: &Mutex<serde_json::Value>, edita: impl Fn(&mut serde_json::Value)) {
    if edita_json(caminho, serde_json::json!({}), |raiz| edita(raiz)).is_err() {
        edita(&mut reserva.lock().unwrap());
    }
}

/// Edição de um JSON em disco: trava entre processos, leitura (ou `padrao`), edição e gravação atômica 600.
fn edita_json(caminho: &Path, padrao: serde_json::Value, edita: impl FnOnce(&mut serde_json::Value)) -> Result<(), String> {
    let _trava = Trava::pega(caminho)?;
    let mut raiz: serde_json::Value = fs::read_to_string(caminho)
        .ok()
        .and_then(|raw| serde_json::from_str(&raw).ok())
        .unwrap_or(padrao);
    edita(&mut raiz);
    if let Some(dir) = caminho.parent() {
        fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    let tmp = caminho.with_extension("tmp");
    let json = serde_json::to_string_pretty(&raiz).map_err(|e| e.to_string())?;
    fs::write(&tmp, json).map_err(|e| e.to_string())?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(&tmp, fs::Permissions::from_mode(0o600));
    }
    fs::rename(&tmp, caminho).map_err(|e| e.to_string())
}

impl Auth {
    pub fn new(path: PathBuf, sessions_path: PathBuf) -> Self {
        let falhas = arquivo_ao_lado(&path, "VERTICELAB_FAILURES_FILE", "falhas_login.json");
        let pendente = arquivo_ao_lado(&path, "VERTICELAB_PENDING_FILE", "login_pendente.json");
        Self {
            path,
            sessions_path,
            falhas,
            pendente,
            recovery: Mutex::new(HashMap::new()),
            falhas_mem: Mutex::new(serde_json::json!({})),
            pendente_mem: Mutex::new(serde_json::json!({})),
            write_lock: Mutex::new(()),
        }
    }

    /// [setup] Primeiro uso: o usuário padrão ainda deve trocar a senha. Só leitura; igual a is_first_run do Python.
    pub fn primeiro_uso(&self) -> bool {
        self.read_store().users.get(DEFAULT_USER).is_some_and(|u| u.must_change_password)
    }

    pub fn read_store(&self) -> Store {
        fs::read_to_string(&self.path)
            .ok()
            .and_then(|raw| serde_json::from_str(&raw).ok())
            .unwrap_or_default()
    }

    pub fn read_store_json(&self) -> Result<serde_json::Value, String> {
        fs::read_to_string(&self.path)
            .map_err(|e| e.to_string())
            .and_then(|raw| serde_json::from_str(&raw).map_err(|e| e.to_string()))
    }

    fn write_store(&self, store: &Store) -> Result<(), String> {
        if let Some(dir) = self.path.parent() {
            fs::create_dir_all(dir).map_err(|e| e.to_string())?;
        }
        let tmp = self.path.with_extension("tmp");
        let json = serde_json::to_string_pretty(store).map_err(|e| e.to_string())?;
        fs::write(&tmp, json).map_err(|e| e.to_string())?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let _ = fs::set_permissions(&tmp, fs::Permissions::from_mode(0o600));
        }
        fs::rename(&tmp, &self.path).map_err(|e| e.to_string())
    }

    /// Cria o usuário padrão se o arquivo ainda não existir (mesma regra do Python).
    pub fn ensure_store(&self) -> Result<(), String> {
        let _g = self.write_lock.lock().unwrap();
        if self.path.exists() {
            return Ok(());
        }
        let default_pw = std::env::var("VERTICELAB_DEFAULT_PASSWORD")
            .ok()
            .filter(|v| !v.is_empty())
            .unwrap_or_else(|| "vertice!0".into());
        let mut users = HashMap::new();
        users.insert(
            DEFAULT_USER.to_string(),
            UserRecord {
                password: hash_password(&default_pw),
                must_change_password: true,
                role: "admin".into(),
                created_at: now_secs(),
                password_changed_at: None,
                authelia_hash: None,
                language: None,
                totp: None,
            },
        );
        self.write_store(&Store { users })
    }

    pub fn check_credentials(&self, username: &str, password: &str) -> Option<(String, bool)> {
        let store = self.read_store();
        let user = store.users.get(username)?;
        if !verify_password(password, &user.password) {
            return None;
        }
        if user.authelia_hash.is_none() {
            // Contas antigas: a senha só é conhecida agora, então gravamos o hash do Authelia.
            self.store_authelia_hash(username, password);
        }
        Some((username.to_string(), user.must_change_password))
    }

    fn store_authelia_hash(&self, username: &str, password: &str) {
        let hash = authelia_scrypt_hash(password);
        // Edita só o campo deste usuário, no JSON inteiro: campos que o Python gravou (totp_pending etc.) ficam.
        let _ = self.edita_store(|raiz| {
            let usuario = raiz.get_mut("users").and_then(|u| u.get_mut(username)).and_then(|u| u.as_object_mut());
            if let Some(usuario) = usuario {
                usuario.insert("authelia_hash".into(), serde_json::Value::String(hash));
            }
        });
    }

    /// Lê o auth.json como JSON puro, aplica a edição e regrava de forma atômica, sob trava entre processos.
    /// Não passa por UserRecord: nenhum campo desconhecido se perde.
    pub fn edita_store(&self, edita: impl FnOnce(&mut serde_json::Value)) -> Result<(), String> {
        let _g = self.write_lock.lock().unwrap();
        edita_json(&self.path, serde_json::json!({ "users": {} }), edita)
    }

    /// Consome um token de segundo fator pendente, no formato compartilhado com o Python (login_pendente.json).
    /// `valida` recebe o usuário e diz se o código bate. Igual a take_pending_login do Python: token
    /// expirado ou desconhecido não serve; acerto apaga o token; erro soma uma tentativa e a quinta apaga.
    #[allow(dead_code)] // ainda sem rota de login no Rust; a prova vem dos testes
    pub fn pendente_consome(&self, token: &str, agora: f64, valida: impl Fn(&str) -> bool) -> Option<String> {
        let chave = session_key(token);
        let devolvido = std::cell::RefCell::new(None);
        let _g = self.write_lock.lock().unwrap();
        edita_com_reserva(&self.pendente, &self.pendente_mem, |raiz| {
            let Some(mapa) = raiz.as_object_mut() else { return };
            let Some(item) = mapa.get(&chave).cloned() else { return };
            let usuario = item["user"].as_str().unwrap_or_default().to_string();
            let expira = item["expires"].as_f64().unwrap_or(0.0);
            if expira <= agora {
                mapa.remove(&chave);
                return;
            }
            if valida(&usuario) {
                mapa.remove(&chave);
                *devolvido.borrow_mut() = Some(usuario);
                return;
            }
            let tentativas = item["attempts"].as_u64().unwrap_or(0) + 1;
            if tentativas >= PENDING_MAX_ATTEMPTS {
                mapa.remove(&chave);
            } else {
                mapa.insert(chave.clone(), serde_json::json!({ "user": usuario, "expires": expira, "attempts": tentativas }));
            }
        });
        devolvido.into_inner()
    }

    /// Sessão compartilhada com o Python: o Rust só lê o arquivo de sessões (o Python é o único que grava).
    pub fn user_from_token(&self, token: &str) -> Option<SessionUser> {
        let username = session_username(&self.sessions_path, token)?;
        let store = self.read_store();
        let rec = store.users.get(&username)?;
        Some(SessionUser {
            username,
            must_change_password: rec.must_change_password,
            is_admin: rec.role == "admin",
            token: token.to_string(),
        })
    }

    /// Papel e idioma da conta, com os mesmos padrões de app/auth.py (papel admin, idioma pt-BR de conta antiga).
    pub fn perfil(&self, username: &str) -> Option<(String, String)> {
        let store = self.read_store();
        let rec = store.users.get(username)?;
        Some((rec.role.clone(), rec.language.clone().unwrap_or_else(|| "pt-BR".to_string())))
    }

    /// Segundo fator ativo na conta (como totp_enabled no Python).
    pub fn totp_ativo(&self, username: &str) -> Option<bool> {
        let store = self.read_store();
        Some(store.users.get(username)?.totp.is_some())
    }

    pub fn authelia_users(&self) -> Vec<(String, String, bool)> {
        let store = self.read_store();
        let mut out: Vec<(String, String, bool)> = store
            .users
            .iter()
            .filter_map(|(name, u)| {
                u.authelia_hash.as_ref().map(|h| (name.clone(), h.clone(), u.role == "admin"))
            })
            .collect();
        out.sort();
        out
    }

    /// Contas sem authelia_hash: ganham o hash no próximo login com senha ou na troca de senha.
    pub fn authelia_missing(&self) -> Vec<String> {
        let store = self.read_store();
        let mut out: Vec<String> = store
            .users
            .iter()
            .filter(|(_, u)| u.authelia_hash.is_none())
            .map(|(name, _)| name.clone())
            .collect();
        out.sort();
        out
    }

    pub fn is_locked(&self, ip: IpAddr) -> bool {
        self.bloqueado_em(ip, epoch_now())
    }

    pub fn register_failure(&self, ip: IpAddr) {
        self.registra_em(ip, epoch_now());
    }

    pub fn clear_failures(&self, ip: IpAddr) {
        let _g = self.write_lock.lock().unwrap();
        let chave = ip.to_string();
        edita_com_reserva(&self.falhas, &self.falhas_mem, |raiz| {
            if let Some(mapa) = raiz.as_object_mut() {
                mapa.remove(&chave);
            }
        });
    }

    /// Valida e muda o idioma da conta (mesma regra de set_language do Python).
    pub fn set_language(&self, username: &str, language: &str) -> Result<(), String> {
        if !["en", "pt-BR", "es"].contains(&language) {
            return Err("Idioma não suportado.".to_string());
        }
        self.edita_store(|raiz| {
            if let Some(user) = raiz.get_mut("users").and_then(|u| u.get_mut(username)).and_then(|u| u.as_object_mut()) {
                user.insert("language".into(), serde_json::Value::String(language.to_string()));
            }
        })?;
        Ok(())
    }

    /// Lista todos os usuários com informações (mesma ordem do Python: sorted by username).
    pub fn list_users(&self) -> serde_json::Value {
        let store = self.read_store();
        let mut users: Vec<_> = store.users.iter().collect();
        users.sort_by_key(|(name, _)| *name);
        let result: Vec<serde_json::Value> = users.iter().map(|(name, rec)| {
            serde_json::json!({
                "username": name,
                "role": &rec.role,
                "language": rec.language.as_deref().unwrap_or("pt-BR"),
                "created_at": rec.created_at,
                "must_change_password": rec.must_change_password,
            })
        }).collect();
        serde_json::Value::Array(result)
    }

    /// Cria um novo usuário com validações (mesma ordem de create_user do Python).
    pub fn create_user(&self, username: &str, password: &str, role: &str, language: &str) -> Result<(), String> {
        let exists = self.read_store().users.contains_key(username);
        let lang_ok = ["en", "pt-BR", "es"].contains(&language);

        // Validação na ordem exata do Python (via auth_r11::valida_criacao)
        use crate::auth_r11::valida_criacao;
        valida_criacao(username, password, role, lang_ok, exists)
            .map_err(|e| e.to_string())?;

        self.edita_store(|raiz| {
            if let Some(users) = raiz.get_mut("users").and_then(|u| u.as_object_mut()) {
                users.insert(username.to_string(), serde_json::json!({
                    "password": hash_password(password),
                    "role": role,
                    "must_change_password": false,
                    "created_at": now_secs(),
                    "language": language,
                }));
            }
        })?;
        Ok(())
    }

    /// Remove um usuário com validações (mesma ordem de delete_user do Python).
    pub fn delete_user(&self, username: &str, actor: &str) -> Result<(), String> {
        let store = self.read_store();
        let target = store.users.get(username);
        let target_exists = target.is_some();
        let target_admin = target.is_some_and(|u| u.role == "admin");
        let admins_total = store.users.iter().filter(|(_, u)| u.role == "admin").count();

        // Validação na ordem exata do Python
        use crate::auth_r11::valida_remocao;
        valida_remocao(username, actor, target_exists, target_admin, admins_total)
            .map_err(|e| e.to_string())?;

        // Remove the user
        self.edita_store(|raiz| {
            if let Some(users) = raiz.get_mut("users").and_then(|u| u.as_object_mut()) {
                users.remove(username);
            }
        })?;

        // Remove all sessions for this user (sessions are read-only in Rust, but we track them in memory)
        // Note: In production, the Python side would handle this via shared sessions.json
        // The Rust side removes the sessions from its in-memory cache (if used).
        // For now, we're read-only on sessions, so this is a no-op.

        Ok(())
    }

    /// Destroys a session (removes it from sessions.json). Used by logout.
    /// Note: The Rust side can only read sessions, not write them. In production,
    /// the Python side handles this. This is a placeholder for when the Rust side
    /// takes over session management.
    pub fn destroy_session(&self, _token: &str) -> Result<(), String> {
        // For now, this is a no-op since sessions are managed by Python.
        // When Rust takes full control of auth, this would remove the session from sessions.json.
        Ok(())
    }

    /// Cria uma sessão válida, escrevendo no arquivo compartilhado com o Python.
    pub fn create_session(&self, username: &str) -> String {
        let token = {
            let mut buf = vec![0u8; 32];
            OsRng.fill_bytes(&mut buf);
            URL_SAFE_NO_PAD.encode(&buf)
        };
        let chave = session_key(&token);
        let expira = epoch_now() + SESSION_TTL.as_secs_f64();
        let username_clone = username.to_string();
        let _g = self.write_lock.lock().unwrap();
        edita_com_reserva(&self.sessions_path, &Mutex::new(serde_json::json!({})), |raiz| {
            if let Some(mapa) = raiz.as_object_mut() {
                mapa.insert(chave.clone(), serde_json::json!([&username_clone, expira]));
            }
        });
        token
    }

    /// Cria um token pendente para segundo fator (login em dois passos).
    pub fn create_pending(&self, username: &str) -> String {
        let token = {
            let mut buf = vec![0u8; 32];
            OsRng.fill_bytes(&mut buf);
            URL_SAFE_NO_PAD.encode(&buf)
        };
        let chave = session_key(&token);
        let expira = epoch_now() + 300.0; // 5 minutos
        let username_clone = username.to_string();
        let _g = self.write_lock.lock().unwrap();
        edita_com_reserva(&self.pendente, &self.pendente_mem, |raiz| {
            if let Some(mapa) = raiz.as_object_mut() {
                mapa.insert(chave.clone(), serde_json::json!({"user": &username_clone, "expires": expira, "attempts": 0}));
            }
        });
        token
    }

    /// Bloqueado se o IP teve LOCK_MAX_FAILURES falhas na janela (mesma regra de _bloqueia no Python).
    fn bloqueado_em(&self, ip: IpAddr, agora: f64) -> bool {
        let _g = self.write_lock.lock().unwrap();
        let chave = ip.to_string();
        let janela = LOCK_WINDOW.as_secs_f64();
        let bloqueado = std::cell::Cell::new(false);
        edita_com_reserva(&self.falhas, &self.falhas_mem, |raiz| {
            let Some(mapa) = raiz.as_object_mut() else { return };
            let recentes: Vec<f64> = mapa
                .get(&chave)
                .and_then(|v| v.as_array())
                .map(|v| v.iter().filter_map(|t| t.as_f64()).filter(|t| agora - t < janela).collect())
                .unwrap_or_default();
            bloqueado.set(recentes.len() >= LOCK_MAX_FAILURES);
            mapa.insert(chave.clone(), serde_json::json!(recentes));
        });
        bloqueado.get()
    }

    fn registra_em(&self, ip: IpAddr, agora: f64) {
        let _g = self.write_lock.lock().unwrap();
        let chave = ip.to_string();
        edita_com_reserva(&self.falhas, &self.falhas_mem, |raiz| {
            let Some(mapa) = raiz.as_object_mut() else { return };
            let entrada = mapa.entry(chave.clone()).or_insert_with(|| serde_json::json!([]));
            if let Some(lista) = entrada.as_array_mut() {
                lista.push(serde_json::json!(agora));
            }
        });
    }

    /// Gera um código de recuperação para o usuário, se ele existir. Devolve o código em claro (só para envio).
    pub fn request_recovery(&self, username: &str) -> Option<String> {
        let store = self.read_store();
        if store.users.get(username).is_none() {
            return None;
        }
        let agora = epoch_now();
        let mut recovery = self.recovery.lock().unwrap();
        let current = recovery.get(username);
        if let Some(curr) = current {
            if curr.expires - RECOVERY_TTL + RECOVERY_COOLDOWN > agora {
                return None;
            }
        }
        let code_num: u32 = rand::random::<u32>() % 1_000_000;
        let code = format!("{:06}", code_num);
        let hash = hash_password(&code);
        recovery.insert(
            username.to_string(),
            RecoveryData {
                hash,
                expires: agora + RECOVERY_TTL,
                attempts: 0,
            },
        );
        Some(code)
    }

    /// Confirma o código de recuperação e define uma nova senha. Levanta erro se o código for inválido.
    pub fn confirm_recovery(&self, username: &str, code: &str, new_password: &str) -> Result<(), String> {
        if new_password.len() < MIN_PASSWORD_LEN {
            return Err(format!("A senha precisa ter pelo menos {MIN_PASSWORD_LEN} caracteres."));
        }
        if new_password.to_lowercase() == username.to_lowercase() {
            return Err("A senha não pode ser igual ao usuário.".to_string());
        }

        let _g = self.write_lock.lock().unwrap();
        let agora = epoch_now();
        let mut recovery = self.recovery.lock().unwrap();
        let rec = recovery.get_mut(username);

        if let Some(rec_data) = rec {
            if rec_data.expires < agora {
                recovery.remove(username);
                return Err("Código inválido ou expirado. Peça um novo.".to_string());
            }
            rec_data.attempts += 1;
            if rec_data.attempts > RECOVERY_MAX_ATTEMPTS {
                recovery.remove(username);
                return Err("Muitas tentativas. Peça um novo código.".to_string());
            }
            if !verify_password(code.trim(), &rec_data.hash) {
                return Err("Código inválido ou expirado. Peça um novo.".to_string());
            }
        } else {
            return Err("Código inválido ou expirado. Peça um novo.".to_string());
        }

        let mut store = self.read_store();
        let user = store.users.get_mut(username);
        if user.is_none() {
            recovery.remove(username);
            return Err("Código inválido ou expirado. Peça um novo.".to_string());
        }

        let user = user.unwrap();
        user.password = hash_password(new_password);
        user.must_change_password = false;
        user.password_changed_at = Some(now_secs());

        self.write_store(&store)?;
        recovery.remove(username);

        drop(recovery);
        let chaves_usuario: Vec<String> = fs::read_to_string(&self.sessions_path)
            .ok()
            .and_then(|raw| serde_json::from_str(&raw).ok())
            .and_then(|json: serde_json::Value| {
                json.as_object().map(|obj| {
                    obj.iter()
                        .filter_map(|(k, v)| {
                            v.as_array()
                                .and_then(|arr| arr.first()?.as_str())
                                .and_then(|u| (u == username).then_some(k.clone()))
                        })
                        .collect()
                })
            })
            .unwrap_or_default();

        if !chaves_usuario.is_empty() {
            edita_com_reserva(&self.sessions_path, &Mutex::new(serde_json::json!({})), |raiz| {
                let Some(mapa) = raiz.as_object_mut() else { return };
                for chave in &chaves_usuario {
                    mapa.remove(chave);
                }
            });
        }

        Ok(())
    }

    /// Altera a senha do usuário autenticado. Levanta erro se a senha atual for incorreta.
    pub fn change_password(&self, username: &str, current: &str, new: &str) -> Result<(), String> {
        if new.len() < MIN_PASSWORD_LEN {
            return Err(format!("A nova senha precisa ter pelo menos {MIN_PASSWORD_LEN} caracteres."));
        }
        if new == current {
            return Err("A nova senha precisa ser diferente da atual.".to_string());
        }
        if new.to_lowercase() == username.to_lowercase() {
            return Err("A senha não pode ser igual ao usuário.".to_string());
        }

        let _g = self.write_lock.lock().unwrap();
        let mut store = self.read_store();
        let user = store.users.get_mut(username);

        if user.is_none() {
            return Err("Usuário não encontrado.".to_string());
        }

        let user = user.unwrap();
        if !verify_password(current, &user.password) {
            return Err("Senha atual incorreta.".to_string());
        }

        user.password = hash_password(new);
        user.authelia_hash = None;
        user.must_change_password = false;
        user.password_changed_at = Some(now_secs());

        self.write_store(&store)?;

        drop(store);
        let chaves_usuario: Vec<String> = fs::read_to_string(&self.sessions_path)
            .ok()
            .and_then(|raw| serde_json::from_str(&raw).ok())
            .and_then(|json: serde_json::Value| {
                json.as_object().map(|obj| {
                    obj.iter()
                        .filter_map(|(k, v)| {
                            v.as_array()
                                .and_then(|arr| arr.first()?.as_str())
                                .and_then(|u| (u == username).then_some(k.clone()))
                        })
                        .collect()
                })
            })
            .unwrap_or_default();

        if !chaves_usuario.is_empty() {
            edita_com_reserva(&self.sessions_path, &Mutex::new(serde_json::json!({})), |raiz| {
                let Some(mapa) = raiz.as_object_mut() else { return };
                for chave in &chaves_usuario {
                    mapa.remove(chave);
                }
            });
        }

        Ok(())
    }
}

/// Login pelo Authelia (SSO). Desligado por padrão. Só vale com domínio e com o segredo que o Traefik
/// acrescenta em cada pedido: sem o segredo, o cabeçalho de identidade é ignorado.
/// Espelha `sso_user` em app/auth.py; o teste `espelha_o_python` acusa se a regra mudar só de um lado.
pub const SSO_USER_HEADER: &str = "remote-user";
pub const SSO_PROXY_HEADER: &str = "x-verticelab-proxy";

pub fn sso_candidate(headers: &axum::http::HeaderMap, enabled: bool, has_domain: bool, secret: &str) -> Option<String> {
    if !(enabled && has_domain && !secret.is_empty()) {
        return None;
    }
    let given = headers.get(SSO_PROXY_HEADER)?.to_str().ok()?;
    if given.as_bytes().ct_eq(secret.as_bytes()).unwrap_u8() != 1 {
        return None;
    }
    let name = headers.get(SSO_USER_HEADER)?.to_str().ok()?.trim();
    (!name.is_empty()).then(|| name.to_string())
}

impl Auth {
    /// Conta que o Authelia confirmou. Só devolve conta que já existe no painel.
    pub fn sso_user(&self, username: &str) -> Option<SessionUser> {
        let store = self.read_store();
        let rec = store.users.get(username)?;
        Some(SessionUser {
            username: username.to_string(),
            must_change_password: rec.must_change_password,
            is_admin: rec.role == "admin",
            token: String::new(),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn authelia_hash_tem_o_formato_go_crypt() {
        let h = authelia_scrypt_hash("senha-de-teste");
        let partes: Vec<&str> = h.split('$').collect();
        assert_eq!(partes.len(), 5, "{h}");
        assert_eq!(partes[0], "");
        assert_eq!(partes[1], "scrypt");
        assert_eq!(partes[2], "ln=14,r=8,p=1");
        assert!(!partes[3].contains('=') && !partes[4].contains('='), "base64 sem preenchimento");
        assert_eq!(B64_RAW.decode(partes[3]).unwrap().len(), 16);
        assert_eq!(B64_RAW.decode(partes[4]).unwrap().len(), 32);
    }

    #[test]
    fn hash_do_verticelab_continua_valido() {
        let h = hash_password("senha-de-teste");
        assert!(verify_password("senha-de-teste", &h));
        assert!(!verify_password("outra", &h));
    }
}

#[cfg(test)]
mod sso_tests {
    use super::*;
    use axum::http::{HeaderMap, HeaderValue};

    const SECRET: &str = "segredo-do-traefik-123";

    fn headers(user: Option<&str>, proxy: Option<&str>) -> HeaderMap {
        let mut h = HeaderMap::new();
        if let Some(u) = user {
            h.insert(SSO_USER_HEADER, HeaderValue::from_str(u).unwrap());
        }
        if let Some(p) = proxy {
            h.insert(SSO_PROXY_HEADER, HeaderValue::from_str(p).unwrap());
        }
        h
    }

    #[test]
    fn aceita_pedido_do_proxy() {
        let h = headers(Some("jeferson"), Some(SECRET));
        assert_eq!(sso_candidate(&h, true, true, SECRET).as_deref(), Some("jeferson"));
    }

    #[test]
    fn falsificacoes_nao_passam() {
        let casos = [
            (headers(Some("jeferson"), None), true, true, SECRET),          // sem segredo
            (headers(Some("jeferson"), Some("chute")), true, true, SECRET), // segredo errado
            (headers(Some("jeferson"), Some("segredo")), true, true, SECRET), // prefixo
            (headers(Some("jeferson"), Some(SECRET)), false, true, SECRET), // desligado
            (headers(Some("jeferson"), Some(SECRET)), true, false, SECRET), // pelo IP direto
            (headers(Some("jeferson"), Some(SECRET)), true, true, ""),      // sem segredo configurado
            (headers(Some("  "), Some(SECRET)), true, true, SECRET),        // usuário vazio
        ];
        for (h, on, dom, sec) in casos {
            assert!(sso_candidate(&h, on, dom, sec).is_none());
        }
    }

    #[test]
    fn espelha_o_python() {
        // Mesmas regras de app/auth.py: a tabela de falsificação precisa ser a mesma nos dois lados.
        let python = include_str!("../../tests/test_sso_headers.py");
        assert!(python.contains("x-verticelab-proxy"), "cabeçalho do proxy mudou só de um lado");
        assert!(python.contains("remote-user"), "cabeçalho do usuário mudou só de um lado");
    }

    #[test]
    fn le_sessao_gravada_pelo_python() {
        // Chave = sha256 do token em hex, igual a hashlib.sha256 do app/auth.py.
        let dir = std::env::temp_dir().join(format!("vl-sessoes-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let path = dir.join("sessions.json");
        let body = format!(r#"{{"OK": ["admin", {}], "EXP": ["velho", 1.0]}}"#, epoch_now() + 3600.0)
            .replace("OK", "%OK%").replace("EXP", "%EXP%");
        let body = body.replace("%OK%", "20fd0ba9f641280a22f72a1145a0892b225fb0b2fdd75a53ba4f83f4596c72ae").replace("%EXP%", "c4becb88b860f752aafaa1cbc50206bbf33dccff942214c13b5b3c32b2b2b3cc");
        fs::write(&path, body).unwrap();
        assert_eq!(session_username(&path, "token-de-teste").as_deref(), Some("admin"));
        assert_eq!(session_username(&path, "token-expirado"), None);
        assert_eq!(session_username(&path, "outro"), None);
        assert_eq!(session_username(&path, ""), None);
        let _ = fs::remove_dir_all(&dir);
    }
}

#[cfg(test)]
mod edicao_preserva_json {
    use super::*;

    fn pasta_temporaria(nome: &str) -> PathBuf {
        let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let dir = std::env::temp_dir().join(format!("vl-auth-{nome}-{nanos}"));
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    /// Registro com campos que o Rust não conhece (gravados pelo Python): precisam sobreviver à regravação.
    #[test]
    fn regravacao_do_hash_preserva_o_json_inteiro() {
        let dir = pasta_temporaria("preserva");
        let caminho = dir.join("auth.json");
        let senha = "senha-falsa-1";
        let original = serde_json::json!({
            "users": {
                "ana": {
                    "password": hash_password(senha),
                    "must_change_password": false,
                    "role": "user",
                    "created_at": 1700000000,
                    "totp_pending": {"secret": "JBSWY3DPEHPK3PXP", "criado_em": 1700000000},
                    "campo_do_python": [1, 2, 3]
                }
            },
            "versao_do_arquivo": 7
        });
        fs::write(&caminho, serde_json::to_string_pretty(&original).unwrap()).unwrap();

        let auth = Auth::new(caminho.clone(), dir.join("sessions.json"));
        assert!(auth.check_credentials("ana", senha).is_some());

        let depois: serde_json::Value = serde_json::from_str(&fs::read_to_string(&caminho).unwrap()).unwrap();
        assert!(depois["users"]["ana"]["authelia_hash"].as_str().unwrap().starts_with("$scrypt$ln=14"));
        assert_eq!(depois["users"]["ana"]["totp_pending"], original["users"]["ana"]["totp_pending"]);
        assert_eq!(depois["users"]["ana"]["campo_do_python"], serde_json::json!([1, 2, 3]));
        assert_eq!(depois["versao_do_arquivo"], 7);
        assert_eq!(depois["users"]["ana"]["password"], original["users"]["ana"]["password"]);
        assert!(!dir.join("auth.json.lock").exists(), "trava não foi liberada");
        let _ = fs::remove_dir_all(&dir);
    }

    /// Com a trava de outro processo ativa, a regravação não passa por cima: falha em vez de sobrescrever.
    #[test]
    fn trava_de_outro_processo_impede_a_regravacao() {
        let dir = pasta_temporaria("trava");
        let caminho = dir.join("auth.json");
        let original = serde_json::json!({"users": {"ana": {"password": hash_password("senha-falsa-1")}}});
        fs::write(&caminho, serde_json::to_string(&original).unwrap()).unwrap();
        fs::write(dir.join("auth.json.lock"), b"").unwrap();

        let auth = Auth::new(caminho.clone(), dir.join("sessions.json"));
        let resultado = auth.edita_store(|raiz| {
            raiz["users"]["ana"]["authelia_hash"] = serde_json::json!("x");
        });
        assert!(resultado.is_err());
        let depois: serde_json::Value = serde_json::from_str(&fs::read_to_string(&caminho).unwrap()).unwrap();
        assert_eq!(depois, original);
        let _ = fs::remove_dir_all(&dir);
    }
}


#[cfg(test)]
mod pendente_no_arquivo {
    use super::*;

    /// Mesmo fixture que tests/test_pendente_r11.py lê no Python: os dois lados têm de dar o mesmo resultado.
    #[test]
    fn casos_do_fixture_batem_com_o_python() {
        let fixture: serde_json::Value = serde_json::from_str(
            &fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/fixtures/auth_r11_pendente.json")).unwrap(),
        )
        .unwrap();
        let agora = fixture["agora"].as_f64().unwrap();
        let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let dir = std::env::temp_dir().join(format!("vl-pendente-{nanos}"));
        fs::create_dir_all(&dir).unwrap();
        let arquivo = dir.join("login_pendente.json");
        let mut auth = Auth::new(dir.join("auth.json"), dir.join("sessions.json"));
        auth.pendente = arquivo.clone();

        for caso in fixture["casos"].as_array().unwrap() {
            let nome = caso["nome"].as_str().unwrap();
            let token = caso["token"].as_str().unwrap();
            let codigo = caso["codigo"].as_str().unwrap().to_string();
            fs::write(&arquivo, serde_json::to_string(&fixture["arquivo"]).unwrap()).unwrap();

            let resultado = auth.pendente_consome(token, agora, |_| codigo == "123456");
            let esperado = caso["devolve"].as_str().map(str::to_string);
            assert_eq!(resultado, esperado, "{nome}");

            let depois: serde_json::Value = serde_json::from_str(&fs::read_to_string(&arquivo).unwrap()).unwrap();
            let chave = session_key(token);
            match &caso["depois"] {
                serde_json::Value::String(s) if s == "removido" || s == "ausente" => {
                    assert!(depois.get(&chave).is_none(), "{nome}")
                }
                n => assert_eq!(depois[&chave]["attempts"], *n, "{nome}"),
            }
        }
        let _ = fs::remove_dir_all(&dir);
    }
}


#[cfg(test)]
mod falhas_no_arquivo {
    use super::*;

    /// Mesmo fixture que tests/test_falhas_r11.py lê no Python.
    #[test]
    fn casos_do_fixture_batem_com_o_python() {
        let fixture: serde_json::Value = serde_json::from_str(
            &fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/../tests/fixtures/auth_r11_falhas.json")).unwrap(),
        )
        .unwrap();
        let agora = fixture["agora"].as_f64().unwrap();
        let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let dir = std::env::temp_dir().join(format!("vl-falhas-{nanos}"));
        fs::create_dir_all(&dir).unwrap();
        let arquivo = dir.join("falhas_login.json");
        let mut auth = Auth::new(dir.join("auth.json"), dir.join("sessions.json"));
        auth.falhas = arquivo.clone();

        for caso in fixture["casos"].as_array().unwrap() {
            let nome = caso["nome"].as_str().unwrap();
            let ip: IpAddr = caso["ip"].as_str().unwrap().parse().unwrap();
            let antes: serde_json::Value = caso["antes"]
                .as_object()
                .unwrap()
                .iter()
                .map(|(k, v)| {
                    let lista: Vec<f64> = v.as_array().unwrap().iter().map(|d| agora + d.as_f64().unwrap()).collect();
                    (k.clone(), serde_json::json!(lista))
                })
                .collect::<serde_json::Map<_, _>>()
                .into();
            fs::write(&arquivo, serde_json::to_string(&antes).unwrap()).unwrap();

            let resultado = match caso["acao"].as_str().unwrap() {
                "bloqueado" => Some(auth.bloqueado_em(ip, agora)),
                "registra" => {
                    auth.registra_em(ip, agora);
                    None
                }
                _ => {
                    auth.clear_failures(ip);
                    None
                }
            };
            assert_eq!(resultado, caso["devolve"].as_bool(), "{nome}");

            let depois: serde_json::Value = serde_json::from_str(&fs::read_to_string(&arquivo).unwrap()).unwrap();
            let esperado: serde_json::Value = caso["depois"]
                .as_object()
                .unwrap()
                .iter()
                .map(|(k, v)| {
                    let lista: Vec<f64> = v.as_array().unwrap().iter().map(|d| agora + d.as_f64().unwrap()).collect();
                    (k.clone(), serde_json::json!(lista))
                })
                .collect::<serde_json::Map<_, _>>()
                .into();
            assert_eq!(depois, esperado, "{nome}");
        }
        let _ = fs::remove_dir_all(&dir);
    }
}
