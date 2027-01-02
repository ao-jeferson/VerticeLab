//! GET /api/apps/{name}/gitops: visão GitOps do app, como app_gitops() de app/main.py.
//! Mostra sync com o Git, drift entre compose e containers, commits recentes, timeline e backup.

use serde_json::{json, Value};
use std::collections::HashMap;
use std::path::Path;
use std::process::Command;

use crate::gitops_drift;
use crate::{clone_apps, commits_app, versao_do_app};

/// Valida o nome do app: ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,126}$
fn nome_valido(nome: &str) -> bool {
    !nome.is_empty()
        && nome.len() <= 127
        && nome.as_bytes()[0].is_ascii_alphanumeric()
        && nome.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'))
}

/// Executa comando git no repositório.
fn git(repo: &Path, args: &[&str]) -> Result<String, String> {
    let saida = Command::new("git")
        .arg("-C")
        .arg(repo)
        .args(args)
        .output()
        .map_err(|e| e.to_string())?;
    if !saida.status.success() {
        return Err(String::from_utf8_lossy(&saida.stderr).trim().to_string());
    }
    Ok(String::from_utf8_lossy(&saida.stdout).trim_matches('\n').to_string())
}

/// Commits recentes do app no repositório Git.
fn lista_commits(repo: &Path, nome: &str, limite: usize) -> Vec<Value> {
    let limite_arg = format!("-n{}", limite);
    let app_path = format!("{}/{}", versao_do_app::APPS_DIR, nome);
    let args = [
        "log",
        &limite_arg,
        "--pretty=format:%h|%cI|%an|%s",
        "--",
        &app_path,
    ];
    match git(repo, &args) {
        Ok(saida) => commits_app::parse_commits(&saida),
        Err(_) => Vec::new(),
    }
}

/// Imagens dos serviços do compose.yml do app.
fn imagens_do_compose(repo: &Path, nome: &str) -> Option<HashMap<String, String>> {
    let caminho = format!("{}/{nome}/docker-compose.yml", versao_do_app::APPS_DIR);
    match git(repo, &["show", &format!("HEAD:{caminho}")]) {
        Ok(conteudo) => {
            // Faz parse básico do compose para extrair imagens dos serviços
            // Formato: services:
            //   nome:
            //     image: nginx:1.27
            let mut imagens = HashMap::new();
            let mut servico_atual = String::new();
            for linha in conteudo.lines() {
                let trimmed = linha.trim();
                if trimmed.ends_with(':') && !trimmed.starts_with('#') {
                    let nome_potencial = trimmed.trim_end_matches(':');
                    if !nome_potencial.contains('"') && !nome_potencial.is_empty() {
                        servico_atual = nome_potencial.to_string();
                    }
                } else if trimmed.starts_with("image:") && !servico_atual.is_empty() {
                    if let Some(img) = trimmed.strip_prefix("image:") {
                        imagens.insert(servico_atual.clone(), img.trim().to_string());
                    }
                }
            }
            if !imagens.is_empty() {
                Some(imagens)
            } else {
                Some(HashMap::new())
            }
        }
        Err(_) => None,
    }
}

/// Resposta completa de /api/apps/{name}/gitops.
pub async fn gitops(
    nome: &str,
    docker: Option<&bollard::Docker>,
    catalog: &crate::catalog::Catalog,
    lan_ip: &str,
) -> Result<Value, (u16, String)> {
    // Validação do nome
    if !nome_valido(nome) {
        return Err((400, "Nome de app inválido".to_string()));
    }

    let repo = clone_apps::caminho();
    let repo_sincronizado = repo.join(".git").exists();
    let pasta_existe = repo_sincronizado && repo.join(versao_do_app::APPS_DIR).join(nome).join("docker-compose.yml").exists();

    // Busca containers do Docker
    let mut containers = Vec::new();
    let mut container_rodando: Option<Value> = None;
    if let Some(d) = docker {
        // Usa containers_view como em list_containers
        match crate::containers_view::lista_ao_vivo(d, catalog, lan_ip).await {
            Ok(lista) => {
                container_rodando = lista
                    .iter()
                    .find(|c| c.get("name").and_then(Value::as_str) == Some(nome))
                    .cloned();
                containers = lista;
            }
            Err(_) => {}
        }
    }

    // Filtra membros (containers do mesmo projeto)
    let members: Vec<Value> = containers
        .iter()
        .filter(|c| c.get("project").and_then(Value::as_str) == Some(nome))
        .cloned()
        .collect();

    // Se o container rodando não está em members, adiciona
    let mut members = members;
    if let Some(ref cr) = container_rodando {
        if !members.iter().any(|m| m.get("name") == cr.get("name")) {
            members.push(cr.clone());
        }
    }

    // Monta recursos (containers com papéis)
    let resources: Vec<Value> = members
        .iter()
        .map(|c| {
            json!({
                "name": c.get("name").and_then(Value::as_str).unwrap_or(""),
                "image": c.get("image").and_then(Value::as_str).unwrap_or(""),
                "status": c.get("status").and_then(Value::as_str).unwrap_or("unknown"),
                "role": "main"  // TODO: implementar app_control.container_role quando disponível
            })
        })
        .collect();

    // Git: commits e status
    let mut commits_lista = Vec::new();
    if repo_sincronizado {
        commits_lista = lista_commits(&repo, nome, 10);
    }

    // Drift: comparação do compose com o que roda
    let imagens = if repo_sincronizado && pasta_existe {
        imagens_do_compose(&repo, nome)
    } else {
        None
    };

    let estado_drift = gitops_drift::Estado {
        nome,
        repo_sincronizado,
        pasta_existe,
        implantando: false, // TODO: verificar se está em deploy
        container: container_rodando.as_ref(),
        imagens,
    };
    let drift = gitops_drift::drift(&estado_drift);

    // Constrói resposta
    Ok(json!({
        "app": nome,
        "data_warning": null,  // TODO: implementar _data_warning quando volumes estiverem disponíveis
        "git": {
            "configured": std::env::var("GIT_REPO_URL").is_ok(),
            "synced": repo_sincronizado,
            "branch": std::env::var("GIT_BRANCH").unwrap_or_else(|_| "main".to_string()),
            "app_path": format!("{}/{}", versao_do_app::APPS_DIR, nome),
            "app_exists": pasta_existe,
            "last_commit": commits_lista.first().cloned(),
            "error": "",
        },
        "runtime": container_rodando,
        "containers": resources,
        "drift": drift,
        "timeline": {
            "commits": commits_lista,
            "activity": []  // TODO: implementar busca de activity quando houver integração com histórico
        },
        "last_deploy": null,  // TODO: implementar busca do último deploy
        "backup": {
            "frequency": "off",
            "last": null,
            "last_ok": null
        }
    }))
}
