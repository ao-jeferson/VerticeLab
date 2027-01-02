//! GET /api/apps/{nome}/versions, igual a app/main.py::app_versions. Só lê o clone que já existe:
//! o _ensure_apps_repo do Python (que baixa o repositório) fica no Python, e a rota segue pendente por isso.

use std::path::Path;
use std::process::Command;

use bollard::Docker;
use serde_json::{json, Value};

use crate::catalog::Catalog;
use crate::versao_do_app::{self, Versao};
use crate::{clone_apps, coleta_app, dados_risco, recursos_app, versao_detalhe};



/// Mesma regra de CONTAINER_NAME_RE do Python: ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,126}$
pub fn nome_valido(nome: &str) -> bool {
    !nome.is_empty()
        && nome.len() <= 127
        && nome.as_bytes()[0].is_ascii_alphanumeric()
        && nome.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'))
}

/// Apps publicados em Git: PUBLISH_ID_RE do Python, apenas lowercase: [a-z0-9][a-z0-9._-]{0,80}
pub fn publish_id_valido(nome: &str) -> bool {
    let b = nome.as_bytes();
    !b.is_empty()
        && b.len() <= 81
        && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
        && nome.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, b'.' | b'_' | b'-'))
}

fn git(repo: &Path, args: &[&str]) -> Result<String, String> {
    let saida = Command::new("git").arg("-C").arg(repo).args(args).output().map_err(|e| e.to_string())?;
    if !saida.status.success() {
        return Err(String::from_utf8_lossy(&saida.stderr).trim().to_string());
    }
    Ok(String::from_utf8_lossy(&saida.stdout).trim_matches('\n').to_string())
}

fn caminho_do_compose(nome: &str) -> String {
    format!("{}/{nome}/docker-compose.yml", crate::versao_do_app::APPS_DIR)
}

/// Compose do app no commit dado (git show sha:caminho), como _run_git no Python.
fn compose_em(repo: &Path, sha: &str, nome: &str) -> Result<String, String> {
    git(repo, &["show", &format!("{sha}:{}", caminho_do_compose(nome))])
}

/// Montagens publicadas no arquivo da árvore de trabalho (_published_mounts).
fn montagens_publicadas(repo: &Path, nome: &str) -> Vec<(String, String)> {
    std::fs::read_to_string(repo.join(caminho_do_compose(nome)))
        .map(|texto| dados_risco::montagens(&texto, nome))
        .unwrap_or_default()
}

/// Risco de trocar para esta versão (_version_risk): só para app curado com volumes no catálogo.
pub(crate) fn risco_da_versao(repo: &Path, nome: &str, sha: &str, volumes: &[String], em_uso: bool) -> Result<Value, String> {
    if volumes.is_empty() {
        return Ok(Value::Null);
    }
    let destino = dados_risco::montagens(&compose_em(repo, sha, nome)?, nome);
    Ok(dados_risco::version_risk(volumes, &montagens_publicadas(repo, nome), &destino, em_uso).unwrap_or(Value::Null))
}

/// Detalhe da versão (_version_detail): quem, de onde, imagens e o que mudou desde a anterior.
fn detalhe_da_versao(repo: &Path, nome: &str, versao: &Versao, anterior: Option<&Versao>, git_user_name: &str) -> Result<Value, String> {
    let texto = compose_em(repo, &versao.sha, nome)?;
    let antiga = match anterior {
        Some(a) => Some(compose_em(repo, &a.sha, nome)?),
        None => None,
    };
    let registro = json!({"sha": versao.sha, "subject": versao.subject, "author": versao.author, "body": versao.body});
    Ok(versao_detalhe::detalhe(&registro, &texto, antiga.as_deref(), git_user_name))
}

/// Imagens em uso do app, uma por serviço, na ordem dos contêineres como no dict do Python (_running_refs).
/// Docker sem resposta vira lista vazia.
async fn em_execucao(docker: &Docker, nome: &str) -> Vec<Value> {
    let containers = coleta_app::contineres(docker).await.unwrap_or_default();
    let imagens = coleta_app::imagens(docker, &containers, nome).await.unwrap_or_default();
    let mut ordem: Vec<String> = Vec::new();
    for c in containers.iter().filter(|c| crate::app_folders::app_of(c) == nome) {
        let servico = crate::app_folders::service_of(c);
        if imagens.contains_key(&servico) && !ordem.contains(&servico) {
            ordem.push(servico);
        }
    }
    ordem
        .into_iter()
        .map(|servico| {
            let referencia = imagens.get(&servico).and_then(Value::as_str).unwrap_or("");
            let imagem = referencia.split('@').next().unwrap_or("");
            let digest = referencia.split_once('@').map(|(_, d)| d).unwrap_or("");
            json!({"service": servico, "image": imagem, "digest": digest})
        })
        .collect()
}

/// O contêiner do app existe pelo nome (_container_exists). Sem Docker, conta como ausente.
pub(crate) async fn contenier_existe(docker: Option<&Docker>, nome: &str) -> bool {
    let Some(docker) = docker else { return false };
    let Ok(containers) = coleta_app::contineres(docker).await else { return false };
    let alvo = format!("/{nome}");
    containers
        .iter()
        .any(|c| c.get("Names").and_then(Value::as_array).is_some_and(|nomes| nomes.iter().any(|n| n.as_str() == Some(alvo.as_str()))))
}

/// Resposta de /api/apps/{nome}/versions. Erro: (status HTTP, mensagem).
pub async fn versoes(repo: &Path, nome: &str, catalogo: &Catalog, docker: Option<&Docker>, git_user_name: &str) -> Result<Value, (u16, String)> {
    if !publish_id_valido(nome) {
        return Err((400, "Nome de app inválido.".into()));
    }
    if !clone_apps::pronto(repo) {
        return Err((409, "Repositório de apps ainda não configurado.".into()));
    }
    let caminho = caminho_do_compose(nome);
    let lista = versao_do_app::app_versions(repo, &caminho).map_err(|e| (502, e))?;
    if lista.is_empty() {
        return Err((404, "App sem histórico no Git.".into()));
    }
    let pos = versao_do_app::app_position(repo, &caminho, &lista).map_err(|e| (502, e))?;
    let head = git(repo, &["rev-parse", &format!("HEAD:{caminho}")]).map_err(|e| (502, e))?;
    let exato = lista[pos].blob == head;
    let em_uso = contenier_existe(docker, nome).await;
    let volumes: Vec<String> = recursos_app::volumes_do_app(&catalogo.entrada(nome))
        .as_array()
        .map(|v| v.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();

    let mut versoes = Vec::with_capacity(lista.len());
    for (i, versao) in lista.iter().enumerate() {
        let risco = risco_da_versao(repo, nome, &versao.sha, &volumes, em_uso).map_err(|e| (502, e))?;
        let anterior = lista.get(i + 1);
        let detalhe = detalhe_da_versao(repo, nome, versao, anterior, git_user_name).map_err(|e| (502, e))?;
        let mut item = serde_json::Map::new();
        item.insert("sha".into(), json!(versao.sha));
        item.insert("at".into(), json!(versao.at));
        item.insert("subject".into(), json!(versao.subject));
        item.insert("current".into(), json!(exato && i == pos));
        item.insert("pinned".into(), json!(!exato && i == pos));
        item.insert("data_risk".into(), risco);
        if let Value::Object(campos) = detalhe {
            item.extend(campos);
        }
        versoes.push(Value::Object(item));
    }

    let em_execucao = match docker {
        Some(d) => em_execucao(d, nome).await,
        None => Vec::new(),
    };
    Ok(json!({
        "versions": versoes,
        "running": em_execucao,
        "can_back": pos + 1 < lista.len(),
        "can_forward": pos > 0,
    }))
}

#[cfg(test)]
mod paridade {
    use super::*;
    use std::process::Command;

    fn run_git(args: &[&str], cwd: &Path) -> String {
        let output = Command::new("git")
            .arg("-C")
            .arg(cwd)
            .args(args)
            .output()
            .expect("git failed");
        String::from_utf8_lossy(&output.stdout).trim().to_string()
    }

    fn setup_temp_repo() -> std::path::PathBuf {
        use std::sync::atomic::{AtomicU32, Ordering};
        static COUNTER: AtomicU32 = AtomicU32::new(0);
        let id = COUNTER.fetch_add(1, Ordering::SeqCst);
        let temp = std::env::temp_dir().join(format!("vl-apps-test-{}-{}", std::process::id(), id));
        let _ = std::fs::remove_dir_all(&temp);
        std::fs::create_dir_all(&temp).unwrap();

        run_git(&["init"], &temp);
        run_git(&["config", "user.email", "test@test.com"], &temp);
        run_git(&["config", "user.name", "Test"], &temp);

        let app_dir = temp.join("App").join("myapp");
        std::fs::create_dir_all(&app_dir).expect("falhou ao criar app_dir");
        let compose_path = app_dir.join("docker-compose.yml");
        std::fs::write(&compose_path, "version: '3'\nservices:\n  web:\n    image: nginx:latest\n").unwrap();

        run_git(&["add", "."], &temp);
        run_git(&["commit", "-m", "feat(app): myapp v1"], &temp);

        std::fs::write(&compose_path, "version: '3'\nservices:\n  web:\n    image: nginx:1.19\n").unwrap();
        run_git(&["add", "."], &temp);
        run_git(&["commit", "-m", "feat(app): myapp v2"], &temp);

        temp
    }

    #[test]
    fn compose_valido() {
        let repo = setup_temp_repo();
        let catalogo = Catalog { apps: Vec::new(), ids_icone: std::collections::HashSet::new() };
        let resultado = crate::apps_compose::compose(&repo, "myapp", &catalogo, "example.com");
        assert!(resultado.is_ok());
        let valor = resultado.unwrap();
        assert_eq!(valor["app"], "myapp");
        assert!(valor["compose"].is_string());
        assert!(valor["port"].is_number());
        let _ = std::fs::remove_dir_all(&repo);
    }

    #[test]
    fn compose_inexistente() {
        let repo = setup_temp_repo();
        let catalogo = Catalog { apps: Vec::new(), ids_icone: std::collections::HashSet::new() };
        let resultado = crate::apps_compose::compose(&repo, "nonexistent", &catalogo, "example.com");
        assert!(resultado.is_err());
        if let Err((status, _)) = resultado {
            assert_eq!(status, 404);
        }
        let _ = std::fs::remove_dir_all(&repo);
    }

    #[test]
    fn compose_nome_invalido() {
        let repo = setup_temp_repo();
        let catalogo = Catalog { apps: Vec::new(), ids_icone: std::collections::HashSet::new() };
        let resultado = crate::apps_compose::compose(&repo, "INVALID", &catalogo, "example.com");
        assert!(resultado.is_err());
        if let Err((status, _)) = resultado {
            assert_eq!(status, 400);
        }
        let _ = std::fs::remove_dir_all(&repo);
    }

    #[test]
    fn diff_valido() {
        let repo = setup_temp_repo();
        let commit = run_git(&["rev-parse", "HEAD~1"], &repo);
        let resultado = crate::apps_diff::diff(&repo, "myapp", &commit, false);
        assert!(resultado.is_ok());
        let valor = resultado.unwrap();
        assert_eq!(valor["app"], "myapp");
        assert!(valor["diff"].is_string());
        let _ = std::fs::remove_dir_all(&repo);
    }

    #[test]
    fn diff_commit_invalido() {
        let repo = setup_temp_repo();
        let resultado = crate::apps_diff::diff(&repo, "myapp", "abc", false);
        assert!(resultado.is_err());
        if let Err((status, _)) = resultado {
            assert_eq!(status, 400);
        }
        let _ = std::fs::remove_dir_all(&repo);
    }
}
