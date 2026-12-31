//! Página pública de status do Uptime Kuma. Sem chave: a própria página já é pública.
//!
//! Porta de app/uptime_kuma.py. Lê a configuração e os batimentos da página e guarda
//! por 60 segundos.

use serde::Serialize;
use serde_json::Value;
use std::collections::HashMap;
use std::sync::Mutex;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const FRESH: Duration = Duration::from_secs(60);
const TIMEOUT: Duration = Duration::from_secs(8);
const MAX_CACHED: usize = 50;

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Monitor {
    pub name: String,
    pub status: String,
    pub uptime: Option<f64>,
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct KumaView {
    pub title: String,
    pub monitors: Vec<Monitor>,
    /// Quando a página foi lida (epoch), como o Python devolve.
    pub at: f64,
}

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

#[derive(Debug)]
pub struct KumaError(pub String);

struct Cached {
    at: Instant,
    view: KumaView,
}

static CACHE: Mutex<Option<HashMap<String, Cached>>> = Mutex::new(None);

/// Código do batimento para o texto que o painel mostra.
pub fn status_name(code: Option<i64>) -> &'static str {
    match code {
        Some(0) => "down",
        Some(1) => "up",
        Some(2) => "pending",
        Some(3) => "maintenance",
        _ => "unknown",
    }
}

/// Endereços da API de configuração e de batimentos, a partir do endereço da página.
/// Exige `/status/` no caminho, como a versão Python.
pub fn api_urls(page: &str) -> Result<(String, String), KumaError> {
    let url = url::Url::parse(page).map_err(|_| KumaError("O endereço precisa ser de uma página de status, com /status/ no caminho.".into()))?;
    let path = url.path().to_string();
    let prefix = "/status/";
    let Some(idx) = path.find(prefix) else {
        return Err(KumaError("O endereço precisa ser de uma página de status, com /status/ no caminho.".into()));
    };
    let slug = path[idx + prefix.len()..].trim_matches('/').split('/').next().unwrap_or("");
    if slug.is_empty() {
        return Err(KumaError("Falta o nome da página de status no endereço.".into()));
    }
    let mut authority = String::new();
    if !url.username().is_empty() {
        authority.push_str(url.username());
        if let Some(pw) = url.password() {
            authority.push(':');
            authority.push_str(pw);
        }
        authority.push('@');
    }
    authority.push_str(url.host_str().unwrap_or(""));
    if let Some(port) = url.port() {
        authority.push_str(&format!(":{port}"));
    }
    let base = format!("{}://{}/api/status-page", url.scheme(), authority);
    Ok((format!("{base}/{slug}"), format!("{base}/heartbeat/{slug}")))
}

/// Monta a visão a partir da configuração e dos batimentos, como a versão Python.
pub fn build_view(config: &Value, beats: &Value) -> KumaView {
    let empty = serde_json::Map::new();
    let heartbeats = beats.get("heartbeatList").and_then(Value::as_object).unwrap_or(&empty);
    let uptime = beats.get("uptimeList").and_then(Value::as_object).unwrap_or(&empty);
    let mut monitors = Vec::new();
    let groups = config.get("publicGroupList").and_then(Value::as_array).cloned().unwrap_or_default();
    for group in &groups {
        let list = group.get("monitorList").and_then(Value::as_array).cloned().unwrap_or_default();
        for m in &list {
            let key = match m.get("id") {
                Some(Value::String(s)) => s.clone(),
                Some(v) => v.to_string(),
                None => "None".to_string(),
            };
            let last_code = heartbeats
                .get(&key)
                .and_then(Value::as_array)
                .and_then(|beats| beats.last())
                .and_then(|b| b.get("status"))
                .and_then(Value::as_i64);
            let ratio = uptime.get(&format!("{key}_24")).and_then(Value::as_f64);
            let name: String = m.get("name").and_then(Value::as_str).unwrap_or("").chars().take(120).collect();
            monitors.push(Monitor {
                name,
                status: status_name(last_code).to_string(),
                uptime: ratio.map(|r| (r * 100.0 * 100.0).round() / 100.0),
            });
        }
    }
    let title: String = config
        .get("config")
        .and_then(|c| c.get("title"))
        .and_then(Value::as_str)
        .unwrap_or("Status")
        .chars()
        .take(120)
        .collect();
    monitors.truncate(50);
    KumaView { title, monitors, at: now() }
}

async fn get_json(client: &reqwest::Client, url: &str) -> Result<Value, KumaError> {
    let fail = || KumaError("A página de status não respondeu. Confira o endereço e a internet do servidor.".into());
    let resp = client.get(url).send().await.map_err(|_| fail())?;
    let resp = resp.error_for_status().map_err(|_| fail())?;
    resp.json::<Value>().await.map_err(|_| fail())
}

async fn read(page: &str) -> Result<KumaView, KumaError> {
    let (config_url, beats_url) = api_urls(page)?;
    let client = reqwest::Client::builder()
        .timeout(TIMEOUT)
        .redirect(reqwest::redirect::Policy::limited(3))
        .build()
        .map_err(|_| KumaError("A página de status não respondeu. Confira o endereço e a internet do servidor.".into()))?;
    let config = get_json(&client, &config_url).await?;
    let beats = get_json(&client, &beats_url).await?;
    Ok(build_view(&config, &beats))
}

/// Visão da página de status, com cache de 60 segundos.
pub async fn status(page: &str) -> Result<KumaView, KumaError> {
    {
        let guard = CACHE.lock().unwrap();
        if let Some(hit) = guard.as_ref().and_then(|m| m.get(page)) {
            if hit.at.elapsed() < FRESH {
                return Ok(hit.view.clone());
            }
        }
    }
    let view = read(page).await?;
    let mut guard = CACHE.lock().unwrap();
    let map = guard.get_or_insert_with(HashMap::new);
    if map.len() >= MAX_CACHED {
        if let Some(k) = map.keys().next().cloned() {
            map.remove(&k);
        }
    }
    map.insert(page.to_string(), Cached { at: Instant::now(), view: view.clone() });
    Ok(view)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn monta_os_endereços_da_api() {
        let (cfg, beats) = api_urls("https://kuma.exemplo.com/status/geral/").unwrap();
        assert_eq!(cfg, "https://kuma.exemplo.com/api/status-page/geral");
        assert_eq!(beats, "https://kuma.exemplo.com/api/status-page/heartbeat/geral");
    }

    #[test]
    fn inclui_porta_do_endereco() {
        let (cfg, _) = api_urls("http://10.0.0.5:3001/status/pub").unwrap();
        assert_eq!(cfg, "http://10.0.0.5:3001/api/status-page/pub");
    }

    #[test]
    fn recusa_endereco_sem_status_ou_sem_nome() {
        assert!(api_urls("https://kuma.exemplo.com/outra/coisa").is_err());
        assert!(api_urls("https://kuma.exemplo.com/status/").is_err());
    }

    #[test]
    fn traduz_status_e_arredonda_uptime() {
        assert_eq!(status_name(Some(1)), "up");
        assert_eq!(status_name(Some(3)), "maintenance");
        assert_eq!(status_name(Some(9)), "unknown");
        assert_eq!(status_name(None), "unknown");
    }

    #[test]
    fn monta_a_visao_com_o_ultimo_batimento() {
        let config = json!({
            "config": {"title": "Serviços"},
            "publicGroupList": [{"monitorList": [{"id": 7, "name": "Site"}, {"id": 8, "name": "Banco"}]}]
        });
        let beats = json!({
            "heartbeatList": {"7": [{"status": 0}, {"status": 1}], "8": []},
            "uptimeList": {"7_24": 0.998765}
        });
        let v = build_view(&config, &beats);
        assert_eq!(v.title, "Serviços");
        assert_eq!(v.monitors[0], Monitor { name: "Site".into(), status: "up".into(), uptime: Some(99.88) });
        assert_eq!(v.monitors[1], Monitor { name: "Banco".into(), status: "unknown".into(), uptime: None });
    }
}
