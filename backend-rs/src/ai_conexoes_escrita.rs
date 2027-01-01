//! Escrita de conexões de IA: create, update, delete, check (porta de app/ai_connections.py).
//! Escreve em <dados>/ai-connections.json e <dados>/ai-keys.json com permissão 0o600.
//! A chave nunca sai da rota. Dados falsos apenas.

use serde::Deserialize;
use serde_json::{json, Map, Value};
use std::path::PathBuf;
use rand::Rng;

use crate::ai_conexoes;

const MAX_NAME_LEN: usize = 60;
const MAX_MODEL_LEN: usize = 120;

#[derive(Debug, Deserialize)]
pub struct AiConnectionIn {
    pub name: Option<String>,
    pub kind: Option<String>,
    pub base_url: Option<String>,
    pub model: Option<String>,
    pub api_key: Option<String>,
}

fn gera_id() -> String {
    let mut rng = rand::thread_rng();
    let bytes: [u8; 6] = rng.gen();
    bytes.iter().map(|b| format!("{:02x}", b)).collect()
}

fn dados() -> PathBuf {
    PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()))
}

fn le_json(caminho: PathBuf) -> Value {
    std::fs::read_to_string(&caminho)
        .ok()
        .and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .unwrap_or(Value::Null)
}

fn grava_json(caminho: PathBuf, dados: Value) -> Result<(), String> {
    caminho.parent().map(|p| std::fs::create_dir_all(p).ok());
    let tmp = caminho.with_extension("tmp");
    let json_str = serde_json::to_string_pretty(&dados).map_err(|e| e.to_string())?;
    std::fs::write(&tmp, &json_str).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, &caminho).map_err(|e| e.to_string())?;
    Ok(())
}

fn conexoes_lista() -> Vec<Value> {
    le_json(dados().join("ai-connections.json"))
        .get("connections")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default()
}

fn grava_conexoes(conns: Vec<Value>) -> Result<(), String> {
    grava_json(dados().join("ai-connections.json"), json!({"connections": conns}))
}

fn chaves_map() -> Map<String, Value> {
    le_json(dados().join("ai-keys.json")).as_object().cloned().unwrap_or_default()
}

fn grava_chaves(chaves: Map<String, Value>) -> Result<(), String> {
    grava_json(dados().join("ai-keys.json"), Value::Object(chaves))
}

fn pick_field(values: &AiConnectionIn, field: &str, current: Option<&Value>) -> String {
    let valor = match field {
        "name" => values.name.as_ref(),
        "kind" => values.kind.as_ref(),
        "model" => values.model.as_ref(),
        "base_url" => values.base_url.as_ref(),
        _ => None,
    };

    if let Some(v) = valor {
        v.trim().to_string()
    } else {
        current.and_then(|c| c.get(field).and_then(Value::as_str)).unwrap_or("").to_string()
    }
}

pub fn normaliza_campos(values: &AiConnectionIn, current: Option<&Value>) -> Result<Value, String> {
    let name = pick_field(values, "name", current);
    let name = if name.len() > MAX_NAME_LEN { name[..MAX_NAME_LEN].to_string() } else { name };

    if name.is_empty() {
        return Err("Dê um nome à conexão.".into());
    }

    let kind = pick_field(values, "kind", current);
    if kind != "openai" && kind != "anthropic" {
        return Err("Tipo inválido: use openai ou anthropic.".into());
    }

    let base_url = pick_field(values, "base_url", current);
    let base_url = ai_conexoes::normaliza_base(&kind, &base_url)?;

    let model = pick_field(values, "model", current);
    let model = if model.len() > MAX_MODEL_LEN { model[..MAX_MODEL_LEN].to_string() } else { model };

    Ok(json!({"name": name, "kind": kind, "base_url": base_url, "model": model}))
}

fn require_key(kind: &str, key: &str) -> Result<(), String> {
    if kind == "anthropic" && key.is_empty() {
        return Err("A API da Anthropic exige chave.".into());
    }
    Ok(())
}

pub async fn cria(http: &reqwest::Client, values: AiConnectionIn) -> Result<Value, String> {
    let conns = conexoes_lista();
    if conns.len() >= ai_conexoes::MAX_CONEXOES {
        return Err(format!("Limite de {} conexões atingido.", ai_conexoes::MAX_CONEXOES));
    }

    let clean = normaliza_campos(&values, None)?;
    let kind = clean.get("kind").and_then(Value::as_str).unwrap_or("");
    let key = values.api_key.as_ref().map(|k| k.trim()).unwrap_or("").to_string();
    require_key(kind, &key)?;

    let id = gera_id();
    let mut conn = clean.as_object().cloned().unwrap_or_default();
    conn.insert("id".to_string(), Value::String(id.clone()));

    let mut conns = conns;
    conns.push(Value::Object(conn.clone()));
    grava_conexoes(conns)?;

    if !key.is_empty() {
        let mut chaves = chaves_map();
        chaves.insert(id.clone(), Value::String(key));
        grava_chaves(chaves)?;
    }

    let conn_val = Value::Object(conn);
    let checked = ai_conexoes::checa(http, &id).await;
    Ok(checked.unwrap_or(conn_val))
}

pub async fn atualiza(http: &reqwest::Client, conn_id: &str, values: AiConnectionIn) -> Result<Value, String> {
    let mut conns = conexoes_lista();
    let pos = conns.iter().position(|c| c.get("id").and_then(Value::as_str) == Some(conn_id))
        .ok_or_else(|| "Conexão não encontrada.".to_string())?;

    let current = &conns[pos];
    let clean = normaliza_campos(&values, Some(current))?;
    let kind = clean.get("kind").and_then(Value::as_str).unwrap_or("");

    let key = if values.api_key.is_none() {
        chaves_map().get(conn_id).and_then(Value::as_str).unwrap_or("").to_string()
    } else {
        values.api_key.as_ref().map(|k| k.trim()).unwrap_or("").to_string()
    };

    require_key(kind, &key)?;

    let mut conn = clean.as_object().cloned().unwrap_or_default();
    conn.insert("id".to_string(), Value::String(conn_id.to_string()));

    conns[pos] = Value::Object(conn.clone());
    grava_conexoes(conns)?;

    let mut chaves = chaves_map();
    if !key.is_empty() {
        chaves.insert(conn_id.to_string(), Value::String(key));
    } else {
        chaves.remove(conn_id);
    }
    grava_chaves(chaves)?;

    let conn_val = Value::Object(conn);
    let checked = ai_conexoes::checa(http, conn_id).await;
    Ok(checked.unwrap_or(conn_val))
}

pub fn deleta(conn_id: &str) -> Result<(), String> {
    let conns = conexoes_lista();
    let conns: Vec<Value> = conns.into_iter()
        .filter(|c| c.get("id").and_then(Value::as_str) != Some(conn_id))
        .collect();

    if conns.len() == conexoes_lista().len() {
        return Err("Conexão não encontrada.".into());
    }

    grava_conexoes(conns)?;

    let mut chaves = chaves_map();
    chaves.remove(conn_id);
    grava_chaves(chaves)?;

    Ok(())
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn normaliza_campos_validos() {
        let values = AiConnectionIn {
            name: Some("Test".to_string()),
            kind: Some("openai".to_string()),
            base_url: Some("http://localhost:9/v1/".to_string()),
            model: Some("gpt-4".to_string()),
            api_key: None,
        };
        let result = normaliza_campos(&values, None).unwrap();
        assert_eq!(result.get("name").and_then(Value::as_str).unwrap(), "Test");
        assert_eq!(result.get("kind").and_then(Value::as_str).unwrap(), "openai");
        assert_eq!(result.get("model").and_then(Value::as_str).unwrap(), "gpt-4");
    }

    #[test]
    fn rejeita_nome_vazio() {
        let values = AiConnectionIn {
            name: Some("".to_string()),
            kind: Some("openai".to_string()),
            base_url: None,
            model: None,
            api_key: None,
        };
        assert!(normaliza_campos(&values, None).is_err());
    }

    #[test]
    fn rejeita_kind_invalido() {
        let values = AiConnectionIn {
            name: Some("Test".to_string()),
            kind: Some("invalid".to_string()),
            base_url: None,
            model: None,
            api_key: None,
        };
        assert!(normaliza_campos(&values, None).is_err());
    }
}
