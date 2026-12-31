//! Atalhos do Início para endereços fora deste servidor. Valem para todos os usuários do painel.
//! Porta de app/api/inicio.py e app/shortcuts.py: mesmo arquivo shortcuts.json, mesmas regras e mesmos códigos de erro.
//! Não portado ainda: a linha no histórico de atividades (o Rust ainda não tem esse histórico).

use crate::{auth::SessionUser, err, AppState};
use axum::{
    extract::{Extension, Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::{fs, path::PathBuf, sync::Mutex};

const LIMIT: usize = 100;
static LOCK: Mutex<()> = Mutex::new(());

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Shortcut {
    pub id: String,
    pub name: String,
    pub url: String,
}

#[derive(Deserialize)]
pub struct ShortcutCreate {
    pub name: String,
    pub url: String,
}

pub fn file() -> PathBuf {
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    PathBuf::from(dir).join("shortcuts.json")
}

fn read_at(file: &std::path::Path) -> Result<Vec<Shortcut>, String> {
    match fs::read_to_string(file) {
        Ok(text) => serde_json::from_str(&text).map_err(|e| e.to_string()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(vec![]),
        Err(e) => Err(e.to_string()),
    }
}

fn write_at(file: &std::path::Path, items: &[Shortcut]) -> Result<(), String> {
    if let Some(dir) = file.parent() {
        fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    let tmp = file.with_extension("tmp");
    let text = serde_json::to_string(items).map_err(|e| e.to_string())?;
    fs::write(&tmp, text).map_err(|e| e.to_string())?;
    fs::rename(&tmp, file).map_err(|e| e.to_string())
}

/// Endereço http(s) com servidor. Outros esquemas, como javascript:, rodariam dentro do painel.
pub fn clean_url(raw: &str) -> Result<String, String> {
    let trimmed = raw.trim();
    let url = if trimmed.contains("://") { trimmed.to_string() } else { format!("http://{trimmed}") };
    let valid = match url::Url::parse(&url) {
        Ok(u) => {
            matches!(u.scheme(), "http" | "https")
                && u.host_str().is_some_and(|h| !h.is_empty())
                && u.port().map_or(true, |p| p > 0)
        }
        Err(_) => false,
    };
    let bad_char = url.chars().any(|c| c.is_whitespace() || "\"'<>\\".contains(c));
    if !valid || url.chars().count() > 500 || bad_char {
        return Err("Endereço inválido. Use algo como http://192.168.0.20:8080.".into());
    }
    Ok(url)
}

fn new_id() -> String {
    format!("{:012x}", rand::random::<u64>() >> 16)
}

/// Erro com o código HTTP que a API devolve: validação é 400, falha de disco é 500.
type Failure = (StatusCode, String);

fn add_at(file: &std::path::Path, name: &str, url: &str) -> Result<Shortcut, Failure> {
    let name = name.split_whitespace().collect::<Vec<_>>().join(" ");
    let size = name.chars().count();
    if !(1..=60).contains(&size) {
        return Err((StatusCode::BAD_REQUEST, "O nome precisa ter de 1 a 60 caracteres.".into()));
    }
    let url = clean_url(url).map_err(|m| (StatusCode::BAD_REQUEST, m))?;
    let item = Shortcut { id: new_id(), name, url };
    let _guard = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let mut items = read_at(file).map_err(|m| (StatusCode::INTERNAL_SERVER_ERROR, m))?;
    if items.len() >= LIMIT {
        return Err((StatusCode::BAD_REQUEST, format!("O limite é de {LIMIT} atalhos.")));
    }
    items.push(item.clone());
    write_at(file, &items).map_err(|m| (StatusCode::INTERNAL_SERVER_ERROR, m))?;
    Ok(item)
}

/// Remove e devolve o nome. Ok(None) quando o atalho não existe.
fn remove_at(file: &std::path::Path, id: &str) -> Result<Option<String>, String> {
    let _guard = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let items = read_at(file)?;
    let Some(found) = items.iter().find(|i| i.id == id).cloned() else {
        return Ok(None);
    };
    let kept: Vec<Shortcut> = items.into_iter().filter(|i| i.id != id).collect();
    write_at(file, &kept)?;
    Ok(Some(found.name))
}

/// Linha "atalho" do histórico de atividades, como app/api/inicio.py. Falha não derruba a ação.
fn registra_atividade(detalhe: &str) {
    if let Err(e) = crate::historico_atividade::registra(&data_dir(), "atalho", detalhe) {
        eprintln!("[historico] não gravou atalho: {e}");
    }
}

fn data_dir() -> PathBuf {
    PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()))
}

fn forbidden() -> Response {
    err(StatusCode::FORBIDDEN, "Só administradores alteram isto.")
}

pub async fn list() -> Response {
    match read_at(&file()) {
        Ok(items) => Json(json!({"shortcuts": items})).into_response(),
        Err(m) => err(StatusCode::INTERNAL_SERVER_ERROR, m),
    }
}

pub async fn create(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<ShortcutCreate>,
) -> Response {
    if !user.is_admin {
        return forbidden();
    }
    match add_at(&file(), &req.name, &req.url) {
        Ok(item) => {
            registra_atividade(&format!("{} criado por {}", item.name, user.username));
            Json(item).into_response()
        }
        Err((status, m)) => err(status, m),
    }
}

pub async fn delete(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Path(item_id): Path<String>,
) -> Response {
    if !user.is_admin {
        return forbidden();
    }
    match remove_at(&file(), &item_id) {
        Ok(Some(name)) => {
            registra_atividade(&format!("{name} removido por {}", user.username));
            Json(json!({"message": format!("Atalho {name} removido.")})).into_response()
        }
        Ok(None) => err(StatusCode::NOT_FOUND, "Este atalho já foi removido."),
        Err(m) => err(StatusCode::INTERNAL_SERVER_ERROR, m),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_file(tag: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("vl-atalhos-{}-{tag}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        dir.join("novo").join("shortcuts.json")
    }

    #[test]
    fn guarda_e_remove() {
        let file = temp_file("guarda");
        let item = add_at(&file, "  NAS  da sala ", "192.168.0.20:8080").unwrap();
        assert_eq!(read_at(&file).unwrap(), vec![Shortcut { id: item.id.clone(), name: "NAS da sala".into(), url: "http://192.168.0.20:8080".into() }]);
        assert_eq!(remove_at(&file, &item.id).unwrap(), Some("NAS da sala".into()));
        assert!(read_at(&file).unwrap().is_empty());
        assert_eq!(remove_at(&file, &item.id).unwrap(), None);
    }

    #[test]
    fn recusa_o_que_nao_e_endereco_web() {
        let file = temp_file("recusa");
        for url in ["", "javascript:alert(1)", "javascript://x/%0aalert(1)", "ftp://nas", "http://", "http://a b", "http://nas:porta", "http://a\"b"] {
            assert!(add_at(&file, "x", url).is_err(), "aceitou {url}");
        }
        assert!(add_at(&file, " ", "http://nas").is_err());
    }
}
