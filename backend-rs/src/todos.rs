//! Lista de tarefas do Início (app/api/inicio.py: GET e POST /api/todos).
//! Mesmo arquivo em /tmp do Python, de propósito: o painel não muda de comportamento. Por isso,
//! um reinício do contêiner apaga a lista, como já acontece hoje. Na troca, as duas rotas vão juntas
//! para o Rust, que passa a ser o único a ler e gravar esse arquivo.

use axum::{
    extract::State,
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::{fs, path::PathBuf, sync::Mutex};

use crate::{err, AppState};

static LOCK: Mutex<()> = Mutex::new(());

pub fn file() -> PathBuf {
    PathBuf::from("/tmp/verticelab-todos.json")
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Todo {
    pub text: String,
    #[serde(default)]
    pub done: bool,
}

fn padrao() -> Vec<Todo> {
    vec![
        Todo { text: "Configurar Webhook GitHub → Komodo".into(), done: false },
        Todo { text: "Proteger rotas no Cloudflare Access".into(), done: false },
        Todo { text: "Agendar backup no Kopia".into(), done: false },
    ]
}

fn le_em(caminho: &std::path::Path) -> Result<Vec<Todo>, String> {
    if !caminho.exists() {
        let texto = serde_json::to_string(&padrao()).map_err(|e| e.to_string())?;
        fs::write(caminho, texto).map_err(|e| e.to_string())?;
    }
    let texto = fs::read_to_string(caminho).map_err(|e| e.to_string())?;
    serde_json::from_str(&texto).map_err(|e| e.to_string())
}

fn grava_em(caminho: &std::path::Path, itens: &[Todo]) -> Result<(), String> {
    // Mesmo formato do Python: indent=2 e os campos na ordem text, done.
    let texto = serde_json::to_string_pretty(itens).map_err(|e| e.to_string())?;
    fs::write(caminho, texto).map_err(|e| e.to_string())
}

pub async fn get(State(_st): State<AppState>) -> Response {
    let _g = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    match le_em(&file()) {
        Ok(itens) => Json(json!({"todos": itens})).into_response(),
        Err(m) => err(StatusCode::INTERNAL_SERVER_ERROR, m),
    }
}

pub async fn save(State(_st): State<AppState>, Json(itens): Json<Vec<Todo>>) -> Response {
    let _g = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    match grava_em(&file(), &itens) {
        Ok(()) => Json(json!({"status": "ok"})).into_response(),
        Err(m) => err(StatusCode::INTERNAL_SERVER_ERROR, m),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn primeira_leitura_cria_o_padrao_e_depois_grava() {
        let dir = std::env::temp_dir().join(format!("vl-todos-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let caminho = dir.join("todos.json");
        assert_eq!(le_em(&caminho).unwrap(), padrao());
        let nova = vec![Todo { text: "Teste".into(), done: true }];
        grava_em(&caminho, &nova).unwrap();
        assert_eq!(le_em(&caminho).unwrap(), nova);
    }

    #[test]
    fn done_padrao_e_falso() {
        let t: Todo = serde_json::from_str(r#"{"text":"x"}"#).unwrap();
        assert!(!t.done);
        assert!(serde_json::from_str::<Todo>(r#"{"done":true}"#).is_err());
    }
}
