//! Leituras puras da [R3]: sistema, rede, tarefas, grupos, layout, diagrama,
//! atividade, métricas e clima/DNS/rotas. Cada handler devolve o mesmo JSON
//! do Python, inclusive o erro de validação 422 do FastAPI nos parâmetros.

use crate::{alertas_rotas, err, metricas, sensores, AppState};
use axum::{
    extract::{Extension, Path, State},
    http::{header, StatusCode, Uri},
    response::{IntoResponse, Response},
    Json,
};
use serde_json::{json, Map, Value};
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::Mutex;
use std::time::Duration;

use crate::auth::SessionUser;

// ---------- parâmetros e validação igual ao FastAPI ----------

fn percent_decode(texto: &str) -> String {
    let bytes = texto.as_bytes();
    let mut out: Vec<u8> = Vec::new();
    let mut i = 0;
    while i < bytes.len() {
        match bytes[i] {
            b'+' => {
                out.push(b' ');
                i += 1;
            }
            b'%' if i + 2 < bytes.len() => {
                let hex = std::str::from_utf8(&bytes[i + 1..i + 3]).unwrap_or("");
                match u8::from_str_radix(hex, 16) {
                    Ok(b) => {
                        out.push(b);
                        i += 3;
                    }
                    Err(_) => {
                        out.push(bytes[i]);
                        i += 1;
                    }
                }
            }
            b => {
                out.push(b);
                i += 1;
            }
        }
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// Parâmetros da consulta; repetido, vale o último, como no FastAPI.
pub fn query(uri: &Uri) -> HashMap<String, String> {
    let mut out = HashMap::new();
    for par in uri.query().unwrap_or("").split('&') {
        if par.is_empty() {
            continue;
        }
        let (chave, valor) = par.split_once('=').unwrap_or((par, ""));
        out.insert(percent_decode(chave), percent_decode(valor));
    }
    out
}

fn erro422(detalhes: Vec<Value>) -> Response {
    (StatusCode::UNPROCESSABLE_ENTITY, Json(json!({"detail": detalhes}))).into_response()
}

fn detalhe(tipo: &str, campo: &str, msg: String, input: &str, ctx: Option<Value>) -> Value {
    let mut d = json!({"type": tipo, "loc": ["query", campo], "msg": msg, "input": input});
    if let Some(ctx) = ctx {
        d["ctx"] = ctx;
    }
    d
}

/// Inteiro com limites, como Query(ge, le) do Python. None = já respondeu 422.
pub fn query_int(
    q: &HashMap<String, String>,
    campo: &str,
    padrao: i64,
    min: Option<i64>,
    max: Option<i64>,
) -> Result<i64, Response> {
    let Some(bruto) = q.get(campo) else { return Ok(padrao) };
    let texto = bruto.trim();
    let digitos = texto.strip_prefix(['+', '-']).unwrap_or(texto);
    let valor: Option<i64> = if !digitos.is_empty() && digitos.chars().all(|c| c.is_ascii_digit()) {
        texto.parse().ok()
    } else {
        None
    };
    let Some(valor) = valor else {
        return Err(erro422(vec![detalhe(
            "int_parsing",
            campo,
            "Input should be a valid integer, unable to parse string as an integer".into(),
            bruto,
            None,
        )]));
    };
    if let Some(min) = min {
        if valor < min {
            return Err(erro422(vec![detalhe(
                "greater_than_equal",
                campo,
                format!("Input should be greater than or equal to {min}"),
                bruto,
                Some(json!({"ge": min})),
            )]));
        }
    }
    if let Some(max) = max {
        if valor > max {
            return Err(erro422(vec![detalhe(
                "less_than_equal",
                campo,
                format!("Input should be less than or equal to {max}"),
                bruto,
                Some(json!({"le": max})),
            )]));
        }
    }
    Ok(valor)
}

pub fn query_bool(q: &HashMap<String, String>, campo: &str, padrao: bool) -> Result<bool, Response> {
    let Some(bruto) = q.get(campo) else { return Ok(padrao) };
    match bruto.to_lowercase().as_str() {
        "true" | "1" | "yes" | "on" | "t" | "y" => Ok(true),
        "false" | "0" | "no" | "off" | "f" | "n" => Ok(false),
        _ => Err(erro422(vec![detalhe(
            "bool_parsing",
            campo,
            "Input should be a valid boolean, unable to interpret input".into(),
            bruto,
            None,
        )])),
    }
}

pub fn query_periodo(q: &HashMap<String, String>) -> Result<String, Response> {
    let bruto = q.get("period").cloned().unwrap_or_else(|| "24h".into());
    if ["24h", "7d", "30d"].contains(&bruto.as_str()) {
        Ok(bruto)
    } else {
        Err(erro422(vec![detalhe(
            "literal_error",
            "period",
            "Input should be '24h', '7d' or '30d'".into(),
            &bruto,
            Some(json!({"expected": "'24h', '7d' or '30d'"})),
        )]))
    }
}

// ---------- ambiente e arquivos compartilhados ----------

pub fn data_dir() -> PathBuf {
    PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()))
}

/// Igual a admin_sync.read_setting sem o infra/.env: o compose passa o valor
/// do .env como ambiente do serviço Rust (montar o infra aqui não foi liberado).
pub fn read_setting(chave: &str) -> String {
    std::env::var(chave).unwrap_or_default().trim().to_string()
}

fn host_proc() -> PathBuf {
    PathBuf::from(std::env::var("HOST_PROC").unwrap_or_else(|_| "/proc".into()))
}

/// 500 em texto puro, como o Starlette responde a exceção não tratada.
fn erro500() -> Response {
    (StatusCode::INTERNAL_SERVER_ERROR, "Internal Server Error").into_response()
}

// ---------- /api/system e /api/system/sensors ----------

static HOSTNAME: Mutex<(f64, String)> = Mutex::new((0.0, String::new()));

async fn hostname() -> String {
    {
        let guard = HOSTNAME.lock().unwrap_or_else(|p| p.into_inner());
        if !guard.1.is_empty() && metricas::agora() - guard.0 < 60.0 {
            return guard.1.clone();
        }
    }
    let anterior = HOSTNAME.lock().unwrap_or_else(|p| p.into_inner()).1.clone();
    let mut nome = anterior.clone();
    let lido = async {
        let docker = crate::docker::connect().ok()?;
        let info = tokio::time::timeout(Duration::from_secs(5), docker.info()).await.ok()?.ok()?;
        info.name
    }
    .await;
    match lido {
        Some(n) if !n.is_empty() => nome = n,
        _ => {
            if nome.is_empty() && !std::path::Path::new("/.dockerenv").exists() {
                nome = std::fs::read_to_string("/proc/sys/kernel/hostname")
                    .map(|s| s.trim().to_string())
                    .unwrap_or_default();
            }
        }
    }
    *HOSTNAME.lock().unwrap_or_else(|p| p.into_inner()) = (metricas::agora(), nome.clone());
    nome
}

pub async fn system(State(st): State<AppState>) -> Response {
    let proc_dir = host_proc();
    let load1 = std::fs::read_to_string(proc_dir.join("loadavg"))
        .ok()
        .and_then(|s| s.split_whitespace().next().and_then(|v| v.parse::<f64>().ok()))
        .unwrap_or(0.0);
    let cpu_cores = std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1);
    let mut cpu_model = "CPU".to_string();
    if let Ok(cpuinfo) = std::fs::read_to_string(proc_dir.join("cpuinfo")) {
        for line in cpuinfo.lines() {
            if line.starts_with("model name") {
                if let Some((_, modelo)) = line.split_once(':') {
                    cpu_model = modelo.trim().to_string();
                }
                break;
            }
        }
    }
    let meminfo = std::fs::read_to_string(proc_dir.join("meminfo")).unwrap_or_default();
    let (mem_used_kb, mem_total_kb) = crate::alertas_host::memory_kb(&meminfo);
    let storage = sensores::storage();
    let disks = storage["disks"].as_array().cloned().unwrap_or_default();
    let uptime_seconds = std::fs::read_to_string(proc_dir.join("uptime"))
        .ok()
        .and_then(|s| s.split_whitespace().next().and_then(|v| v.parse::<f64>().ok()))
        .map(|v| v as i64)
        .unwrap_or(0);
    let leitura = st.amostrador.lock().unwrap_or_else(|p| p.into_inner()).leitura.clone();
    let primeiro = |chave: &str| disks.first().map(|d| d[chave].clone()).unwrap_or(json!(0));
    let ou_zero = |v: Value| if v.is_null() || v == json!(0) || v == json!(0.0) { json!(0) } else { v };
    Json(json!({
        "hostname": hostname().await,
        "uptime_seconds": uptime_seconds,
        "cpu_model": cpu_model,
        "cpu_cores": cpu_cores,
        "load_1m": metricas::round_casas(load1, 2),
        "cpu_percent_est": leitura.cpu_percent,
        "temp_c": leitura.cpu_temp_c,
        "cpu_temps": leitura.cpu_temps,
        "fans": sensores::fans(std::path::Path::new("/sys")),
        "sampled_at": leitura.sampled_at,
        "mem_used_gb": metricas::round_casas(mem_used_kb as f64 / 1024.0 / 1024.0, 1),
        "mem_total_gb": metricas::round_casas(mem_total_kb as f64 / 1024.0 / 1024.0, 1),
        "disk_used_gb": ou_zero(primeiro("used_gb")),
        "disk_total_gb": ou_zero(primeiro("total_gb")),
        "disks": disks,
        "disks_loading": storage["loading"],
        "disks_error": storage["error"],
    }))
    .into_response()
}

pub async fn system_sensors() -> Response {
    let sensores = sensores::all_sensors(std::path::Path::new("/sys"));
    let mut todos = sensores.clone();
    todos.extend(sensores::smart_sensors(&sensores));
    Json(json!({"sensors": todos})).into_response()
}

// ---------- /api/network, /api/settings/network, /api/dns/status, /api/weather, /api/routes ----------

static WAN: Mutex<Option<(f64, String)>> = Mutex::new(None);
static DNS_CACHE: Mutex<Option<(f64, Value)>> = Mutex::new(None);
static WEATHER_CACHE: Mutex<Option<HashMap<String, (f64, Value)>>> = Mutex::new(None);
static ROUTES_CACHE: Mutex<Option<(f64, Value)>> = Mutex::new(None);

fn cache_valido<T: Clone>(cache: &Mutex<Option<(f64, T)>>, ttl: f64) -> Option<T> {
    let guard = cache.lock().unwrap_or_else(|p| p.into_inner());
    match &*guard {
        Some((em, valor)) if metricas::agora() - em < ttl => Some(valor.clone()),
        _ => None,
    }
}

async fn wan_ip(http: &reqwest::Client) -> String {
    if let Some(ip) = cache_valido(&WAN, 600.0) {
        return ip;
    }
    let lido = async {
        let resp = http
            .get("https://api.ipify.org")
            .timeout(Duration::from_millis(2500))
            .send()
            .await
            .ok()?
            .error_for_status()
            .ok()?;
        resp.text().await.ok()
    }
    .await;
    match lido {
        Some(texto) => {
            let ip = texto.trim().to_string();
            *WAN.lock().unwrap_or_else(|p| p.into_inner()) = Some((metricas::agora(), ip.clone()));
            ip
        }
        None => "Indisponível".into(),
    }
}

fn ou_nulo(texto: String) -> Value {
    if texto.is_empty() {
        Value::Null
    } else {
        json!(texto)
    }
}

pub async fn network(State(st): State<AppState>) -> Response {
    let leitura = st.amostrador.lock().unwrap_or_else(|p| p.into_inner()).leitura.clone();
    let tailscale_ip = read_setting("TAILSCALE_IP");
    Json(json!({
        "wan_ip": wan_ip(&st.http).await,
        "lan_ip": ou_nulo(read_setting("LAN_IP")),
        "tailscale_ip": ou_nulo(tailscale_ip.clone()),
        "tailscale_status": if tailscale_ip.is_empty() { "not_configured" } else { "connected" },
        "interfaces": leitura.net,
        "history": leitura.net_history,
        "sampled_at": leitura.sampled_at,
    }))
    .into_response()
}

pub async fn settings_network() -> Response {
    let tailscale_ip = read_setting("TAILSCALE_IP");
    Json(json!({
        "ui_port": ou_nulo(read_setting("VERTICELAB_UI_PORT")),
        "lan_ip": ou_nulo(read_setting("LAN_IP")),
        "tailscale_ip": ou_nulo(tailscale_ip.clone()),
        "tailscale_status": if tailscale_ip.is_empty() { "not_configured" } else { "connected" },
    }))
    .into_response()
}

pub async fn dns_status(State(st): State<AppState>) -> Response {
    if let Some(valor) = cache_valido(&DNS_CACHE, 30.0) {
        return Json(valor).into_response();
    }
    let dns_url = read_setting("DNS_API_URL");
    let dns_type = {
        let tipo = read_setting("DNS_TYPE");
        if tipo.is_empty() { "adguard".to_string() } else { tipo }
    };
    let valor = if dns_url.is_empty() {
        json!({"configured": false, "type": dns_type, "status": "Não configurado (defina DNS_API_URL)"})
    } else {
        let endpoint = if dns_type == "adguard" {
            format!("{dns_url}/control/status")
        } else {
            format!("{dns_url}/admin/api.php?summary")
        };
        match st.http.get(&endpoint).timeout(Duration::from_millis(2500)).send().await {
            Ok(resp) => {
                let codigo = resp.status().as_u16();
                json!({
                    "configured": true, "type": dns_type,
                    "status": if codigo < 400 { "online".to_string() } else { format!("HTTP {codigo}") },
                })
            }
            Err(_) => json!({"configured": true, "type": dns_type, "status": "offline"}),
        }
    };
    *DNS_CACHE.lock().unwrap_or_else(|p| p.into_inner()) = Some((metricas::agora(), valor.clone()));
    Json(valor).into_response()
}

fn encode_segmento(texto: &str) -> String {
    let mut out = String::new();
    for b in texto.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'.' | b'_' | b'~') {
            out.push(b as char);
        } else {
            out.push_str(&format!("%{b:02X}"));
        }
    }
    out
}

pub async fn weather(State(st): State<AppState>, uri: Uri) -> Response {
    let q = query(&uri);
    let city = q.get("city").cloned().unwrap_or_else(|| "Sao Paulo".into());
    {
        let guard = WEATHER_CACHE.lock().unwrap_or_else(|p| p.into_inner());
        if let Some((em, valor)) = guard.as_ref().and_then(|m| m.get(&city)) {
            if metricas::agora() - em < 600.0 {
                return Json(valor.clone()).into_response();
            }
        }
    }
    let lido = async {
        let resp = st
            .http
            .get(format!("https://wttr.in/{}?format=j1", encode_segmento(&city)))
            .timeout(Duration::from_secs(4))
            .send()
            .await
            .ok()?
            .error_for_status()
            .ok()?;
        let dados: Value = resp.json().await.ok()?;
        let cur = dados["current_condition"].as_array()?.first()?.clone();
        Some(json!({
            "city": city,
            "temp_c": cur["temp_C"],
            "desc": cur["weatherDesc"].as_array()?.first()?["value"],
            "humidity": cur["humidity"],
        }))
    }
    .await;
    match lido {
        Some(valor) => {
            let mut guard = WEATHER_CACHE.lock().unwrap_or_else(|p| p.into_inner());
            guard.get_or_insert_with(HashMap::new).insert(city, (metricas::agora(), valor.clone()));
            Json(valor).into_response()
        }
        None => Json(json!({"city": city, "error": "Não foi possível ler o clima agora."})).into_response(),
    }
}

pub async fn routes(State(st): State<AppState>) -> Response {
    if let Some(valor) = cache_valido(&ROUTES_CACHE, 15.0) {
        return Json(valor).into_response();
    }
    let traefik = std::env::var("TRAEFIK_API_URL").unwrap_or_else(|_| "http://verticelab-traefik:8080".into());
    let valor = alertas_rotas::monta(&st.http, &traefik, &st.cfg.domain).await;
    if valor.get("error").is_none() {
        *ROUTES_CACHE.lock().unwrap_or_else(|p| p.into_inner()) = Some((metricas::agora(), valor.clone()));
    }
    Json(valor).into_response()
}

// ---------- /api/todos, /api/groups, /api/home-layout ----------

const TODOS_PADRAO: &str = "[{\"text\": \"Configurar Webhook GitHub \\u2192 Komodo\", \"done\": false}, \
{\"text\": \"Proteger rotas no Cloudflare Access\", \"done\": false}, \
{\"text\": \"Agendar backup no Kopia\", \"done\": false}]";

pub async fn todos() -> Response {
    let file = data_dir().join("todos.json");
    if !file.exists() {
        if let Some(dir) = file.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        if std::fs::write(&file, TODOS_PADRAO).is_err() {
            return erro500();
        }
    }
    match std::fs::read_to_string(&file).ok().and_then(|t| serde_json::from_str::<Value>(&t).ok()) {
        Some(todos) => Json(json!({"todos": todos})).into_response(),
        None => erro500(),
    }
}

pub async fn groups() -> Response {
    let dir = data_dir();
    let file = if dir.join("groups.json").exists() {
        dir.join("groups.json")
    } else {
        dir.join("stacks.json")
    };
    if !file.exists() {
        return Json(json!({"groups": []})).into_response();
    }
    let dados: Value = match std::fs::read_to_string(&file).ok().and_then(|t| serde_json::from_str(&t).ok()) {
        Some(d) => d,
        None => return erro500(),
    };
    let Some(mapa) = dados.as_object() else { return erro500() };
    let mut nomes: Vec<&String> = mapa.keys().collect();
    nomes.sort();
    let grupos: Vec<Value> = nomes
        .into_iter()
        .map(|nome| {
            let mut obj = Map::new();
            obj.insert("name".into(), json!(nome));
            if let Some(campos) = mapa[nome].as_object() {
                for (k, v) in campos {
                    obj.insert(k.clone(), v.clone());
                }
            }
            Value::Object(obj)
        })
        .collect();
    Json(json!({"groups": grupos})).into_response()
}

pub async fn home_layout(Extension(user): Extension<SessionUser>) -> Response {
    let file = data_dir().join("home-layout.json");
    let dados: Value = match std::fs::read_to_string(&file) {
        Ok(texto) => match serde_json::from_str(&texto) {
            Ok(d) => d,
            Err(_) => return erro500(),
        },
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => json!({}),
        Err(_) => return erro500(),
    };
    let layout = dados
        .get(&user.username)
        .cloned()
        .unwrap_or_else(|| json!({"order": [], "groups": []}));
    Json(layout).into_response()
}

// ---------- /api/network/diagram (config no Postgres) ----------

const KINDS: [(&str, &str); 11] = [
    ("internet", "Internet"),
    ("modem", "Modem"),
    ("router", "Roteador"),
    ("switch", "Switch"),
    ("wifi", "Wi-Fi"),
    ("server", "Servidor"),
    ("computer", "Computador"),
    ("vm", "VM"),
    ("container", "Container"),
    ("devboard", "Placa de desenvolvimento"),
    ("other", "Outro"),
];

fn texto_limpo(valor: &Value, limite: usize) -> Option<String> {
    let bruto = match valor {
        Value::Null => String::new(),
        Value::String(s) => s.clone(),
        outro => outro.to_string(),
    };
    let texto = bruto.split_whitespace().collect::<Vec<_>>().join(" ");
    if texto.chars().count() > limite {
        None
    } else {
        Some(texto)
    }
}

fn id_valido(id: &str) -> bool {
    (6..=32).contains(&id.len()) && id.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
}

/// Igual a network_diagram.validate, devolvendo None onde o Python levanta DiagramError.
pub fn valida_diagrama(devices: &Value) -> Option<Vec<Value>> {
    let lista = devices.as_array()?;
    if lista.len() > 60 {
        return None;
    }
    let mut clean: Vec<Value> = Vec::new();
    let mut seen: Vec<String> = Vec::new();
    for raw in lista {
        let raw = raw.as_object()?;
        let dev_id = raw.get("id").and_then(Value::as_str).unwrap_or("").to_string();
        if !id_valido(&dev_id) || seen.contains(&dev_id) {
            return None;
        }
        seen.push(dev_id.clone());
        let name = texto_limpo(raw.get("name").unwrap_or(&Value::Null), 40)?;
        if name.is_empty() {
            return None;
        }
        let kind = raw.get("kind").and_then(Value::as_str).filter(|k| !k.is_empty()).unwrap_or("other");
        if !KINDS.iter().any(|(k, _)| *k == kind) {
            return None;
        }
        let ip_bruto = raw.get("ip").and_then(Value::as_str).unwrap_or("").trim();
        let ip = if ip_bruto.is_empty() {
            String::new()
        } else {
            ip_bruto.parse::<std::net::IpAddr>().ok()?.to_string()
        };
        let speed = raw.get("speed").and_then(Value::as_str).unwrap_or("").trim();
        if !["", "100M", "1G", "2.5G", "10G"].contains(&speed) {
            return None;
        }
        let port = match raw.get("port") {
            None | Some(Value::Null) => None,
            Some(Value::String(s)) if s.is_empty() => None,
            Some(v) => {
                let n = match v {
                    Value::Number(n) => n.as_f64()? as i64,
                    Value::Bool(b) => *b as i64,
                    Value::String(s) => s.trim().parse::<i64>().ok()?,
                    _ => return None,
                };
                if !(1..=96).contains(&n) {
                    return None;
                }
                Some(n)
            }
        };
        let coord = |chave: &str| -> Option<Option<f64>> {
            match raw.get(chave) {
                None | Some(Value::Null) => Some(None),
                Some(Value::String(s)) if s.is_empty() => Some(None),
                Some(v) => {
                    let n = match v {
                        Value::Number(n) => n.as_f64()?,
                        Value::Bool(b) => *b as i64 as f64,
                        Value::String(s) => s.trim().parse::<f64>().ok()?,
                        _ => return None,
                    };
                    if !(-5000.0..=5000.0).contains(&n) {
                        return None;
                    }
                    Some(Some(metricas::round_casas(n, 1)))
                }
            }
        };
        clean.push(json!({
            "id": dev_id,
            "name": name,
            "kind": kind,
            "ip": ip,
            "parent": raw.get("parent").and_then(Value::as_str).unwrap_or(""),
            "note": texto_limpo(raw.get("note").unwrap_or(&Value::Null), 120)?,
            "group": texto_limpo(raw.get("group").unwrap_or(&Value::Null), 20)?,
            "speed": speed,
            "port": port,
            "trunk": match raw.get("trunk") {
                None | Some(Value::Null) | Some(Value::Bool(false)) => false,
                Some(Value::Number(n)) => n.as_f64().map_or(false, |v| v != 0.0),
                Some(Value::String(s)) => !s.is_empty(),
                Some(Value::Array(a)) => !a.is_empty(),
                Some(Value::Object(o)) => !o.is_empty(),
                Some(Value::Bool(true)) => true,
            },
            "x": coord("x")?,
            "y": coord("y")?,
        }));
    }
    let parents: HashMap<String, String> = clean
        .iter()
        .map(|d| (d["id"].as_str().unwrap().to_string(), d["parent"].as_str().unwrap().to_string()))
        .collect();
    for (dev_id, parent) in &parents {
        if !parent.is_empty() && !parents.contains_key(parent) {
            return None;
        }
        if parent == dev_id {
            return None;
        }
    }
    for dev_id in parents.keys() {
        let mut walk = dev_id.clone();
        let mut passos = 0;
        while !parents[&walk].is_empty() {
            walk = parents[&walk].clone();
            passos += 1;
            if passos > parents.len() {
                return None;
            }
        }
    }
    Some(clean)
}

/// Igual a network_diagram.load: quebrado vira diagrama vazio.
pub fn carrega_diagrama(bruto: Option<&str>) -> Vec<Value> {
    let Some(bruto) = bruto.filter(|s| !s.is_empty()) else { return vec![] };
    let Ok(dados) = serde_json::from_str::<Value>(bruto) else { return vec![] };
    valida_diagrama(&dados).unwrap_or_default()
}

pub async fn network_diagram() -> Response {
    let bruto = match crate::credenciais::config_value("network_diagram").await {
        Ok(v) => v,
        Err(_) => return err(StatusCode::SERVICE_UNAVAILABLE, "Banco de configuração indisponível."),
    };
    let devices = carrega_diagrama(bruto.as_deref());
    // kinds na ordem do Python (o seletor da tela segue essa ordem).
    let kinds = KINDS
        .iter()
        .map(|(k, v)| format!("{}:{}", json!(k), json!(v)))
        .collect::<Vec<_>>()
        .join(",");
    let corpo = format!(
        "{{\"devices\":{},\"kinds\":{{{}}}}}",
        serde_json::to_string(&devices).unwrap_or_else(|_| "[]".into()),
        kinds
    );
    ([(header::CONTENT_TYPE, "application/json")], corpo).into_response()
}

// ---------- /api/activity e /api/metrics* ----------

const ADMIN_ACTIVITY: [&str; 8] = [
    "servidor", "auth", "autenticação", "usuários", "setup", "configuração", "terminal", "notificações",
];

pub async fn activity(Extension(user): Extension<SessionUser>, uri: Uri) -> Response {
    let q = query(&uri);
    let limit = match query_int(&q, "limit", 30, Some(0), Some(100)) {
        Ok(v) => v,
        Err(r) => return r,
    };
    let before = match q.get("before") {
        None => None,
        Some(_) => match query_int(&q, "before", 0, None, None) {
            Ok(v) => Some(v),
            Err(r) => return r,
        },
    };
    let search = q.get("search").cloned().unwrap_or_default();
    if search.chars().count() > 80 {
        return erro422(vec![detalhe(
            "string_too_long",
            "search",
            "String should have at most 80 characters".into(),
            &search,
            Some(json!({"max_length": 80})),
        )]);
    }
    let conn = match metricas::abre_banco(&metricas::caminho_banco()) {
        Ok(c) => c,
        Err(_) => return erro500(),
    };
    let hide: &[&str] = if user.is_admin { &[] } else { &ADMIN_ACTIVITY };
    match le_atividade(&conn, limit, before, search.trim(), hide) {
        Ok(itens) => Json(json!({"activity": itens})).into_response(),
        Err(_) => erro500(),
    }
}

fn le_atividade(
    conn: &rusqlite::Connection,
    limit: i64,
    before: Option<i64>,
    search: &str,
    hide: &[&str],
) -> rusqlite::Result<Vec<Value>> {
    let mut where_: Vec<String> = vec!["1".into()];
    let mut args: Vec<rusqlite::types::Value> = Vec::new();
    if let Some(before) = before.filter(|b| *b != 0) {
        where_.push("id < ?".into());
        args.push(before.into());
    }
    if !search.is_empty() {
        where_.push("instr(lower(action || ' ' || detail), lower(?)) > 0".into());
        args.push(search.to_string().into());
    }
    if !hide.is_empty() {
        where_.push(format!("action NOT IN ({})", vec!["?"; hide.len()].join(",")));
        for h in hide {
            args.push(h.to_string().into());
        }
    }
    args.push(if limit == 0 { -1 } else { limit }.into());
    let sql = format!(
        "SELECT id, ts, action, detail FROM activity WHERE {} ORDER BY id DESC LIMIT ?",
        where_.join(" AND ")
    );
    let mut stmt = conn.prepare(&sql)?;
    let rows = stmt.query_map(rusqlite::params_from_iter(args), |r| {
        Ok(json!({
            "id": r.get::<_, i64>(0)?,
            "time": crate::rotas_host::iso(r.get::<_, i64>(1)?),
            "action": r.get::<_, String>(2)?,
            "detail": r.get::<_, String>(3)?,
        }))
    })?;
    rows.collect()
}

fn flush_e_banco(st: &AppState) -> Result<rusqlite::Connection, Response> {
    let conn = metricas::abre_banco(&metricas::caminho_banco()).map_err(|_| erro500())?;
    // Como Recorder.series/apps: o que este lado juntou entra antes da leitura.
    let mut guard = st.amostrador.lock().unwrap_or_else(|p| p.into_inner());
    guard.recorder.flush(&conn);
    Ok(conn)
}

pub async fn metrics(State(st): State<AppState>, uri: Uri) -> Response {
    let periodo = match query_periodo(&query(&uri)) {
        Ok(p) => p,
        Err(r) => return r,
    };
    let conn = match flush_e_banco(&st) {
        Ok(c) => c,
        Err(r) => return r,
    };
    match metricas::series(&conn, metricas::HOST, &periodo, metricas::agora()) {
        Ok(v) => Json(v).into_response(),
        Err(_) => erro500(),
    }
}

pub async fn metrics_apps(State(st): State<AppState>, uri: Uri) -> Response {
    let periodo = match query_periodo(&query(&uri)) {
        Ok(p) => p,
        Err(r) => return r,
    };
    let conn = match flush_e_banco(&st) {
        Ok(c) => c,
        Err(r) => return r,
    };
    match metricas::apps(&conn, &periodo, metricas::agora()) {
        Ok(v) => Json(v).into_response(),
        Err(_) => erro500(),
    }
}

pub async fn metrics_app(State(st): State<AppState>, Path(name): Path<String>, uri: Uri) -> Response {
    // A validação do período vem antes da do nome, como no FastAPI.
    let periodo = match query_periodo(&query(&uri)) {
        Ok(p) => p,
        Err(r) => return r,
    };
    let valido = !name.is_empty()
        && name.len() <= 127
        && name.chars().next().map_or(false, |c| c.is_ascii_alphanumeric())
        && name.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'));
    if !valido {
        return err(StatusCode::BAD_REQUEST, "Nome de app inválido.");
    }
    let conn = match flush_e_banco(&st) {
        Ok(c) => c,
        Err(r) => return r,
    };
    match metricas::series(&conn, &name, &periodo, metricas::agora()) {
        Ok(v) => Json(v).into_response(),
        Err(_) => erro500(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn validacao_422_igual_ao_fastapi() {
        let q: HashMap<String, String> = [("limit".into(), "-1".into())].into();
        let resp = query_int(&q, "limit", 30, Some(0), Some(100)).unwrap_err();
        assert_eq!(resp.status(), StatusCode::UNPROCESSABLE_ENTITY);
        let q: HashMap<String, String> = [("period".into(), "1h".into())].into();
        assert!(query_periodo(&q).is_err());
        let q: HashMap<String, String> = [("full".into(), "sim".into())].into();
        assert!(query_bool(&q, "full", false).is_err());
        let q: HashMap<String, String> = [("full".into(), "yes".into())].into();
        assert_eq!(query_bool(&q, "full", false).unwrap(), true);
    }

    #[test]
    fn diagrama_valida_e_quebrado_vira_vazio() {
        let bom = json!([{"id": "abc123", "name": " Roteador ", "kind": "router", "ip": "192.168.0.1",
                          "parent": "", "x": 10.25, "port": 4, "trunk": true}]);
        let limpo = valida_diagrama(&bom).unwrap();
        assert_eq!(limpo[0]["name"], json!("Roteador"));
        assert_eq!(limpo[0]["x"], json!(10.2));
        assert_eq!(carrega_diagrama(Some("não é json")), Vec::<Value>::new());
        assert_eq!(carrega_diagrama(None), Vec::<Value>::new());
        let ciclo = json!([
            {"id": "aaa111", "name": "A", "parent": "bbb222"},
            {"id": "bbb222", "name": "B", "parent": "aaa111"},
        ]);
        assert!(valida_diagrama(&ciclo).is_none());
    }
}
