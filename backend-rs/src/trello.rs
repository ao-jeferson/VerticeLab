//! Cartões de uma lista do Trello para o widget, igual a app/trello.py.
//! A chave e o token ficam no banco (setup_config, chaves `cred:trello_key` e `cred:trello_token`).
//! O servidor consulta e guarda por 5 minutos; o navegador nunca fala com o Trello.

use serde_json::{json, Value};
use std::{
    sync::Mutex,
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use tokio_postgres::NoTls;

const FRESH: f64 = 5.0 * 60.0;
const MAX_CACHED: usize = 100;
const NO_RESPONSE: &str = "O Trello não respondeu. Confira a internet do servidor.";

/// Ordem de inserção; ao encher, a cache inteira é limpa (como no Python).
static CACHE: Mutex<Vec<(String, f64, Value)>> = Mutex::new(Vec::new());

#[derive(Debug)]
pub struct TrelloError(pub String);

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// ID de lista: 24 letras minúsculas ou números, depois de tirar os espaços.
pub fn check_list_id(raw: &str) -> Result<String, String> {
    let value = raw.trim();
    if value.len() == 24 && value.chars().all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c)) {
        Ok(value.to_string())
    } else {
        Err("O ID da lista tem 24 letras e números (veja a URL do quadro no Trello).".into())
    }
}

fn truthy(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().map(|f| f != 0.0).unwrap_or(true),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

/// Cartões da resposta do Trello: até 50, com o total.
pub fn to_data(raw: &[Value]) -> Value {
    let cards: Vec<Value> = raw
        .iter()
        .take(50)
        .map(|c| {
            json!({
                "name": c.get("name").cloned().unwrap_or(Value::Null),
                "due": c.get("due").cloned().unwrap_or(Value::Null),
                "done": truthy(c.get("dueComplete")),
                "url": c.get("url").cloned().unwrap_or(json!("")),
            })
        })
        .collect();
    json!({"cards": cards, "total": raw.len()})
}

/// Valor salvo em setup_config (`cred:<nome>`), sem espaços nas pontas.
async fn reveal(name: &str) -> Result<String, TrelloError> {
    let url = std::env::var("VERTICELAB_DATABASE_URL").unwrap_or_default();
    if url.is_empty() {
        return Err(TrelloError("Não foi possível ler as credenciais agora.".into()));
    }
    let (client, connection) = tokio::time::timeout(Duration::from_secs(5), tokio_postgres::connect(&url, NoTls))
        .await
        .map_err(|_| TrelloError("Não foi possível ler as credenciais agora.".into()))?
        .map_err(|_| TrelloError("Não foi possível ler as credenciais agora.".into()))?;
    tokio::spawn(async move {
        let _ = connection.await;
    });
    let rows = client
        .query("SELECT value FROM setup_config WHERE key = $1", &[&format!("cred:{name}")])
        .await
        .map_err(|_| TrelloError("Não foi possível ler as credenciais agora.".into()))?;
    Ok(rows.first().map(|r| r.get::<_, String>(0)).unwrap_or_default().trim().to_string())
}

fn cache_get(list_id: &str) -> Option<(f64, Value)> {
    CACHE.lock().unwrap().iter().find(|(id, _, _)| id == list_id).map(|(_, at, d)| (*at, d.clone()))
}

fn cache_put(list_id: &str, data: Value) {
    let mut cache = CACHE.lock().unwrap();
    if cache.len() >= MAX_CACHED {
        cache.clear();
    }
    cache.retain(|(id, _, _)| id != list_id);
    cache.push((list_id.to_string(), now(), data));
}

/// Cartões da lista, com cache de 5 minutos. Sem resposta do Trello, usa a última leitura.
pub async fn cards(http: &reqwest::Client, raw_id: &str) -> Result<Value, TrelloError> {
    let list_id = check_list_id(raw_id).map_err(TrelloError)?;
    let hit = cache_get(&list_id);
    if let Some((at, data)) = &hit {
        if now() - at < FRESH {
            return Ok(data.clone());
        }
    }
    let key = reveal("trello_key").await?;
    let token = reveal("trello_token").await?;
    if key.is_empty() || token.is_empty() {
        return Err(TrelloError(
            "Configure a chave e o token do Trello em Configurações > Variáveis > Chaves e credenciais.".into(),
        ));
    }
    let fallback = |msg: &str| match &hit {
        Some((_, data)) => Ok(data.clone()),
        None => Err(TrelloError(msg.to_string())),
    };
    let response = http
        .get(format!("https://api.trello.com/1/lists/{list_id}/cards"))
        .query(&[("fields", "name,due,dueComplete,url"), ("key", key.as_str()), ("token", token.as_str())])
        .timeout(Duration::from_secs(8))
        .send()
        .await;
    let response = match response {
        Ok(r) => r,
        Err(_) => return fallback(NO_RESPONSE),
    };
    match response.status().as_u16() {
        401 | 403 => {
            return Err(TrelloError(
                "O Trello recusou a chave ou o token. Confira os dois em Chaves e credenciais.".into(),
            ))
        }
        404 => return Err(TrelloError("Lista não encontrada no Trello.".into())),
        _ => {}
    }
    let raw: Vec<Value> = match response.error_for_status() {
        Ok(ok) => match ok.json::<Value>().await {
            Ok(Value::Array(items)) => items,
            _ => return fallback(NO_RESPONSE),
        },
        Err(_) => return fallback(NO_RESPONSE),
    };
    let data = to_data(&raw);
    cache_put(&list_id, data.clone());
    Ok(data)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Os mesmos casos que o Python lê de tests/fixtures/trello_casos.json.
    #[test]
    fn casos_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/trello_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            match caso["tipo"].as_str().unwrap() {
                "id" => {
                    let entrada = caso["entrada"].as_str().unwrap();
                    match caso.get("esperado_erro") {
                        Some(erro) => assert_eq!(check_list_id(entrada).unwrap_err(), erro.as_str().unwrap(), "{nome}"),
                        None => assert_eq!(check_list_id(entrada).unwrap(), caso["esperado"].as_str().unwrap(), "{nome}"),
                    }
                }
                _ => {
                    let raw = caso["entrada"].as_array().unwrap();
                    assert_eq!(to_data(raw), caso["esperado"], "{nome}");
                }
            }
        }
    }
}
