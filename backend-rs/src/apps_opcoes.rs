//! GET /api/apps/{nome}/options, igual a app/main.py::app_install_options. Só lê o clone que já existe:
//! o _ensure_apps_repo (que baixa) fica no Python, então a rota segue pendente.

use std::path::Path;

use serde_json::{json, Value};

use crate::{app_options, catalog::Catalog, clone_apps};

/// Mesmo que LOGIN_VARS de app/app_login.py: variáveis que recebem a senha do VerticeLab.
fn variaveis_de_login(app: &str) -> &'static [&'static str] {
    match app {
        "grafana" => &["GF_SECURITY_ADMIN_PASSWORD"],
        "code-server" => &["PASSWORD"],
        "pgadmin" => &["PGADMIN_DEFAULT_PASSWORD"],
        _ => &[],
    }
}

/// Igual a app_login.mode_of: "panel" se alguma variável de senha do VerticeLab está nas variáveis do app.
fn modo_de_login(app: &str, nomes_env: &[String]) -> &'static str {
    let alvo = variaveis_de_login(app);
    if nomes_env.iter().any(|n| alvo.contains(&n.as_str())) { "panel" } else { "own" }
}

pub fn opcoes(repo: &Path, nome: &str, catalogo: &Catalog, dominio: &str) -> Result<Value, (u16, String)> {
    // CONTAINER_NAME_RE do Python: ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,126}$
    let valido = !nome.is_empty()
        && nome.len() <= 127
        && nome.as_bytes()[0].is_ascii_alphanumeric()
        && nome.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'));
    if !valido {
        return Err((400, "Nome de app inválido.".into()));
    }

    let arquivo = repo.join(crate::versao_do_app::APPS_DIR).join(nome).join("docker-compose.yml");
    let conhecidas: Vec<String> = crate::recursos_app::volumes_do_app(&catalogo.entrada(nome))
        .as_array()
        .map(|v| v.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    let atual = std::fs::read_to_string(&arquivo)
        .ok()
        .and_then(|texto| app_options::ler(&texto, nome, &conhecidas, dominio));
    let publicado = atual.is_some();
    let atual = atual.map(|mut v| {
        let nomes: Vec<String> = v["options"]["env"]
            .as_array()
            .map(|e| e.iter().map(|x| x.get("name").and_then(Value::as_str).unwrap_or("").to_string()).collect())
            .unwrap_or_default();
        v["options"]["login_mode"] = json!(modo_de_login(nome, &nomes));
        v
    });
    Ok(json!({"published": publicado, "current": atual}))
}
