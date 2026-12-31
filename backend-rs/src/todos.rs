//! Lista de tarefas do Início (app/api/inicio.py: POST /api/todos; o GET é o de
//! leituras.rs, [R3]). Mesmo arquivo no volume de dados que o Python usa desde a
//! [R3] (todos.json em VERTICELAB_DATA_DIR): um escritor só, e a lista sobrevive
//! ao reinício do contêiner.

use axum::{
    body::Bytes,
    extract::State,
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{fs, path::PathBuf, sync::Mutex};

use crate::{err, AppState};

static LOCK: Mutex<()> = Mutex::new(());

pub fn file() -> PathBuf {
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    PathBuf::from(dir).join("todos.json")
}

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Todo {
    pub text: String,
    #[serde(default)]
    pub done: bool,
}


fn grava_em(caminho: &std::path::Path, itens: &[Todo]) -> Result<(), String> {
    // Mesmo formato do Python: indent=2 e os campos na ordem text, done.
    if let Some(dir) = caminho.parent() {
        fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    let texto = serde_json::to_string_pretty(itens).map_err(|e| e.to_string())?;
    fs::write(caminho, texto).map_err(|e| e.to_string())
}


/// Erros de validação no formato do FastAPI (422 com "detail"), para o corpo ser igual ao do Python.
fn erros_422(corpo: &[u8]) -> Option<Vec<Value>> {
    let v: Value = match serde_json::from_slice(corpo) {
        Ok(v) => v,
        Err(_) => {
            return Some(vec![json!({"type": "json_invalid", "loc": ["body", 0], "msg": "JSON decode error", "input": {}, "ctx": {"error": "Expecting value"}})])
        }
    };
    let Some(lista) = v.as_array() else {
        return Some(vec![json!({"type": "list_type", "loc": ["body"], "msg": "Input should be a valid array", "input": v})]);
    };
    let mut erros = Vec::new();
    for (i, item) in lista.iter().enumerate() {
        let Some(obj) = item.as_object() else {
            erros.push(json!({"type": "model_attributes_type", "loc": ["body", i], "msg": "Input should be a valid dictionary or object to extract fields from", "input": item}));
            continue;
        };
        match obj.get("text") {
            None => erros.push(json!({"type": "missing", "loc": ["body", i, "text"], "msg": "Field required", "input": item})),
            Some(t) if !t.is_string() => erros.push(json!({"type": "string_type", "loc": ["body", i, "text"], "msg": "Input should be a valid string", "input": t})),
            _ => {}
        }
        if let Some(d) = obj.get("done") {
            if !d.is_boolean() {
                erros.push(json!({"type": "bool_type", "loc": ["body", i, "done"], "msg": "Input should be a valid boolean, unable to interpret input", "input": d}));
            }
        }
    }
    if erros.is_empty() { None } else { Some(erros) }
}

pub async fn save(State(_st): State<AppState>, corpo: Bytes) -> Response {
    if let Some(erros) = erros_422(&corpo) {
        return (StatusCode::UNPROCESSABLE_ENTITY, Json(json!({"detail": erros}))).into_response();
    }
    let itens: Vec<Todo> = match serde_json::from_slice(&corpo) {
        Ok(i) => i,
        Err(e) => return err(StatusCode::UNPROCESSABLE_ENTITY, e.to_string()),
    };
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
    fn grava_no_formato_do_python_criando_o_diretorio() {
        let dir = std::env::temp_dir().join(format!("vl-todos-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        let caminho = dir.join("dados/todos.json");
        grava_em(&caminho, &[Todo { text: "Teste".into(), done: true }]).unwrap();
        let texto = fs::read_to_string(&caminho).unwrap();
        assert_eq!(texto, "[\n  {\n    \"text\": \"Teste\",\n    \"done\": true\n  }\n]");
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn done_padrao_e_falso() {
        let t: Todo = serde_json::from_str(r#"{"text":"x"}"#).unwrap();
        assert!(!t.done);
        assert!(serde_json::from_str::<Todo>(r#"{"done":true}"#).is_err());
    }
}
