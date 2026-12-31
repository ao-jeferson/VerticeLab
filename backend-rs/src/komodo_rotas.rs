//! Rotas de servidores do Komodo, só leitura: /api/servidores, /containers e /resumo.
//! Usam as partes puras (komodo_servidores, komodo_visao) e o cliente de leitura (komodo_cliente).
//! Credenciais: as do infra/.env (como admin_sync.stored_komodo_credentials) e, sem elas, as do ambiente.
//! Nunca cria chave: quando não há chave gravada, a rota responde 503 e o Python segue como dono.
use crate::{infra_env, komodo_cliente::{self, Credenciais, ErroKomodo}, komodo_servidores, komodo_visao};
use axum::{http::StatusCode, response::{IntoResponse, Response}, Json};
use serde_json::{json, Value};

fn base() -> String {
    std::env::var("KOMODO_API_URL").unwrap_or_else(|_| "http://verticelab-komodo-core:9120".into()).trim_end_matches('/').to_string()
}

/// Chave e segredo gravados no infra/.env; sem eles, os do ambiente. None se faltar algum.
fn credenciais() -> Option<Credenciais> {
    let pares = infra_env::caminho()
        .ok()
        .and_then(|c| std::fs::read_to_string(c).ok())
        .map(|t| infra_env::le_pares(&t))
        .unwrap_or_default();
    let chave = pares.get("KOMODO_API_KEY").cloned().filter(|s| !s.is_empty())
        .or_else(|| std::env::var("KOMODO_API_KEY").ok().filter(|s| !s.is_empty()));
    let segredo = pares.get("KOMODO_API_SECRET").cloned().filter(|s| !s.is_empty())
        .or_else(|| std::env::var("KOMODO_API_SECRET").ok().filter(|s| !s.is_empty()));
    match (chave, segredo) {
        (Some(chave), Some(segredo)) => Some(Credenciais { chave, segredo }),
        _ => None,
    }
}

/// Só a chave gravada no infra/.env, como o _ensure_key do Python: sem variável de ambiente.
/// Sem ela, o Python cria uma (escrita, que o Rust não faz) e responde 503; o Rust responde 503 também.
fn credenciais_guardadas() -> Option<Credenciais> {
    let pares = infra_env::caminho()
        .ok()
        .and_then(|c| std::fs::read_to_string(c).ok())
        .map(|t| infra_env::le_pares(&t))
        .unwrap_or_default();
    let chave = pares.get("KOMODO_API_KEY").cloned().filter(|s| !s.is_empty())?;
    let segredo = pares.get("KOMODO_API_SECRET").cloned().filter(|s| !s.is_empty())?;
    Some(Credenciais { chave, segredo })
}

fn resposta_erro(e: ErroKomodo) -> Response {
    (StatusCode::from_u16(e.status).unwrap_or(StatusCode::BAD_GATEWAY), Json(json!({"detail": e.detalhe}))).into_response()
}

async fn le(cred: &Credenciais, tipo: &str, params: Value) -> Result<Value, ErroKomodo> {
    komodo_cliente::le(&base(), cred, tipo, &params).await
}

fn sem_credenciais() -> Response {
    crate::err(StatusCode::SERVICE_UNAVAILABLE, "Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env")
}

/// Igual a list_servers: servidores, aplicações e estatísticas dos servidores online.
async fn lista(cred: &Credenciais) -> Result<Vec<Value>, ErroKomodo> {
    let servidores = le(cred, "ListServers", json!({})).await?;
    let stacks = le(cred, "ListStacks", json!({})).await?;
    let mut estatisticas = serde_json::Map::new();
    for s in servidores.as_array().map(|a| a.as_slice()).unwrap_or(&[]) {
        if s["info"]["state"].as_str() == Some("Ok") {
            let id = s["id"].as_str().unwrap_or("").to_string();
            // Como _server_stats: falha de um servidor não derruba a lista.
            if let Ok(bruto) = le(cred, "GetSystemStats", json!({"server": id})).await {
                if let Some(uso) = komodo_visao::uso_do_servidor(&bruto) {
                    estatisticas.insert(id, uso);
                }
            }
        }
    }
    Ok(komodo_servidores::monta_servidores(&servidores, &stacks, &estatisticas))
}

pub async fn servidores() -> Response {
    let Some(cred) = credenciais_guardadas() else { return sem_credenciais() };
    match lista(&cred).await {
        Ok(servers) => Json(json!({"servers": servers})).into_response(),
        Err(e) => resposta_erro(e),
    }
}

pub async fn containers() -> Response {
    let Some(cred) = credenciais_guardadas() else { return sem_credenciais() };
    let servidores = match le(&cred, "ListServers", json!({})).await {
        Ok(s) => s,
        Err(e) => return resposta_erro(e),
    };
    let remotos: Vec<String> = servidores.as_array().map(|a| a.as_slice()).unwrap_or(&[]).iter()
        .filter_map(|s| s["id"].as_str().map(String::from))
        .collect();
    let itens = if remotos.is_empty() {
        Vec::new()
    } else {
        match le(&cred, "ListAllDockerContainers", json!({"servers": remotos})).await {
            Ok(v) => v.as_array().cloned().unwrap_or_default(),
            Err(e) => return resposta_erro(e),
        }
    };
    let lista = komodo_visao::containers_remotos(servidores.as_array().map(|a| a.as_slice()).unwrap_or(&[]), &itens);
    Json(json!({"containers": lista})).into_response()
}

pub async fn resumo() -> Response {
    let Some(cred) = credenciais_guardadas() else { return sem_credenciais() };
    let servidores = match lista(&cred).await {
        Ok(s) => s,
        Err(e) => return resposta_erro(e),
    };
    let ids: Vec<String> = servidores.iter().filter_map(|s| s["id"].as_str().map(String::from)).filter(|s| !s.is_empty()).collect();
    // Como servers_overview: falha na contagem vira containers null, sem erro.
    let itens = if ids.is_empty() {
        Some(Value::Array(Vec::new()))
    } else {
        le(&cred, "ListAllDockerContainers", json!({"servers": ids})).await.ok()
    };
    Json(json!({"servers": komodo_visao::visao_geral(&servidores, itens.as_ref())})).into_response()
}

/// Igual a GET /api/komodo/status do Python.
pub async fn status() -> Response {
    let Some(cred) = credenciais() else { return sem_credenciais() };
    match le(&cred, "GetVersion", json!({})).await {
        Ok(versao) => Json(json!({"installed": true, "url": base(), "status": "online", "version": versao})).into_response(),
        Err(e) => resposta_erro(e),
    }
}

/// Igual a _fetch_komodo_stacks: versão e stacks com servidor e estado.
fn stacks_normalizadas(raw: &Value) -> Vec<Value> {
    let itens: Vec<Value> = match raw {
        Value::Array(a) => a.clone(),
        Value::Object(o) => o.get("stacks").and_then(|s| s.as_array()).cloned().unwrap_or_default(),
        _ => Vec::new(),
    };
    let mut saida = Vec::new();
    for item in itens.iter().filter(|i| i.is_object()) {
        let info = item.get("info").cloned().unwrap_or(json!({}));
        let nome = item.get("name").and_then(|v| v.as_str()).filter(|s| !s.is_empty())
            .or_else(|| item.get("id").and_then(|v| v.as_str()))
            .unwrap_or("?");
        let servidor = info.get("server_id").and_then(|v| v.as_str()).filter(|s| !s.is_empty())
            .or_else(|| item.get("server").and_then(|v| v.as_str()))
            .unwrap_or("");
        let estado = info.get("state").and_then(|v| v.as_str()).filter(|s| !s.is_empty())
            .or_else(|| item.get("state").and_then(|v| v.as_str()))
            .unwrap_or("");
        saida.push(json!({"name": nome, "server": servidor, "state": estado}));
    }
    saida
}

/// Igual a GET /api/komodo/stacks do Python: sem credencial ou Komodo fora do ar, available=false (sem erro).
pub async fn stacks() -> Response {
    let Some(cred) = credenciais() else {
        return Json(json!({"available": false, "stacks": [], "message": "Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env"})).into_response();
    };
    let versao = le(&cred, "GetVersion", json!({})).await;
    let bruto = le(&cred, "ListStacks", json!({})).await;
    match (versao, bruto) {
        (Ok(v), Ok(raw)) => Json(json!({"available": true, "version": v, "stacks": stacks_normalizadas(&raw)})).into_response(),
        (Err(e), _) | (_, Err(e)) if e.status == 502 || e.status == 503 => {
            Json(json!({"available": false, "stacks": [], "message": e.detalhe})).into_response()
        }
        (Err(e), _) | (_, Err(e)) => resposta_erro(e),
    }
}
