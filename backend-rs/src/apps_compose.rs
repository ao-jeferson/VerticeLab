//! GET /api/apps/{nome}/compose (a primeira rota com esse caminho no Python, app/main.py:2220).
//! Só lê o clone que já existe: o _ensure_apps_repo do Python (que baixa) não é portado, por isso a rota segue pendente.

use std::path::Path;

use serde_json::{json, Value};

use crate::{app_options, catalog::Catalog, clone_apps};

/// Mesmo que PUBLISH_ID_RE do Python (fullmatch): [a-z0-9][a-z0-9._-]{0,80}
pub fn publish_id_valido(nome: &str) -> bool {
    let b = nome.as_bytes();
    !b.is_empty()
        && b.len() <= 81
        && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
        && nome.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, b'.' | b'_' | b'-'))
}

/// Compose publicado do app e a porta do formulário (`port` do app_options, 80 se não houver).
pub fn compose(repo: &Path, nome: &str, catalogo: &Catalog, dominio: &str) -> Result<Value, (u16, String)> {
    if !publish_id_valido(nome) {
        return Err((400, "Nome de app inválido.".into()));
    }
    let arquivo = repo.join(crate::versao_do_app::APPS_DIR).join(nome).join("docker-compose.yml");
    let Ok(texto) = std::fs::read_to_string(&arquivo) else {
        return Err((404, format!("{nome} não está no repositório de apps.")));
    };
    let conhecidas: Vec<String> = crate::recursos_app::volumes_do_app(&catalogo.entrada(nome))
        .as_array()
        .map(|v| v.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    let porta = app_options::ler(&texto, nome, &conhecidas, dominio)
        .and_then(|atual| atual.get("port").and_then(Value::as_u64))
        .filter(|p| *p != 0)
        .unwrap_or(80);
    Ok(json!({"app": nome, "compose": texto, "port": porta}))
}
