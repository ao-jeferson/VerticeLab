//! Tarefas abertas de um projeto do Vikunja, para o widget do Início.
//!
//! Porta de app/vikunja.py. O token vem de quem chama, lido de Chaves e credenciais.
//! Guarda por 5 minutos; o navegador nunca fala com o Vikunja.

use serde::Serialize;
use serde_json::Value;
use std::collections::HashMap;
use std::sync::Mutex;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const FRESH: Duration = Duration::from_secs(5 * 60);
const MAX_CACHED: usize = 50;
pub const MAX_TASKS: usize = 10;

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Task {
    pub title: String,
    pub due: Option<String>,
    pub link: String,
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct TaskList {
    pub tasks: Vec<Task>,
    /// Quando as tarefas foram lidas (epoch), como o Python devolve.
    pub at: f64,
}

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

#[derive(Debug)]
pub struct VikunjaError(pub String);

struct Cached {
    at: Instant,
    view: TaskList,
}

static CACHE: Mutex<Option<HashMap<String, Cached>>> = Mutex::new(None);

/// Endereço do projeto (`https://servidor/projects/ID`) → (base, id do projeto).
pub fn parse_project(raw: &str) -> Result<(String, String), VikunjaError> {
    let msg = || VikunjaError("Informe o endereço de um projeto do Vikunja, como https://servidor/projects/3.".into());
    let url = url::Url::parse(raw).map_err(|_| msg())?;
    if url.scheme() != "http" && url.scheme() != "https" {
        return Err(msg());
    }
    let project = find_project_id(url.path()).ok_or_else(msg)?;
    let mut base = format!("{}://{}", url.scheme(), url.host_str().unwrap_or(""));
    if let Some(port) = url.port() {
        base.push_str(&format!(":{port}"));
    }
    Ok((base, project))
}

/// Primeiro `/projects/<dígitos>` do caminho, como a busca por regex da versão Python.
fn find_project_id(path: &str) -> Option<String> {
    let mut rest = path;
    while let Some(idx) = rest.find("/projects/") {
        let after = &rest[idx + "/projects/".len()..];
        let digits: String = after.chars().take_while(|c| c.is_ascii_digit()).collect();
        if !digits.is_empty() {
            return Some(digits);
        }
        rest = after;
    }
    None
}

/// O Vikunja manda 0001-01-01 para tarefa sem prazo.
pub fn due_text(value: Option<&Value>) -> Option<String> {
    let text = match value {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(v) => v.to_string(),
    };
    if text.is_empty() || text.starts_with("0001") {
        None
    } else {
        Some(text.chars().take(10).collect())
    }
}

/// Converte a lista crua da API na visão do widget, no máximo `MAX_TASKS`.
pub fn to_view(base: &str, raw: &[Value]) -> TaskList {
    let tasks = raw
        .iter()
        .take(MAX_TASKS)
        .map(|t| {
            let title: String = t.get("title").and_then(Value::as_str).unwrap_or("").chars().take(200).collect();
            let id = match t.get("id") {
                Some(Value::Null) | None => "None".to_string(),
                Some(Value::String(s)) => s.clone(),
                Some(v) => v.to_string(),
            };
            Task {
                title,
                due: due_text(t.get("due_date")),
                link: format!("{base}/tasks/{id}"),
            }
        })
        .collect();
    TaskList { tasks, at: now() }
}

/// Tarefas abertas do projeto, com cache de 5 minutos. O token é obrigatório.
pub async fn tasks(url: &str, token: Option<&str>) -> Result<TaskList, VikunjaError> {
    let (base, project) = parse_project(url)?;
    if let Some(hit) = cache_get(url) {
        if hit.1 {
            return Ok(hit.0);
        }
    }
    let stale = cache_get(url).map(|(view, _)| view);
    let token = token
        .map(str::trim)
        .filter(|t| !t.is_empty())
        .ok_or_else(|| VikunjaError("Configure o token do Vikunja em Configurações > Variáveis > Chaves e credenciais, com o nome vikunja_token.".into()))?;
    let unreachable = || VikunjaError("O Vikunja não respondeu. Confira a internet do servidor.".into());
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(8))
        .build()
        .map_err(|_| unreachable())?;
    let resp = match client
        .get(format!("{base}/api/v1/projects/{project}/tasks"))
        .query(&[("filter", "done = false"), ("per_page", "10")])
        .bearer_auth(token)
        .send()
        .await
    {
        Ok(resp) => resp,
        // Sem resposta, a última leitura serve, como no Python.
        Err(_) => return stale.ok_or_else(unreachable),
    };
    match resp.status().as_u16() {
        401 | 403 => {
            return Err(VikunjaError("O Vikunja recusou o token. Confira o vikunja_token em Chaves e credenciais.".into()))
        }
        404 => return Err(VikunjaError("Projeto não encontrado no Vikunja.".into())),
        _ => {}
    }
    let raw: Vec<Value> = match resp.error_for_status() {
        Ok(ok) => match ok.json().await {
            Ok(raw) => raw,
            Err(_) => return stale.ok_or_else(unreachable),
        },
        Err(_) => return stale.ok_or_else(unreachable),
    };
    let view = to_view(&base, &raw);
    cache_put(url, view.clone());
    Ok(view)
}

/// (visão, ainda fresca?) — a visão velha serve de reserva sem rede.
fn cache_get(url: &str) -> Option<(TaskList, bool)> {
    let guard = CACHE.lock().unwrap();
    let hit = guard.as_ref()?.get(url)?;
    Some((hit.view.clone(), hit.at.elapsed() < FRESH))
}

fn cache_put(url: &str, view: TaskList) {
    let mut guard = CACHE.lock().unwrap();
    let map = guard.get_or_insert_with(HashMap::new);
    if map.len() >= MAX_CACHED {
        if let Some(k) = map.keys().next().cloned() {
            map.remove(&k);
        }
    }
    map.insert(url.to_string(), Cached { at: Instant::now(), view });
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn lê_o_endereço_do_projeto() {
        let (base, id) = parse_project("https://vik.exemplo.com:8443/projects/3").unwrap();
        assert_eq!(base, "https://vik.exemplo.com:8443");
        assert_eq!(id, "3");
    }

    #[test]
    fn recusa_endereco_que_nao_e_projeto() {
        assert!(parse_project("https://vik.exemplo.com/tasks/3").is_err());
        assert!(parse_project("ftp://vik.exemplo.com/projects/3").is_err());
        assert!(parse_project("https://vik.exemplo.com/projects/abc").is_err());
    }

    #[test]
    fn prazo_zerado_vira_sem_prazo() {
        assert_eq!(due_text(Some(&json!("0001-01-01T00:00:00Z"))), None);
        assert_eq!(due_text(None), None);
        assert_eq!(due_text(Some(&json!("2026-12-31T18:00:00Z"))), Some("2026-12-31".into()));
    }

    #[test]
    fn monta_a_visao_com_limite_e_link() {
        let raw: Vec<Value> = (1..=12).map(|i| json!({"id": i, "title": format!("T{i}"), "due_date": null})).collect();
        let view = to_view("https://vik.exemplo.com", &raw);
        assert_eq!(view.tasks.len(), MAX_TASKS);
        assert_eq!(view.tasks[0].link, "https://vik.exemplo.com/tasks/1");
        assert_eq!(view.tasks[0].due, None);
    }
}
