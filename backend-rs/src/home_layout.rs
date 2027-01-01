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
pub const MAX_HOME_ITEMS: usize = 400;
pub const MAX_BOARDS: usize = 12;
static LOCK: Mutex<()> = Mutex::new(());

#[derive(Deserialize)]
pub struct GroupIn {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub keys: Vec<String>,
}

#[derive(Deserialize)]
pub struct ItemIn {
    pub kind: String,
    pub key: String,
    #[serde(default = "span_padrao")]
    pub span: u8,
    #[serde(default)]
    pub board: Option<String>,
}

#[derive(Deserialize, Clone)]
pub struct BoardIn { pub id: String, pub name: String }

fn span_padrao() -> u8 { 1 }

#[derive(Deserialize)]
pub struct HomeIn {
    #[serde(default)]
    pub items: Vec<ItemIn>,
    #[serde(default)]
    pub boards: Option<Vec<BoardIn>>,
    #[serde(default, rename = "activeBoard")]
    pub active_board: Option<String>,
}

#[derive(Deserialize)]
pub struct SaveIn {
    #[serde(default)]
    pub order: Vec<String>,
    #[serde(default)]
    pub groups: Vec<GroupIn>,
    #[serde(default)]
    pub home: Option<HomeIn>,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct GroupOut {
    pub id: String,
    pub name: String,
    pub keys: Vec<String>,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct ItemOut {
    pub kind: String,
    pub key: String,
    pub span: u8,
    pub board: String,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct BoardOut { pub id: String, pub name: String }

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct HomeOut {
    pub items: Vec<ItemOut>,
    pub boards: Vec<BoardOut>,
    #[serde(rename = "activeBoard")]
    pub active_board: String,
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Layout {
    pub order: Vec<String>,
    pub groups: Vec<GroupOut>,
    /// Grade customizável do Início [C23]. Ausente em cliente antigo:
    /// continua ausente, igual ao Python, para não apagar a grade salva.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub home: Option<HomeOut>,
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
fn clean_home(home: Option<&HomeIn>) -> Result<Option<HomeOut>, String> {
    let Some(home) = home else { return Ok(None) };
    if home.items.len() > MAX_HOME_ITEMS {
        return Err("Layout grande demais.".into());
    }
    let boards: Vec<BoardOut> = match &home.boards {
        None => [("casa","Casa"),("midia","Mídia"),("monitoramento","Monitoramento"),("jogos","Jogos")].iter().map(|(id,name)| BoardOut{id:(*id).into(),name:(*name).into()}).collect(),
        Some(raw) => {
            if raw.is_empty() || raw.len() > MAX_BOARDS { return Err("Quadro inválido no layout do Início.".into()); }
            let mut out=Vec::new();
            for b in raw {
                let name=b.name.split_whitespace().collect::<Vec<_>>().join(" ");
                if !((4..=32).contains(&b.id.len()) && b.id.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit())) || out.iter().any(|x:&BoardOut| x.id==b.id) || name.is_empty() || name.chars().count()>MAX_NAME { return Err("Quadro inválido no layout do Início.".into()); }
                out.push(BoardOut{id:b.id.clone(),name});
            } out
        }
    };
    let active_board = home.active_board.clone().filter(|id| boards.iter().any(|b| &b.id==id)).unwrap_or_else(|| boards[0].id.clone());
    let mut seen: Vec<(String, String)> = Vec::new();
    let mut items = Vec::new();
    for item in &home.items {
        if !matches!(item.kind.as_str(), "app" | "widget" | "group")
            || item.key.is_empty() || item.key.chars().count() > 200
            || !matches!(item.span, 1 | 2)
        {
            return Err("Item inválido no layout do Início.".into());
        }
        let id = (item.kind.clone(), item.key.clone());
        if seen.contains(&id) {
            continue;
        }
        seen.push(id);
        let board = item.board.clone().unwrap_or_else(|| boards[0].id.clone());
        if !boards.iter().any(|b| b.id == board) { return Err("Item inválido no layout do Início.".into()); }
        items.push(ItemOut { kind: item.kind.clone(), key: item.key.clone(), span: item.span, board });
    }
    Ok(Some(HomeOut { items, boards, active_board }))
}

pub fn clean(order: &[String], groups: &[GroupIn], home: Option<&HomeIn>) -> Result<Layout, String> {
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
    Ok(Layout { order: out_order, groups: out_groups, home: clean_home(home)? })
}


pub fn save_at(file: &Path, owner: &str, order: &[String], groups: &[GroupIn], home: Option<&HomeIn>) -> Result<Layout, (StatusCode, String)> {
    let layout = clean(order, groups, home).map_err(|m| (StatusCode::BAD_REQUEST, m))?;
    let _guard = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let mut data = read_all(file).map_err(|m| (StatusCode::INTERNAL_SERVER_ERROR, m))?;
    data.insert(owner.to_string(), serde_json::to_value(&layout).map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, e.to_string()))?);
    write_all(file, &data).map_err(|m| (StatusCode::INSUFFICIENT_STORAGE, m))?;
    Ok(layout)
}


pub async fn put(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<SaveIn>,
) -> Response {
    match save_at(&file(), &user.username, &req.order, &req.groups, req.home.as_ref()) {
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
        let layout = clean(&["a".into(), "b".into(), "a".into()], &[grupo("abc123", "  Rede   local ", &["b", "c"])], None).unwrap();
        assert_eq!(layout.order, vec!["a", "b"]);
        assert_eq!(layout.groups[0].name, "Rede local");
        assert_eq!(layout.groups[0].keys, vec!["c"]);
    }

    #[test]
    fn grade_do_inicio_c23() {
        let home = HomeIn { boards: None, active_board: None, items: vec![
            ItemIn { kind: "app".into(), key: "r:wiki".into(), span: 1, board: None },
            ItemIn { kind: "widget".into(), key: "w1".into(), span: 2, board: Some("midia".into()) },
            ItemIn { kind: "app".into(), key: "r:wiki".into(), span: 2, board: None },
        ] };
        let layout = clean(&[], &[], Some(&home)).unwrap();
        let items = &layout.home.unwrap().items;
        assert_eq!(items.len(), 2);
        assert_eq!(items[1].span, 2); assert_eq!(items[1].board, "midia");
        // Ausente continua ausente (cliente antigo), igual ao Python.
        assert!(clean(&[], &[], None).unwrap().home.is_none());
        let ruim = HomeIn { boards: None, active_board: None, items: vec![ItemIn { kind: "outro".into(), key: "x".into(), span: 1, board: None }] };
        assert!(clean(&[], &[], Some(&ruim)).is_err());
        let span_ruim = HomeIn { boards: None, active_board: None, items: vec![ItemIn { kind: "app".into(), key: "x".into(), span: 3, board: None }] };
        assert!(clean(&[], &[], Some(&span_ruim)).is_err());
    }

    #[test]
    fn recusa_grupo_e_nome_ruins() {
        assert!(clean(&[], &[grupo("ABC", "x", &[])], None).is_err());
        assert!(clean(&[], &[grupo("abc123", "   ", &[])], None).is_err());
        assert!(clean(&[], &[grupo("abc123", &"x".repeat(41), &[])], None).is_err());
        assert!(clean(&[], &[grupo("abc123", "x", &[]), grupo("abc123", "y", &[])], None).is_err());
    }
}
