//! Grupos de containers (app/main.py: GET, POST e DELETE /api/groups). Cada grupo é uma rede Docker
//! `vl-group-<nome>`. Criar conecta os containers; remover só tira da lista (a rede fica).
//! Mesmo arquivo groups.json do Python, com leitura do stacks.json antigo como ele faz.

use crate::{auth::SessionUser, err, AppState};
use axum::{
    extract::{Extension, Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use bollard::{
    network::{ConnectNetworkOptions, CreateNetworkOptions, InspectNetworkOptions},
    Docker,
};
use serde::Deserialize;
use serde_json::{json, Map, Value};
use std::{collections::HashMap, fs, path::{Path as FsPath, PathBuf}, sync::Mutex};

static LOCK: Mutex<()> = Mutex::new(());
const PROTECTED: &[&str] = &[
    "verticelab-ui",
    "verticelab-traefik",
    "verticelab-cloudflared",
    "verticelab-komodo-core",
    "verticelab-komodo-periphery",
];

fn dir() -> PathBuf {
    PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()))
}

/// Nome: 2 a 32 caracteres minúsculos, números, traço ou underline, começando por letra ou número.
pub fn nome_valido(nome: &str) -> bool {
    let b = nome.as_bytes();
    (2..=32).contains(&nome.len())
        && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
        && b.iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'-' || *c == b'_')
}

fn le_grupos(dir: &FsPath) -> Result<Map<String, Value>, String> {
    let novo = dir.join("groups.json");
    let antigo = dir.join("stacks.json");
    let origem = if novo.exists() { novo } else if antigo.exists() { antigo } else { return Ok(Map::new()) };
    let texto = fs::read_to_string(origem).map_err(|e| e.to_string())?;
    serde_json::from_str(&texto).map_err(|e| e.to_string())
}

fn grava_grupos(dir: &FsPath, dados: &Map<String, Value>) -> Result<(), String> {
    fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    // indent=2, como o Python.
    let texto = serde_json::to_string_pretty(dados).map_err(|e| e.to_string())?;
    let tmp = dir.join("groups.tmp");
    fs::write(&tmp, texto).map_err(|e| e.to_string())?;
    fs::rename(&tmp, dir.join("groups.json")).map_err(|e| e.to_string())
}

pub async fn list(State(_st): State<AppState>) -> Response {
    let _g = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    match le_grupos(&dir()) {
        Ok(dados) => {
            let mut nomes: Vec<&String> = dados.keys().collect();
            nomes.sort();
            let itens: Vec<Value> = nomes
                .into_iter()
                .map(|k| {
                    let mut o = Map::new();
                    o.insert("name".into(), json!(k));
                    if let Some(Value::Object(v)) = dados.get(k) {
                        for (ck, cv) in v {
                            o.insert(ck.clone(), cv.clone());
                        }
                    }
                    Value::Object(o)
                })
                .collect();
            Json(json!({"groups": itens})).into_response()
        }
        Err(m) => err(StatusCode::INTERNAL_SERVER_ERROR, m),
    }
}

#[derive(Deserialize)]
pub struct GroupRequest {
    pub name: String,
    #[serde(default)]
    pub containers: Vec<String>,
}

fn activity(detail: &str) {
    let dir = dir();
    if let Err(e) = crate::historico_atividade::registra(&dir, "grupos", detail) {
        eprintln!("[historico] não gravou grupos: {e}");
    }
}

pub async fn create(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(req): Json<GroupRequest>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    let nome = req.name.trim().to_lowercase();
    if !nome_valido(&nome) {
        return err(StatusCode::BAD_REQUEST, "Nome de grupo: 2 a 32 caracteres minúsculos, números, traço ou underline.");
    }
    let protegidos: Vec<&String> = req.containers.iter().filter(|c| PROTECTED.contains(&c.as_str())).collect();
    if !protegidos.is_empty() {
        let lista: Vec<&str> = protegidos.iter().map(|s| s.as_str()).collect();
        return err(StatusCode::BAD_REQUEST, format!("Containers da plataforma não entram em grupos: {}", lista.join(", ")));
    }
    let rede = format!("vl-group-{nome}");
    let docker = match crate::docker::connect() {
        Ok(d) => d,
        Err(m) => return err(StatusCode::SERVICE_UNAVAILABLE, m),
    };
    let (conectados, falhas) = match conecta(&docker, &nome, &rede, &req.containers).await {
        Ok(x) => x,
        Err(m) => return err(StatusCode::SERVICE_UNAVAILABLE, format!("Docker indisponível: {m}")),
    };
    let _g = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let mut dados = match le_grupos(&dir()) {
        Ok(d) => d,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    dados.insert(nome.clone(), json!({"network": rede, "containers": conectados}));
    if let Err(m) = grava_grupos(&dir(), &dados) {
        return err(StatusCode::INSUFFICIENT_STORAGE, m);
    }
    activity(&format!("grupo {nome} com {} container(s) em {rede}", conectados.len()));
    Json(json!({"name": nome, "network": rede, "connected": conectados, "failed": falhas})).into_response()
}

/// Garante a rede e conecta os containers. Falha de um container vai para a lista de falhas.
async fn conecta(docker: &Docker, nome: &str, rede: &str, containers: &[String]) -> Result<(Vec<String>, Vec<Value>), String> {
    let existe = docker.inspect_network(rede, None::<InspectNetworkOptions<String>>).await.is_ok();
    if !existe {
        let mut labels = HashMap::new();
        labels.insert("verticelab.group".to_string(), nome.to_string());
        docker
            .create_network(CreateNetworkOptions {
                name: rede.to_string(),
                driver: "bridge".to_string(),
                labels,
                ..Default::default()
            })
            .await
            .map_err(|e| e.to_string())?;
    }
    let mut conectados = Vec::new();
    let mut falhas = Vec::new();
    for c in containers {
        match docker.inspect_container(c, None).await {
            Ok(info) => {
                let ja = info
                    .network_settings
                    .as_ref()
                    .and_then(|n| n.networks.as_ref())
                    .is_some_and(|redes| redes.contains_key(rede));
                if !ja {
                    let r = docker
                        .connect_network(rede, ConnectNetworkOptions { container: c.clone(), endpoint_config: Default::default() })
                        .await;
                    if let Err(e) = r {
                        falhas.push(json!({"container": c, "error": e.to_string()}));
                        continue;
                    }
                }
                conectados.push(c.clone());
            }
            Err(e) => falhas.push(json!({"container": c, "error": e.to_string()})),
        }
    }
    Ok((conectados, falhas))
}

pub async fn delete(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Path(nome): Path<String>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    let _g = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let mut dados = match le_grupos(&dir()) {
        Ok(d) => d,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    if dados.remove(&nome).is_none() {
        return err(StatusCode::NOT_FOUND, "Grupo não encontrado.");
    }
    if let Err(m) = grava_grupos(&dir(), &dados) {
        return err(StatusCode::INSUFFICIENT_STORAGE, m);
    }
    activity(&format!("grupo {nome} removida da lista (rede mantida)"));
    Json(json!({"status": "ok"})).into_response()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nome_como_no_python() {
        assert!(nome_valido("ab"));
        assert!(nome_valido("grupo-1_x"));
        assert!(!nome_valido("a"));
        assert!(!nome_valido("-ab"));
        assert!(!nome_valido("Ab"));
        assert!(!nome_valido(&"a".repeat(33)));
    }
}
