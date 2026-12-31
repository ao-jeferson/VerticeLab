//! Validação do diagrama de rede (app/network_diagram.py.validate): mesmas regras, limites e
//! mensagens. Sem rota ligada nesta etapa: a gravação em setup_config e o harness vêm depois.

use crate::{auth::SessionUser, err, AppState};
use axum::{
    extract::{Extension, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use rand::Rng;
use serde::Deserialize;
use serde_json::{json, Map, Value};
use std::{collections::HashSet, net::IpAddr};
use tokio_postgres::NoTls;

pub const KINDS: &[&str] = &[
    "internet", "modem", "router", "switch", "wifi", "server", "computer", "vm", "container", "devboard", "other",
];
/// Rótulos de cada tipo, como em app/network_diagram.py KINDS.
pub const LABELS: &[(&str, &str)] = &[
    ("internet", "Internet"), ("modem", "Modem"), ("router", "Roteador"), ("switch", "Switch"), ("wifi", "Wi-Fi"),
    ("server", "Servidor"), ("computer", "Computador"), ("vm", "VM"), ("container", "Container"),
    ("devboard", "Placa de desenvolvimento"), ("other", "Outro"),
];
pub const MAX_DEVICES: usize = 60;
pub const MAX_NAME: usize = 40;
pub const MAX_NOTE: usize = 120;
pub const MAX_GROUP: usize = 20;
pub const MAX_PORT: i64 = 96;
pub const MAX_COORD: f64 = 5000.0;
pub const SPEEDS: &[&str] = &["", "100M", "1G", "2.5G", "10G"];

fn is_id(value: &str) -> bool {
    (6..=32).contains(&value.len()) && value.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit())
}

/// Python str(value or ""): texto limpo, colapsando espaços.
fn texto(value: Option<&Value>) -> String {
    let raw = match value {
        None | Some(Value::Null) | Some(Value::Bool(false)) => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(other) => other.to_string(),
    };
    raw.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn limitado(value: Option<&Value>, limite: usize, campo: &str) -> Result<String, String> {
    let t = texto(value);
    if t.chars().count() > limite {
        return Err(format!("{campo} passa de {limite} caracteres."));
    }
    Ok(t)
}

fn ip(value: Option<&Value>) -> Result<String, String> {
    let t = match value {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.trim().to_string(),
        Some(other) => other.to_string(),
    };
    if t.is_empty() {
        return Ok(String::new());
    }
    t.parse::<IpAddr>().map(|a| a.to_string()).map_err(|_| format!("IP inválido: {t}."))
}

fn velocidade(value: Option<&Value>) -> Result<String, String> {
    let t = match value {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.trim().to_string(),
        Some(other) => other.to_string(),
    };
    if SPEEDS.contains(&t.as_str()) {
        Ok(t)
    } else {
        Err(format!("Velocidade desconhecida: {t}."))
    }
}

fn vazio(value: Option<&Value>) -> bool {
    matches!(value, None | Some(Value::Null)) || matches!(value, Some(Value::String(s)) if s.is_empty())
}

/// Posição guardada quando o administrador arrasta o aparelho; vazia = automática.
fn coordenada(value: Option<&Value>) -> Result<Option<f64>, String> {
    if vazio(value) {
        return Ok(None);
    }
    let n = match value {
        Some(Value::Number(n)) => n.as_f64(),
        Some(Value::String(s)) => s.trim().parse::<f64>().ok(),
        _ => None,
    };
    let Some(n) = n.filter(|n| n.is_finite()) else {
        return Err("Posição precisa ser um número.".into());
    };
    if !(-MAX_COORD..=MAX_COORD).contains(&n) {
        return Err("Posição fora da área do mapa.".into());
    }
    // Python round(x, 1): arredonda o valor binário exato, metade para par (1.25 vira 1.2).
    Ok(Some(format!("{n:.1}").parse::<f64>().unwrap_or(n)))
}

/// Porta do switch onde o aparelho está ligado; vazia quando não se sabe.
fn porta(value: Option<&Value>) -> Result<Option<i64>, String> {
    if vazio(value) {
        return Ok(None);
    }
    let n = match value {
        // int() do Python trunca float (2.7 vira 2).
        Some(Value::Number(n)) => n.as_i64().or_else(|| n.as_f64().filter(|f| f.is_finite()).map(|f| f.trunc() as i64)),
        Some(Value::String(s)) => s.trim().parse::<i64>().ok(),
        _ => None,
    };
    let Some(n) = n else {
        return Err("Porta precisa ser um número.".into());
    };
    if !(1..=MAX_PORT).contains(&n) {
        return Err(format!("Porta fora do intervalo (1 a {MAX_PORT})."));
    }
    Ok(Some(n))
}

/// Python bool(value): zero, vazio e nulo são falsos.
fn verdadeiro(value: Option<&Value>) -> bool {
    match value {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|f| f != 0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

fn novo_id() -> String {
    let mut rng = rand::thread_rng();
    (0..12).map(|_| char::from_digit(rng.gen_range(0..16), 16).unwrap()).collect()
}

/// Confere a lista inteira e devolve só os campos conhecidos, com texto limpo.
pub fn validate(devices: &Value) -> Result<Vec<Value>, String> {
    let Some(lista) = devices.as_array() else {
        return Err("A lista de dispositivos precisa ser uma lista.".into());
    };
    if lista.len() > MAX_DEVICES {
        return Err(format!("O diagrama aceita no máximo {MAX_DEVICES} dispositivos."));
    }
    let mut limpos: Vec<Value> = Vec::new();
    let mut vistos: HashSet<String> = HashSet::new();
    for raw in lista {
        let Some(obj) = raw.as_object() else {
            return Err("Cada dispositivo precisa ser um objeto.".into());
        };
        let id = if vazio(obj.get("id")) { novo_id() } else { texto(obj.get("id")) };
        if !is_id(&id) {
            return Err("Identificador de dispositivo inválido.".into());
        }
        if !vistos.insert(id.clone()) {
            return Err("Dois dispositivos com o mesmo identificador.".into());
        }
        let nome = limitado(obj.get("name"), MAX_NAME, "Nome")?;
        if nome.is_empty() {
            return Err("Todo dispositivo precisa de nome.".into());
        }
        let tipo = if vazio(obj.get("kind")) { "other".to_string() } else { texto(obj.get("kind")) };
        if !KINDS.contains(&tipo.as_str()) {
            return Err(format!("Tipo desconhecido: {tipo}."));
        }
        limpos.push(json!({
            "id": id,
            "name": nome,
            "kind": tipo,
            "ip": ip(obj.get("ip"))?,
            "parent": texto(obj.get("parent")),
            "note": limitado(obj.get("note"), MAX_NOTE, "Observação")?,
            "group": limitado(obj.get("group"), MAX_GROUP, "Grupo")?,
            "speed": velocidade(obj.get("speed"))?,
            "port": porta(obj.get("port"))?,
            "trunk": verdadeiro(obj.get("trunk")),
            "x": coordenada(obj.get("x"))?,
            "y": coordenada(obj.get("y"))?,
        }));
    }
    // Pais: precisam existir, não podem ser o próprio aparelho, e não pode haver ciclo.
    let pais: Vec<(String, String)> = limpos
        .iter()
        .map(|d| (d["id"].as_str().unwrap().to_string(), d["parent"].as_str().unwrap().to_string()))
        .collect();
    let mapa: std::collections::HashMap<&str, &str> = pais.iter().map(|(i, p)| (i.as_str(), p.as_str())).collect();
    for (id, pai) in &pais {
        if !pai.is_empty() && !mapa.contains_key(pai.as_str()) {
            return Err("Um dispositivo aponta para outro que não existe.".into());
        }
        if pai == id {
            return Err("Um dispositivo não pode depender de si mesmo.".into());
        }
    }
    for (id, _) in &pais {
        let mut atual = id.as_str();
        let mut achou_topo = false;
        for _ in 0..mapa.len() {
            let p = mapa[atual];
            if p.is_empty() {
                achou_topo = true;
                break;
            }
            atual = p;
        }
        if !achou_topo {
            return Err("Há um ciclo: dois dispositivos dependem um do outro.".into());
        }
    }
    Ok(limpos)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn aceita_arvore_e_limpa_texto() {
        let v = validate(&json!([
            {"id": "modem01", "name": "  Modem   fibra ", "kind": "modem", "ip": "192.168.0.1", "x": "12.34"},
            {"id": "roteador1", "name": "Roteador", "kind": "router", "parent": "modem01", "port": "3", "trunk": 1}
        ]))
        .unwrap();
        assert_eq!(v[0]["name"], "Modem fibra");
        assert_eq!(v[0]["x"], json!(12.3));
        assert_eq!(v[1]["port"], json!(3));
        assert_eq!(v[1]["trunk"], json!(true));
        assert_eq!(v[1]["speed"], json!(""));
    }

    #[test]
    fn recusa_o_que_o_python_recusa() {
        assert!(validate(&json!({})).is_err());
        assert!(validate(&json!([{"name": ""}])).is_err());
        assert!(validate(&json!([{"id": "ABC", "name": "x"}])).is_err());
        assert!(validate(&json!([{"id": "aaaaaa", "name": "x"}, {"id": "aaaaaa", "name": "y"}])).is_err());
        assert!(validate(&json!([{"name": "x", "kind": "robo"}])).is_err());
        assert!(validate(&json!([{"name": "x", "ip": "999.1.1.1"}])).is_err());
        assert!(validate(&json!([{"name": "x", "speed": "40G"}])).is_err());
        assert!(validate(&json!([{"name": "x", "port": 97}])).is_err());
        assert!(validate(&json!([{"name": "x", "x": 6000}])).is_err());
        assert!(validate(&json!([{"name": "x".repeat(41)}])).is_err());
    }

    #[test]
    fn recusa_pai_inexistente_proprio_e_ciclo() {
        assert!(validate(&json!([{"id": "aaaaaa", "name": "x", "parent": "nope01"}])).is_err());
        assert!(validate(&json!([{"id": "aaaaaa", "name": "x", "parent": "aaaaaa"}])).is_err());
        assert!(validate(&json!([
            {"id": "aaaaaa", "name": "x", "parent": "bbbbbb"},
            {"id": "bbbbbb", "name": "y", "parent": "aaaaaa"}
        ]))
        .is_err());
    }
}

/// Texto guardado no banco, como app/network_diagram.dump: lista validada em JSON compacto.
pub fn dump(devices: &[Value]) -> Result<String, String> {
    serde_json::to_string(devices).map_err(|e| e.to_string())
}

/// Lê o JSON guardado; se estiver quebrado, o diagrama fica vazio em vez de derrubar a tela.
pub fn load(raw: Option<&str>) -> Vec<Value> {
    let Some(raw) = raw.filter(|r| !r.is_empty()) else {
        return vec![];
    };
    match serde_json::from_str::<Value>(raw).ok().and_then(|v| validate(&v).ok()) {
        Some(lista) => lista,
        None => vec![],
    }
}

fn kinds_json() -> Value {
    let mut m = Map::new();
    for (id, label) in LABELS {
        m.insert(id.to_string(), json!(label));
    }
    Value::Object(m)
}

/// Lê a chave network_diagram do setup_config. Sem banco, a leitura falha com erro fixo.
async fn le_guardado() -> Result<Option<String>, String> {
    let url = std::env::var("VERTICELAB_DATABASE_URL").unwrap_or_default();
    if url.is_empty() {
        return Err("Banco de configuração indisponível.".into());
    }
    let (client, connection) = tokio::time::timeout(std::time::Duration::from_secs(5), tokio_postgres::connect(&url, NoTls))
        .await
        .map_err(|_| "Banco de configuração indisponível.".to_string())?
        .map_err(|_| "Banco de configuração indisponível.".to_string())?;
    tokio::spawn(async move {
        let _ = connection.await;
    });
    let rows = client
        .query("SELECT value FROM setup_config WHERE key = $1", &[&"network_diagram"])
        .await
        .map_err(|_| "Banco de configuração indisponível.".to_string())?;
    Ok(rows.first().map(|r| r.get::<_, String>(0)))
}

/// Grava a chave network_diagram (mesmo INSERT ... ON CONFLICT do Python).
async fn grava(texto: &str) -> Result<(), String> {
    let url = std::env::var("VERTICELAB_DATABASE_URL").unwrap_or_default();
    if url.is_empty() {
        return Err("Banco de configuração indisponível.".into());
    }
    let (client, connection) = tokio::time::timeout(std::time::Duration::from_secs(5), tokio_postgres::connect(&url, NoTls))
        .await
        .map_err(|_| "Banco de configuração indisponível.".to_string())?
        .map_err(|_| "Banco de configuração indisponível.".to_string())?;
    tokio::spawn(async move {
        let _ = connection.await;
    });
    client
        .execute(
            "INSERT INTO setup_config (key, value) VALUES ($1, $2) \
             ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
            &[&"network_diagram", &texto],
        )
        .await
        .map(|_| ())
        .map_err(|_| "Banco de configuração indisponível.".to_string())
}

pub async fn get(State(_st): State<AppState>, Extension(_user): Extension<SessionUser>) -> Response {
    match le_guardado().await {
        Ok(raw) => Json(json!({"devices": load(raw.as_deref()), "kinds": kinds_json()})).into_response(),
        Err(m) => err(StatusCode::SERVICE_UNAVAILABLE, m),
    }
}

#[derive(Deserialize)]
pub struct DiagramUpdate {
    pub devices: Value,
}

pub async fn put(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<DiagramUpdate>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    let lista = match validate(&req.devices) {
        Ok(l) => l,
        Err(m) => return err(StatusCode::BAD_REQUEST, m),
    };
    let texto = match dump(&lista) {
        Ok(t) => t,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    if let Err(m) = grava(&texto).await {
        return err(StatusCode::SERVICE_UNAVAILABLE, m);
    }
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    if let Err(e) = crate::historico_atividade::registra(
        std::path::Path::new(&dir),
        "rede",
        &format!("diagrama de rede com {} dispositivo(s)", lista.len()),
    ) {
        eprintln!("[historico] não gravou rede: {e}");
    }
    Json(json!({"devices": lista})).into_response()
}
