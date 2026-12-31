//! Última versão publicada de um repositório do GitHub, para o widget do Início.
//!
//! Porta de app/github_release.py. O token é opcional e vem de quem chama, lido de
//! Chaves e credenciais. Sem ele, repositórios públicos usam o limite anônimo.
//! Guarda por 15 minutos; o navegador nunca fala com o GitHub.

use serde::Serialize;
use serde_json::Value;
use std::collections::HashMap;
use std::sync::Mutex;
use std::time::{Duration, Instant};

const RELEASE_URL: &str = "https://api.github.com/repos/{}/releases/latest";
const FRESH: Duration = Duration::from_secs(15 * 60);
const MAX_CACHED: usize = 100;

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Release {
    pub tag: String,
    pub name: String,
    pub published_at: Option<String>,
    pub url: String,
    pub prerelease: bool,
}

#[derive(Debug)]
pub struct GithubError(pub String);

struct Cached {
    at: Instant,
    data: Release,
}

static CACHE: Mutex<Option<HashMap<String, Cached>>> = Mutex::new(None);

/// Dono: letras e números, com hífen no meio, até 39 caracteres.
fn valid_owner(s: &str) -> bool {
    let b = s.as_bytes();
    (1..=39).contains(&b.len())
        && b[0].is_ascii_alphanumeric()
        && b.iter().all(|c| c.is_ascii_alphanumeric() || *c == b'-')
}

/// Repositório: começa com letra, número ou `_`; até 100 caracteres no total.
fn valid_repo(s: &str) -> bool {
    let b = s.as_bytes();
    (1..=100).contains(&b.len())
        && (b[0].is_ascii_alphanumeric() || b[0] == b'_')
        && b.iter().all(|c| c.is_ascii_alphanumeric() || matches!(c, b'_' | b'.' | b'-'))
}

/// Aceita `dono/repositório`, ignorando espaços e barras nas pontas. Erro vai para o usuário.
pub fn check_repo(raw: &str) -> Result<String, String> {
    let value = raw.trim().trim_matches('/');
    let parts: Vec<&str> = value.split('/').collect();
    let ok = parts.len() == 2 && valid_owner(parts[0]) && valid_repo(parts[1]) && !value.ends_with(".git");
    if ok {
        Ok(value.to_string())
    } else {
        Err("Use o formato dono/repositório, por exemplo: verticelab/VerticeLab.".into())
    }
}

/// Converte a resposta do GitHub no que o widget mostra.
pub fn to_release(raw: &Value) -> Release {
    let tag = raw.get("tag_name").and_then(Value::as_str).unwrap_or("").to_string();
    let name = raw
        .get("name")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| tag.clone());
    Release {
        tag,
        name,
        published_at: raw.get("published_at").and_then(Value::as_str).map(str::to_string),
        url: raw.get("html_url").and_then(Value::as_str).unwrap_or("").to_string(),
        prerelease: raw.get("prerelease").and_then(Value::as_bool).unwrap_or(false),
    }
}

/// Última versão do repositório `repo` (dono/nome), com cache de 15 minutos.
pub async fn latest(repo: &str, token: Option<&str>) -> Result<Release, GithubError> {
    let repo = check_repo(repo).map_err(GithubError)?;
    if let Some((hit, true)) = cache_get(&repo) {
        return Ok(hit);
    }
    let stale = cache_get(&repo).map(|(data, _)| data);
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(8))
        .build()
        .map_err(|_| unreachable_error())?;
    let mut req = client
        .get(RELEASE_URL.replace("{}", &repo))
        .header("Accept", "application/vnd.github+json")
        .header("X-GitHub-Api-Version", "2022-11-28");
    if let Some(t) = token.map(str::trim).filter(|t| !t.is_empty()) {
        req = req.bearer_auth(t);
    }
    let resp = match req.send().await {
        Ok(resp) => resp,
        // Sem resposta, a última leitura serve, como no Python.
        Err(_) => return stale.ok_or_else(unreachable_error),
    };
    match resp.status().as_u16() {
        404 => return Err(GithubError("O GitHub não tem versão publicada neste repositório, ou ele é privado.".into())),
        403 | 429 => {
            return Err(GithubError(
                "O GitHub limitou as consultas agora. Tente mais tarde ou cadastre um token em Chaves e credenciais.".into(),
            ))
        }
        _ => {}
    }
    let raw: Value = match resp.error_for_status() {
        Ok(ok) => match ok.json().await {
            Ok(raw) => raw,
            Err(_) => return stale.ok_or_else(unreachable_error),
        },
        Err(_) => return stale.ok_or_else(unreachable_error),
    };
    let data = to_release(&raw);
    cache_put(&repo, data.clone());
    Ok(data)
}

fn unreachable_error() -> GithubError {
    GithubError("O GitHub não respondeu. Confira a internet do servidor.".into())
}

/// (versão, ainda fresca?) — a versão velha serve de reserva sem rede.
fn cache_get(repo: &str) -> Option<(Release, bool)> {
    let guard = CACHE.lock().unwrap();
    let hit = guard.as_ref()?.get(repo)?;
    Some((hit.data.clone(), hit.at.elapsed() < FRESH))
}

fn cache_put(repo: &str, data: Release) {
    let mut guard = CACHE.lock().unwrap();
    let map = guard.get_or_insert_with(HashMap::new);
    if map.len() >= MAX_CACHED {
        map.clear();
    }
    map.insert(repo.to_string(), Cached { at: Instant::now(), data });
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn aceita_dono_e_repositorio() {
        assert_eq!(check_repo(" /verticelab/VerticeLab/ ").unwrap(), "verticelab/VerticeLab");
        assert_eq!(check_repo("a-b/_x.y-z").unwrap(), "a-b/_x.y-z");
    }

    #[test]
    fn recusa_formatos_invalidos() {
        for bad in ["sem-barra", "a/b/c", "-dono/repo", "dono/.oculto", "dono/x.git", "", "dono/", "/"] {
            assert!(check_repo(bad).is_err(), "deveria recusar {bad:?}");
        }
        let longo = format!("{}/x", "a".repeat(40));
        assert!(check_repo(&longo).is_err());
    }

    #[test]
    fn usa_o_nome_da_tag_quando_nao_ha_nome() {
        let r = to_release(&json!({"tag_name": "v4.9.5", "name": "", "published_at": "2026-12-29T10:00:00Z", "html_url": "https://x", "prerelease": false}));
        assert_eq!(r.name, "v4.9.5");
        assert_eq!(r.published_at.as_deref(), Some("2026-12-29T10:00:00Z"));
        assert!(!r.prerelease);
    }

    #[test]
    fn campos_ausentes_viram_vazio_ou_falso() {
        let r = to_release(&json!({}));
        assert_eq!(r.tag, "");
        assert_eq!(r.name, "");
        assert_eq!(r.published_at, None);
        assert_eq!(r.url, "");
        assert!(!r.prerelease);
    }
}
