//! Conexões com provedores de IA (leitura e checagem), porta de app/ai_connections.py e ai_providers.py.
//! Lê <dados>/ai-connections.json e <dados>/ai-keys.json (os mesmos do Python, no volume compartilhado).
//! O estado (ligado, indisponível, sem resposta, recusada) fica em memória, como no Python, e um laço
//! de fundo refaz a checagem de cada conexão vencida. Gravar continua no Python. A chave nunca sai.

use serde_json::{json, Map, Value};
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

pub const MAX_CONEXOES: usize = 8;
const CHECK_INTERVAL: f64 = 60.0;
const RETRY_MAX: f64 = 900.0;
const TICK: u64 = 15;
const ANTHROPIC_BASE: &str = "https://api.anthropic.com";
const ANTHROPIC_VERSION: &str = "2023-06-01";
pub const LIGADO: &str = "ligado";
const INDISPONIVEL: &str = "indisponivel";
const SEM_RESPOSTA: &str = "sem_resposta";
const RECUSADA: &str = "recusada";

#[derive(Clone)]
struct Estado {
    state: String,
    detail: String,
    checked_at: String,
    models: Vec<String>,
    failures: u32,
    next_at: f64,
}

fn status() -> &'static Mutex<HashMap<String, Estado>> {
    static S: OnceLock<Mutex<HashMap<String, Estado>>> = OnceLock::new();
    S.get_or_init(|| Mutex::new(HashMap::new()))
}

fn dados() -> PathBuf {
    PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()))
}

fn le_json(caminho: PathBuf) -> Value {
    std::fs::read_to_string(caminho)
        .ok()
        .and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .unwrap_or(Value::Null)
}

/// Conexões salvas, como o Python lê (lista vazia se o arquivo não existe ou é inválido).
pub fn conexoes() -> Vec<Value> {
    le_json(dados().join("ai-connections.json"))
        .get("connections")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default()
}

fn chaves() -> Map<String, Value> {
    le_json(dados().join("ai-keys.json")).as_object().cloned().unwrap_or_default()
}

fn agora_iso() -> String {
    chrono::Utc::now().format("%Y-%m-%dT%H:%M:%S%:z").to_string()
}

fn agora() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// Mesma forma de _public(): a conexão, sem a chave, com o estado da última checagem.
fn publica(conn: &Value, keys: &Map<String, Value>) -> Value {
    let id = conn.get("id").and_then(Value::as_str).unwrap_or("");
    let mut item = conn.as_object().cloned().unwrap_or_default();
    let tem_chave = keys.get(id).and_then(Value::as_str).is_some_and(|k| !k.is_empty());
    item.insert("has_key".into(), json!(tem_chave));
    let st = status().lock().unwrap().get(id).cloned();
    match st {
        Some(e) => {
            item.insert("state".into(), json!(e.state));
            item.insert("detail".into(), json!(e.detail));
            item.insert("checked_at".into(), json!(e.checked_at));
            item.insert("models".into(), json!(e.models));
        }
        None => {
            item.insert("state".into(), json!("nao_verificado"));
            item.insert("detail".into(), json!(""));
            item.insert("checked_at".into(), Value::Null);
            item.insert("models".into(), json!([]));
        }
    }
    Value::Object(item)
}

/// Lista pública, como public_view() do Python.
pub fn lista() -> Value {
    let keys = chaves();
    let itens: Vec<Value> = conexoes().iter().map(|c| publica(c, &keys)).collect();
    json!({"connections": itens, "kinds": ["openai", "anthropic"], "max_connections": MAX_CONEXOES})
}

/// Valida e normaliza a URL base, como ai_providers.normalize_base_url().
pub fn normaliza_base(kind: &str, base_url: &str) -> Result<String, String> {
    let mut base = base_url.trim().trim_end_matches('/').to_string();
    if kind == "anthropic" {
        if base.is_empty() {
            base = ANTHROPIC_BASE.into();
        }
        if let Some(s) = base.strip_suffix("/v1") {
            base = s.to_string();
        }
    }
    let url = url::Url::parse(&base).map_err(|_| "URL base inválida.".to_string())?;
    if !(url.scheme() == "http" || url.scheme() == "https") || url.host_str().is_none() {
        return Err("A URL base precisa começar com http:// ou https:// e ter um endereço.".into());
    }
    if !url.username().is_empty() || url.password().is_some() {
        return Err("Não ponha usuário nem senha na URL. A chave vai no campo Chave.".into());
    }
    Ok(base)
}

fn url_modelos(kind: &str, base: &str) -> String {
    if kind == "anthropic" {
        format!("{base}/v1/models")
    } else {
        format!("{base}/models")
    }
}

/// Interpreta a resposta do provedor, como ai_providers.list_models() depois do pedido.
pub fn interpreta(status: u16, corpo: Option<&Value>) -> (String, String, Vec<String>) {
    match status {
        401 | 403 => (RECUSADA.into(), "A chave foi recusada ou não tem permissão.".into(), vec![]),
        404 => (RECUSADA.into(), "Endereço não encontrado. Confira a URL base (a API costuma terminar em /v1).".into(), vec![]),
        429 => (INDISPONIVEL.into(), format!("O servidor respondeu com erro {status}."), vec![]),
        s if s >= 500 => (INDISPONIVEL.into(), format!("O servidor respondeu com erro {status}."), vec![]),
        s if s >= 400 => (RECUSADA.into(), format!("O servidor recusou o pedido (código {status})."), vec![]),
        _ => {
            let dados = corpo.and_then(|c| c.get("data")).and_then(Value::as_array);
            match dados {
                Some(lista) => {
                    let mut ids: Vec<String> = lista
                        .iter()
                        .filter_map(|i| i.get("id"))
                        .filter(|id| !id.is_null() && id.as_str().map_or(true, |s| !s.is_empty()))
                        .map(|id| match id {
                            Value::String(s) => s.clone(),
                            outro => outro.to_string(),
                        })
                        .collect();
                    ids.sort();
                    ids.dedup();
                    let n = ids.len();
                    (LIGADO.into(), format!("{n} modelo(s) disponível(is)."), ids)
                }
                None => (RECUSADA.into(), "A resposta não tem a lista de modelos esperada.".into(), vec![]),
            }
        }
    }
}

/// Consulta os modelos. Nunca levanta erro de rede: devolve o estado.
pub async fn consulta(http: &reqwest::Client, kind: &str, base_url: &str, key: &str) -> (String, String, Vec<String>) {
    let base = match normaliza_base(kind, base_url) {
        Ok(b) => b,
        Err(m) => return (RECUSADA.into(), m, vec![]),
    };
    if kind == "anthropic" && key.is_empty() {
        return (RECUSADA.into(), "A API da Anthropic exige chave.".into(), vec![]);
    }
    let mut req = http.get(url_modelos(kind, &base)).timeout(Duration::from_secs(8)).header("Accept", "application/json");
    if kind == "anthropic" {
        req = req.header("anthropic-version", ANTHROPIC_VERSION).header("x-api-key", key).query(&[("limit", "100")]);
    } else if !key.is_empty() {
        req = req.header("Authorization", format!("Bearer {key}"));
    }
    match req.send().await {
        Err(e) if e.is_timeout() => (SEM_RESPOSTA.into(), "O servidor não respondeu a tempo.".into(), vec![]),
        Err(_) => (INDISPONIVEL.into(), "Não foi possível conectar. Confira o endereço e se o servidor está ligado.".into(), vec![]),
        Ok(resp) => {
            let code = resp.status().as_u16();
            let corpo: Option<Value> = if (200..300).contains(&code) { resp.json().await.ok() } else { None };
            interpreta(code, corpo.as_ref())
        }
    }
}

fn atraso(state: &str, falhas: u32) -> f64 {
    if state == LIGADO {
        return CHECK_INTERVAL;
    }
    (CHECK_INTERVAL * 2f64.powi(falhas.saturating_sub(1) as i32)).min(RETRY_MAX)
}

/// Checa uma conexão agora e guarda o estado. None se a conexão não existe.
pub async fn checa(http: &reqwest::Client, id: &str) -> Option<Value> {
    let conexoes = conexoes();
    let conn = conexoes.iter().find(|c| c.get("id").and_then(Value::as_str) == Some(id))?.clone();
    let chave = chaves().get(id).and_then(Value::as_str).unwrap_or("").to_string();
    let kind = conn.get("kind").and_then(Value::as_str).unwrap_or("");
    let base = conn.get("base_url").and_then(Value::as_str).unwrap_or("");
    let (state, detail, models) = consulta(http, kind, base, &chave).await;
    {
        let mut mapa = status().lock().unwrap();
        let anterior = mapa.get(id).map(|e| e.failures).unwrap_or(0);
        let falhas = if state == LIGADO { 0 } else { anterior + 1 };
        mapa.insert(
            id.to_string(),
            Estado {
                state: state.clone(),
                detail,
                checked_at: agora_iso(),
                models,
                failures: falhas,
                next_at: agora() + atraso(&state, falhas),
            },
        );
    }
    Some(publica(&conn, &chaves()))
}

/// Laço de fundo: refaz as checagens vencidas. Iniciado uma vez com o painel.
pub async fn roda_laco(http: reqwest::Client) {
    loop {
        tokio::time::sleep(Duration::from_secs(TICK)).await;
        let agora_s = agora();
        let vencidas: Vec<String> = conexoes()
            .iter()
            .filter_map(|c| c.get("id").and_then(Value::as_str).map(str::to_string))
            .filter(|id| status().lock().unwrap().get(id).map_or(true, |e| e.next_at <= agora_s))
            .collect();
        for id in vencidas {
            let _ = checa(&http, &id).await;
        }
    }
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn interpreta_estados_como_o_python() {
        assert_eq!(interpreta(401, None).0, RECUSADA);
        assert_eq!(interpreta(429, None).0, INDISPONIVEL);
        assert_eq!(interpreta(503, None).0, INDISPONIVEL);
        assert_eq!(interpreta(418, None).0, RECUSADA);
        let corpo = json!({"data": [{"id": "b"}, {"id": "a"}, {"id": "a"}]});
        let (e, d, m) = interpreta(200, Some(&corpo));
        assert_eq!(e, LIGADO);
        assert_eq!(d, "2 modelo(s) disponível(is).");
        assert_eq!(m, vec!["a".to_string(), "b".to_string()]);
        assert_eq!(interpreta(200, Some(&json!({}))).0, RECUSADA);
    }

    #[test]
    fn normaliza_url_e_recusa_credencial_na_url() {
        assert_eq!(normaliza_base("openai", "http://127.0.0.1:9/v1/").unwrap(), "http://127.0.0.1:9/v1");
        assert_eq!(normaliza_base("anthropic", "").unwrap(), ANTHROPIC_BASE);
        assert!(normaliza_base("openai", "http://u:p@x").is_err());
        assert!(normaliza_base("openai", "ftp://x").is_err());
    }

    #[test]
    fn atraso_cresce_e_para_no_teto() {
        assert_eq!(atraso(LIGADO, 0), 60.0);
        assert_eq!(atraso(INDISPONIVEL, 1), 60.0);
        assert_eq!(atraso(INDISPONIVEL, 3), 240.0);
        assert_eq!(atraso(INDISPONIVEL, 20), RETRY_MAX);
    }
}
