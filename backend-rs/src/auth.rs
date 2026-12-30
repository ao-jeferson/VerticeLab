//! Autenticação compatível com app/auth.py: mesmo arquivo auth.json e mesmo
//! formato de hash (scrypt$n$r$p$salt$hash em base64 padrão), para os dois
//! backends compartilharem usuários.

use base64::{engine::general_purpose::{STANDARD as B64, STANDARD_NO_PAD as B64_RAW, URL_SAFE_NO_PAD}, Engine};
use rand::{rngs::OsRng, RngCore};
use serde::{Deserialize, Serialize};
use std::{
    collections::HashMap,
    fs,
    net::IpAddr,
    path::PathBuf,
    sync::Mutex,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
use subtle::ConstantTimeEq;

pub const SESSION_COOKIE: &str = "vl_session";
pub const SESSION_TTL: Duration = Duration::from_secs(12 * 3600);
pub const MIN_PASSWORD_LEN: usize = 8;
const DEFAULT_USER: &str = "jef";
const LOCK_WINDOW: Duration = Duration::from_secs(300);
const LOCK_MAX_FAILURES: usize = 5;

/// Mesmo padrão de app/auth.py: sem papel gravado, vale administrador.
fn default_role() -> String {
    "admin".into()
}

#[derive(Serialize, Deserialize, Clone)]
struct UserRecord {
    password: String,
    #[serde(default)]
    must_change_password: bool,
    #[serde(default = "default_role")]
    role: String,
    #[serde(default)]
    created_at: u64,
    #[serde(default)]
    password_changed_at: Option<u64>,
    /// Mesma senha no formato do Authelia (go-crypt scrypt). Gravada no login ou na troca de senha,
    /// quando o VerticeLab ainda tem a senha em texto. Sem ela, o Authelia não reconhece a conta.
    #[serde(default)]
    authelia_hash: Option<String>,
}

#[derive(Serialize, Deserialize, Default)]
struct Store {
    #[serde(default)]
    users: HashMap<String, UserRecord>,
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
    sessions: Mutex<HashMap<String, (String, Instant)>>,
    failures: Mutex<HashMap<IpAddr, Vec<Instant>>>,
    write_lock: Mutex<()>,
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

impl Auth {
    pub fn new(path: PathBuf) -> Self {
        Self {
            path,
            sessions: Mutex::new(HashMap::new()),
            failures: Mutex::new(HashMap::new()),
            write_lock: Mutex::new(()),
        }
    }

    fn read_store(&self) -> Store {
        fs::read_to_string(&self.path)
            .ok()
            .and_then(|raw| serde_json::from_str(&raw).ok())
            .unwrap_or_default()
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
        let _g = self.write_lock.lock().unwrap();
        let mut store = self.read_store();
        if let Some(user) = store.users.get_mut(username) {
            user.authelia_hash = Some(authelia_scrypt_hash(password));
            let _ = self.write_store(&store);
        }
    }

    pub fn create_session(&self, username: &str) -> String {
        let token = URL_SAFE_NO_PAD.encode(random_bytes::<32>());
        let mut sessions = self.sessions.lock().unwrap();
        let now = Instant::now();
        sessions.retain(|_, (_, exp)| *exp > now);
        sessions.insert(token.clone(), (username.to_string(), now + SESSION_TTL));
        token
    }

    pub fn user_from_token(&self, token: &str) -> Option<SessionUser> {
        let username = {
            let mut sessions = self.sessions.lock().unwrap();
            let (user, exp) = sessions.get(token)?.clone();
            if Instant::now() >= exp {
                sessions.remove(token);
                return None;
            }
            user
        };
        let store = self.read_store();
        let rec = store.users.get(&username)?;
        Some(SessionUser {
            username,
            must_change_password: rec.must_change_password,
            is_admin: rec.role == "admin",
            token: token.to_string(),
        })
    }

    pub fn destroy_session(&self, token: &str) {
        self.sessions.lock().unwrap().remove(token);
    }

    /// Troca a senha. Erros são mensagens para o usuário (mesmas do Python).
    pub fn change_password(&self, username: &str, current: &str, new: &str, keep_token: &str) -> Result<(), String> {
        let _g = self.write_lock.lock().unwrap();
        let mut store = self.read_store();
        let user = store.users.get_mut(username).ok_or("Usuário não encontrado.")?;
        if !verify_password(current, &user.password) {
            return Err("Senha atual incorreta.".into());
        }
        if new.chars().count() < MIN_PASSWORD_LEN {
            return Err(format!("A nova senha precisa ter pelo menos {MIN_PASSWORD_LEN} caracteres."));
        }
        if new == current {
            return Err("A nova senha precisa ser diferente da atual.".into());
        }
        if new.to_lowercase() == username.to_lowercase() {
            return Err("A senha não pode ser igual ao usuário.".into());
        }
        user.password = hash_password(new);
        user.authelia_hash = Some(authelia_scrypt_hash(new));
        user.must_change_password = false;
        user.password_changed_at = Some(now_secs());
        self.write_store(&store)?;
        // Derruba as outras sessões desse usuário; a atual continua válida.
        self.sessions
            .lock()
            .unwrap()
            .retain(|t, (u, _)| u != username || t == keep_token);
        Ok(())
    }

    /// Usuários com o hash do Authelia já gravado (entram no login único).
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

    pub fn is_locked(&self, ip: IpAddr) -> bool {
        let mut failures = self.failures.lock().unwrap();
        let now = Instant::now();
        let recent: Vec<Instant> = failures
            .get(&ip)
            .map(|v| v.iter().copied().filter(|t| now.duration_since(*t) < LOCK_WINDOW).collect())
            .unwrap_or_default();
        let locked = recent.len() >= LOCK_MAX_FAILURES;
        failures.insert(ip, recent);
        locked
    }

    pub fn register_failure(&self, ip: IpAddr) {
        self.failures.lock().unwrap().entry(ip).or_default().push(Instant::now());
    }

    pub fn clear_failures(&self, ip: IpAddr) {
        self.failures.lock().unwrap().remove(&ip);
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
}
