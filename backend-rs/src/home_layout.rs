//! Layout do Início de cada conta (home-layout.json). Porta de app/home_layout.py: mesmas regras,
//! limites e mensagens. Quem grava o arquivo é só a rota PUT /api/home-layout (nenhuma remoção de conta
//! mexe nele), então a troca de escritor é de uma rota só.

use crate::{auth::SessionUser, err, AppState};
use axum::{
    extract::{Extension, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use std::{fs, path::{Path, PathBuf}, sync::Mutex};

pub const MAX_GROUPS: usize = 20;
pub const MAX_APPS: usize = 300;
pub const MAX_NAME: usize = 40;
static LOCK: Mutex<()> = Mutex::new(());

#[derive(Deserialize)]
pub struct GroupIn {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub keys: Vec<String>,
}

#[derive(Deserialize)]
pub struct SaveIn {
    #[serde(default)]
    pub order: Vec<String>,
    #[serde(default)]
    pub groups: Vec<GroupIn>,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct GroupOut {
    pub id: String,
    pub name: String,
    pub keys: Vec<String>,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Layout {
    pub order: Vec<String>,
    pub groups: Vec<GroupOut>,
}

pub fn file() -> PathBuf {
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    PathBuf::from(dir).join("home-layout.json")
}

fn read_all(file: &Path) -> Result<Map<String, Value>, String> {
    match fs::read_to_string(file) {
        Ok(text) => serde_json::from_str(&text).map_err(|e| e.to_string()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(Map::new()),
        Err(e) => Err(e.to_string()),
    }
}

fn write_all(file: &Path, data: &Map<String, Value>) -> Result<(), String> {
    if let Some(dir) = file.parent() {
        fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    let tmp = file.with_extension("tmp");
    fs::write(&tmp, serde_json::to_string(data).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
    fs::rename(&tmp, file).map_err(|e| e.to_string())
}

fn key(value: &str) -> Result<String, String> {
    if value.is_empty() || value.chars().count() > 200 {
        return Err("App inválido no layout.".into());
    }
    Ok(value.to_string())
}

fn is_id(value: &str) -> bool {
    (6..=32).contains(&value.len()) && value.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit())
}

/// Valida o layout enviado: um app não pode estar em dois lugares, e grupos têm id e nome próprios.
pub fn clean(order: &[String], groups: &[GroupIn]) -> Result<Layout, String> {
    if order.len() > MAX_APPS || groups.len() > MAX_GROUPS {
        return Err("Layout grande demais.".into());
    }
    let mut seen: Vec<String> = Vec::new();
    let mut out_order = Vec::new();
    for k in order {
        let k = key(k)?;
        if !seen.contains(&k) {
            seen.push(k.clone());
            out_order.push(k);
        }
    }
    let mut out_groups = Vec::new();
    let mut ids: Vec<&str> = Vec::new();
    for g in groups {
        let name = g.name.split_whitespace().collect::<Vec<_>>().join(" ");
        if !is_id(&g.id) || ids.contains(&g.id.as_str()) {
            return Err("Grupo inválido.".into());
        }
        if name.is_empty() || name.chars().count() > MAX_NAME {
            return Err(format!("O nome do grupo pode ter de 1 a {MAX_NAME} caracteres."));
        }
        let mut keys = Vec::new();
        for k in &g.keys {
            let k = key(k)?;
            if !seen.contains(&k) {
                seen.push(k.clone());
                keys.push(k);
            }
        }
        ids.push(&g.id);
        out_groups.push(GroupOut { id: g.id.clone(), name, keys });
    }
    if seen.len() > MAX_APPS {
        return Err("Layout grande demais.".into());
    }
    Ok(Layout { order: out_order, groups: out_groups })
}

pub fn read_at(file: &Path, owner: &str) -> Result<Layout, String> {
    let _guard = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    match read_all(file)?.get(owner) {
        Some(v) => serde_json::from_value(v.clone()).map_err(|e| e.to_string()),
        None => Ok(Layout { order: vec![], groups: vec![] }),
    }
}

pub fn save_at(file: &Path, owner: &str, order: &[String], groups: &[GroupIn]) -> Result<Layout, (StatusCode, String)> {
    let layout = clean(order, groups).map_err(|m| (StatusCode::BAD_REQUEST, m))?;
    let _guard = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let mut data = read_all(file).map_err(|m| (StatusCode::INTERNAL_SERVER_ERROR, m))?;
    data.insert(owner.to_string(), serde_json::to_value(&layout).map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, e.to_string()))?);
    write_all(file, &data).map_err(|m| (StatusCode::INSUFFICIENT_STORAGE, m))?;
    Ok(layout)
}

pub async fn get(State(_st): State<AppState>, Extension(user): Extension<SessionUser>) -> Response {
    match read_at(&file(), &user.username) {
        Ok(layout) => Json(json!(layout)).into_response(),
        Err(m) => err(StatusCode::INTERNAL_SERVER_ERROR, m),
    }
}

pub async fn put(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<SaveIn>,
) -> Response {
    match save_at(&file(), &user.username, &req.order, &req.groups) {
        Ok(layout) => Json(json!(layout)).into_response(),
        Err((status, m)) => err(status, m),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn grupo(id: &str, name: &str, keys: &[&str]) -> GroupIn {
        GroupIn { id: id.into(), name: name.into(), keys: keys.iter().map(|k| k.to_string()).collect() }
    }

    #[test]
    fn app_em_um_lugar_so() {
        let layout = clean(&["a".into(), "b".into(), "a".into()], &[grupo("abc123", "  Rede   local ", &["b", "c"])]).unwrap();
        assert_eq!(layout.order, vec!["a", "b"]);
        assert_eq!(layout.groups[0].name, "Rede local");
        assert_eq!(layout.groups[0].keys, vec!["c"]);
    }

    #[test]
    fn recusa_grupo_e_nome_ruins() {
        assert!(clean(&[], &[grupo("ABC", "x", &[])]).is_err());
        assert!(clean(&[], &[grupo("abc123", "   ", &[])]).is_err());
        assert!(clean(&[], &[grupo("abc123", &"x".repeat(41), &[])]).is_err());
        assert!(clean(&[], &[grupo("abc123", "x", &[]), grupo("abc123", "y", &[])]).is_err());
    }
}
