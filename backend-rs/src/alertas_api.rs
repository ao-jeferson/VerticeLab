//! Alertas e notificações no Rust: canais, ajustes, silêncio, histórico, teste de canal, push (chave e inscrição)
//! e os alertas de agora (GET /api/alerts, POST /api/alerts/delete).
//! Porta de app/main.py e app/notify.py / alerts.Settings.
//! Sem segredo na resposta nem no log: token, senha e chaves push saem só como "tem ou não tem".

use crate::{alertas, alertas_config, alertas_estado, auth::SessionUser, err, AppState};
use axum::{
    extract::{Extension, Path, Query, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::Deserialize;
use serde_json::{json, Map, Value};
use std::{collections::HashMap, fs, path::PathBuf, time::{SystemTime, UNIX_EPOCH}};
use std::os::unix::fs::OpenOptionsExt;

fn dados() -> PathBuf {
    PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()))
}

fn le_opcional(arquivo: &std::path::Path) -> Result<Option<String>, String> {
    match fs::read_to_string(arquivo) {
        Ok(t) => Ok(Some(t)),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e.to_string()),
    }
}

/// Uma escrita por vez no notifications.json, como o _lock do notify.py.
static TRAVA_CANAIS: std::sync::Mutex<()> = std::sync::Mutex::new(());

pub fn trava_canais() -> std::sync::MutexGuard<'static, ()> {
    TRAVA_CANAIS.lock().unwrap_or_else(|e| e.into_inner())
}

/// Linha no histórico de atividades, como _log_activity: a ação já aconteceu, então falha aqui só vai ao log.
fn registra_atividade(acao: &str, detalhe: &str) {
    let gravou = alertas_estado::Store::open(&dados().join("history.db"))
        .and_then(|s| s.add_activity(acao, detalhe, agora() as i64));
    if let Err(e) = gravou {
        eprintln!("[historico] não gravou {acao}: {e}");
    }
}

fn agora() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// Mesmo formato de history.iso: UTC com sufixo Z.
fn iso(ts: f64) -> String {
    crate::rotas_host::iso(ts as i64)
}

/// Visão pública dos canais, igual a notify.public_view.
pub fn canais_publicos(cfg: &Value) -> Value {
    let nt = &cfg["ntfy"];
    let tg = &cfg["telegram"];
    let mq = &cfg["mqtt"];
    let pu = &cfg["push"];
    let texto = |v: &Value| v.as_str().unwrap_or("").to_string();
    json!({
        "ntfy": {
            "enabled": nt["enabled"], "server": nt["server"], "topic": nt["topic"],
            "has_token": !texto(&nt["token"]).is_empty(),
            "priority": nt["priority"].as_i64().unwrap_or(4), "click_url": texto(&nt["click_url"]),
        },
        "telegram": {
            "enabled": tg["enabled"], "chat_id": tg["chat_id"],
            "has_token": !texto(&tg["bot_token"]).is_empty(),
            "message_thread_id": texto(&tg["message_thread_id"]),
            "silent": tg["silent"].as_bool().unwrap_or(false),
        },
        "mqtt": {
            "enabled": mq["enabled"], "host": mq["host"], "port": mq["port"], "topic": mq["topic"],
            "username": mq["username"], "has_password": !texto(&mq["password"]).is_empty(),
        },
        "push": {
            "enabled": pu["enabled"],
            "subscriptions": pu["subscriptions"].as_array().map_or(0, |a| a.len()),
            "vapid_public": pu["vapid_public"],
        },
    })
}

/// Visão dos ajustes do alerta, igual a app/main.py _alert_settings_view.
pub fn ajustes_visao(ajustes: &Value, agora: f64) -> Value {
    let mut muted: Vec<(String, Value)> = Vec::new();
    if let Some(mapa) = ajustes["muted"].as_object() {
        for (app, until) in mapa {
            let fim = until.as_f64().unwrap_or(0.0);
            // Python: "not until or until > now". Zero é sem prazo.
            if fim == 0.0 || fim > agora {
                let valor = if fim == 0.0 { Value::Null } else { json!(iso(fim)) };
                muted.push((app.clone(), json!({"app": app, "until": valor})));
            }
        }
    }
    muted.sort_by(|a, b| a.0.cmp(&b.0));
    let mut saida: Map<String, Value> = ajustes.as_object().cloned().unwrap_or_default();
    saida.insert("muted".into(), Value::Array(muted.into_iter().map(|(_, v)| v).collect()));
    saida.insert("ranges".into(), json!({"disk": [50, 99], "memory": [50, 99], "temp": [40, 110]}));
    saida.insert("quiet_now".into(), json!(alertas::is_quiet(&ajustes["quiet"], agora)));
    Value::Object(saida)
}

pub async fn canais(State(_st): State<AppState>) -> Response {
    let texto = match le_opcional(&dados().join("notifications.json")) {
        Ok(t) => t,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    match alertas_config::canais(texto.as_deref()) {
        Ok(cfg) => Json(canais_publicos(&cfg)).into_response(),
        Err(m) => err(StatusCode::INTERNAL_SERVER_ERROR, m),
    }
}

pub async fn ajustes(State(_st): State<AppState>) -> Response {
    let texto = match le_opcional(&dados().join("alerts.json")) {
        Ok(t) => t,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let cfg = alertas_config::ajustes(texto.as_deref());
    Json(ajustes_visao(&cfg, agora())).into_response()
}

#[derive(Deserialize)]
pub struct HistoricoQuery {
    pub limit: Option<i64>,
    pub before: Option<i64>,
}

/// GET /api/alerts/history: histórico de alertas do history.db, igual a get_alert_history.
/// Fora de 0..=100 o FastAPI responde 422; esta fatia não cobre essa forma de erro (ver ressalvas).
pub async fn historico(State(_st): State<AppState>, Query(q): Query<HistoricoQuery>) -> Response {
    let limit = q.limit.unwrap_or(30);
    if !(0..=100).contains(&limit) {
        return err(StatusCode::UNPROCESSABLE_ENTITY, "limit fora de 0 a 100");
    }
    let caminho = dados().join("history.db");
    let resultado = alertas_estado::Store::open(&caminho).and_then(|st| st.alerts_history(limit, q.before));
    match resultado {
        Ok(linhas) => Json(json!({"alerts": linhas})).into_response(),
        Err(e) => err(StatusCode::INTERNAL_SERVER_ERROR, e.to_string()),
    }
}

/// Corpo do PUT /api/alerts/settings: só o que vier muda, como AlertSettingsUpdate.
#[derive(Deserialize)]
pub struct AjustesBody {
    pub limits: Option<HashMap<String, i64>>,
    pub enabled: Option<HashMap<String, bool>>,
    pub quiet: Option<Map<String, Value>>,
    pub wait_minutes: Option<i64>,
    pub repeat_hours: Option<i64>,
}

/// Mesma regra de alerts._validate: a primeira falha ganha, com a mesma mensagem.
pub fn valida_ajustes(v: &mut Value) -> Result<(), String> {
    for (tipo, (baixo, alto)) in [("disk", (50, 99)), ("memory", (50, 99)), ("temp", (40, 110))] {
        let limite = v["limits"][tipo].as_i64().unwrap_or(i64::MIN);
        if !(baixo..=alto).contains(&limite) {
            return Err(format!("O limite precisa ficar entre {baixo} e {alto}."));
        }
    }
    let espera = v["wait_minutes"].as_i64().unwrap_or(-1);
    if !(0..=60).contains(&espera) {
        return Err("A espera vai de 0 a 60 minutos.".into());
    }
    let repete = v["repeat_hours"].as_i64().unwrap_or(-1);
    if !(0..=168).contains(&repete) {
        return Err("O intervalo para repetir vai de 0 a 168 horas.".into());
    }
    let fuso_ok = v["quiet"]["timezone"].as_str().and_then(|t| t.parse::<chrono_tz::Tz>().ok()).is_some();
    let mut horarios = Vec::new();
    for borda in ["start", "end"] {
        match v["quiet"][borda].as_str().and_then(hora_normal) {
            Some(h) => horarios.push(h),
            None => return Err("Horário de silêncio inválido.".into()),
        }
    }
    if !fuso_ok {
        return Err("Horário de silêncio inválido.".into());
    }
    v["quiet"]["start"] = json!(horarios[0]);
    v["quiet"]["end"] = json!(horarios[1]);
    if v["quiet"]["enabled"].as_bool().unwrap_or(false) && horarios[0] == horarios[1] {
        return Err("O início e o fim do silêncio precisam ser diferentes.".into());
    }
    Ok(())
}

/// "H:M" ou "HH:MM" de 00:00 a 23:59, devolvido como HH:MM (o que strptime+strftime fazem no Python).
fn hora_normal(texto: &str) -> Option<String> {
    let (h, m) = texto.split_once(':')?;
    let (h, m): (u32, u32) = (h.parse().ok()?, m.parse().ok()?);
    if h > 23 || m > 59 || h.to_string().len() > 2 || m.to_string().len() > 2 {
        return None;
    }
    Some(format!("{h:02}:{m:02}"))
}

/// Aplica o corpo sobre os ajustes atuais: muda só o que veio, valida e grava alerts.json.
pub fn aplica(atual: &Value, corpo: &AjustesBody) -> Result<Value, String> {
    let mut v = atual.clone();
    if let Some(l) = &corpo.limits {
        for (k, x) in l {
            v["limits"][k] = json!(x);
        }
    }
    if let Some(e) = &corpo.enabled {
        for (k, x) in e {
            v["enabled"][k] = json!(x);
        }
    }
    if let Some(q) = &corpo.quiet {
        for (k, x) in q {
            v["quiet"][k] = x.clone();
        }
    }
    if let Some(w) = corpo.wait_minutes {
        v["wait_minutes"] = json!(w);
    }
    if let Some(r) = corpo.repeat_hours {
        v["repeat_hours"] = json!(r);
    }
    valida_ajustes(&mut v)?;
    Ok(v)
}

fn grava(arquivo: &std::path::Path, valores: &Value) -> Result<(), String> {
    if let Some(dir) = arquivo.parent() {
        fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    let tmp = arquivo.with_extension("tmp");
    fs::write(&tmp, serde_json::to_string_pretty(valores).map_err(|e| e.to_string())?)
        .map_err(|e| e.to_string())?;
    fs::rename(&tmp, arquivo).map_err(|e| e.to_string())
}

pub async fn atualiza_ajustes(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(corpo): Json<AjustesBody>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    let arquivo = dados().join("alerts.json");
    let texto = match le_opcional(&arquivo) {
        Ok(t) => t,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let atual = alertas_config::ajustes(texto.as_deref());
    let novo = match aplica(&atual, &corpo) {
        Ok(v) => v,
        Err(m) => return err(StatusCode::BAD_REQUEST, m),
    };
    if let Err(m) = grava(&arquivo, &novo) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, m);
    }
    Json(ajustes_visao(&novo, agora())).into_response()
}

#[derive(Deserialize)]
pub struct SilencioBody {
    pub app: String,
    pub muted: bool,
    #[serde(default)]
    pub hours: i64,
}

/// PUT /api/alerts/mute, igual a mute_alerts + alerts.Settings.mute: 0 horas silencia sem prazo.
/// Só grava alerts.json: o laço lê os ajustes de novo a cada ciclo. A linha de atividade fica no Python.
pub async fn silencio(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(corpo): Json<SilencioBody>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    if corpo.app.is_empty() || corpo.app.chars().count() > 128 {
        return err(StatusCode::UNPROCESSABLE_ENTITY, "app fora da faixa de 1 a 128 caracteres");
    }
    if !(0..=24 * 365).contains(&corpo.hours) {
        return err(StatusCode::UNPROCESSABLE_ENTITY, "hours fora da faixa de 0 a 8760");
    }
    let arquivo = dados().join("alerts.json");
    let texto = match le_opcional(&arquivo) {
        Ok(t) => t,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let mut atual = alertas_config::ajustes(texto.as_deref());
    let agora_ts = agora();
    // Python: muted e sem horas guarda 0; muted com horas guarda agora + horas; desmutar tira a entrada.
    let fim: Option<f64> = if corpo.muted {
        Some(if corpo.hours != 0 { agora_ts + corpo.hours as f64 * 3600.0 } else { 0.0 })
    } else {
        None
    };
    if let Some(mapa) = atual["muted"].as_object_mut() {
        mapa.remove(&corpo.app);
        if let Some(f) = fim {
            mapa.insert(corpo.app.clone(), json!(f));
        }
    }
    if let Err(m) = grava(&arquivo, &atual) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, m);
    }
    // Como ALERTS_NOW no Python: silenciar tira o app da lista de agora sem esperar a próxima leitura.
    if corpo.muted {
        if let Some(estado) = crate::alertas_laco::estado() {
            crate::alertas_laco::trava(estado).agora.retain(|a| a["app"].as_str() != Some(corpo.app.as_str()));
        }
    }
    Json(ajustes_visao(&atual, agora_ts)).into_response()
}

/// GET /api/alerts: condições da última leitura sem as excluídas, igual a get_alerts.
/// Só responde pelo Rust com o laço do Rust ligado (VERTICELAB_AVALIADOR_ALERTAS=rust); senão o dono é o Python.
pub async fn alertas_agora(State(_st): State<AppState>) -> Response {
    let Some(estado) = crate::alertas_laco::estado() else {
        return err(StatusCode::SERVICE_UNAVAILABLE, "Os alertas estão sendo avaliados pelo Python.");
    };
    let estado = crate::alertas_laco::trava(estado);
    let lista: Vec<Value> = estado
        .agora
        .iter()
        .filter(|a| !estado.tracker.hidden(a["key"].as_str().unwrap_or_default()))
        .cloned()
        .collect();
    Json(json!({"alerts": lista})).into_response()
}

#[derive(Deserialize)]
pub struct ExcluirBody {
    #[serde(default)]
    pub keys: Vec<String>,
    #[serde(default)]
    pub ids: Vec<i64>,
    #[serde(default)]
    pub all: bool,
}

/// POST /api/alerts/delete, igual a delete_alerts: pela chave, pela linha do histórico ou todos.
/// Um problema que acabar e voltar gera um alerta novo.
pub async fn exclui_alertas(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Json(corpo): Json<ExcluirBody>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    if corpo.keys.len() > 500 || corpo.ids.len() > 5000 {
        return err(StatusCode::UNPROCESSABLE_ENTITY, "keys até 500 e ids até 5000");
    }
    if !(corpo.all || !corpo.keys.is_empty() || !corpo.ids.is_empty()) {
        return err(StatusCode::BAD_REQUEST, "Escolha ao menos um alerta.");
    }
    let Some(estado) = crate::alertas_laco::estado() else {
        return err(StatusCode::SERVICE_UNAVAILABLE, "Os alertas estão sendo avaliados pelo Python.");
    };
    let gravou = crate::alertas_laco::trava(estado).tracker.delete(&corpo.keys, &corpo.ids, corpo.all);
    if gravou.is_err() {
        return err(StatusCode::SERVICE_UNAVAILABLE, "O histórico não pôde ser gravado agora. Confira o espaço em disco.");
    }
    let o_que = if corpo.all { "todos os alertas excluídos" } else { "alertas excluídos" };
    registra_atividade("alertas", &format!("{o_que} por {}", user.username));
    Json(json!({"ok": true})).into_response()
}

fn le_canais(arquivo: &std::path::Path) -> Result<Value, String> {
    let texto = le_opcional(arquivo)?;
    alertas_config::canais(texto.as_deref())
}

/// GET /api/notifications/push/key, igual a notify.ensure_vapid: gera o par VAPID na primeira vez.
/// Só a chave pública sai; a privada fica no notifications.json (600).
pub async fn chave_push(State(_st): State<AppState>, Extension(_user): Extension<SessionUser>) -> Response {
    let arquivo = dados().join("notifications.json");
    let _trava = trava_canais();
    let mut cfg = match le_canais(&arquivo) {
        Ok(c) => c,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    if cfg["push"]["vapid_private"].as_str().unwrap_or_default().is_empty() {
        let (pem, publica) = match crate::webpush::gera_vapid() {
            Ok(par) => par,
            Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
        };
        cfg["push"]["vapid_private"] = json!(pem);
        cfg["push"]["vapid_public"] = json!(publica);
        if let Err(m) = grava_canais(&arquivo, &cfg) {
            return err(StatusCode::INTERNAL_SERVER_ERROR, m);
        }
    }
    Json(json!({"public_key": cfg["push"]["vapid_public"]})).into_response()
}

/// Verdade como no Python: null, falso, zero, texto, lista e objeto vazios são falsos.
fn verdadeiro(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|f| f != 0.0),
        Some(Value::String(t)) => !t.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

/// POST /api/notifications/push/subscribe, igual a notify.add_push_subscription: a mesma endpoint troca a antiga.
pub async fn inscreve_push(
    State(_st): State<AppState>,
    Extension(_user): Extension<SessionUser>,
    Json(corpo): Json<Value>,
) -> Response {
    let Some(inscricao) = corpo.as_object() else {
        return err(StatusCode::UNPROCESSABLE_ENTITY, "O corpo precisa ser um objeto.");
    };
    if !verdadeiro(inscricao.get("endpoint")) {
        return err(StatusCode::BAD_REQUEST, "Inscrição de push inválida.");
    }
    let arquivo = dados().join("notifications.json");
    let _trava = trava_canais();
    let mut cfg = match le_canais(&arquivo) {
        Ok(c) => c,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let endpoint = &inscricao["endpoint"];
    let mut lista: Vec<Value> = cfg["push"]["subscriptions"]
        .as_array()
        .cloned()
        .unwrap_or_default()
        .into_iter()
        .filter(|s| s.get("endpoint") != Some(endpoint))
        .collect();
    lista.push(corpo.clone());
    cfg["push"]["subscriptions"] = Value::Array(lista);
    if let Err(m) = grava_canais(&arquivo, &cfg) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, m);
    }
    Json(json!({"status": "ok"})).into_response()
}

/// Confere ntfy como notify._check_ntfy: servidor http(s) sem caminho e tópico de até 64 caracteres.
fn checa_ntfy(v: &Map<String, Value>) -> Result<(), String> {
    if let Some(servidor) = v.get("server").and_then(Value::as_str) {
        let limpo = servidor.trim().trim_end_matches('/');
        let ok = regex::Regex::new(r"^https?://[^\s/?#@]+$").unwrap().is_match(limpo);
        if !ok {
            return Err("Servidor do ntfy: use um endereço como https://ntfy.sh, sem o tópico.".into());
        }
    }
    if let Some(topico) = v.get("topic").and_then(Value::as_str) {
        if !topico.is_empty() && !regex::Regex::new(r"^[A-Za-z0-9_-]{1,64}$").unwrap().is_match(topico.trim()) {
            return Err("Tópico do ntfy: até 64 letras, números, traço ou underline.".into());
        }
    }
    if let Some(p) = v.get("priority") {
        if !matches!(p.as_i64(), Some(1..=5)) {
            return Err("Prioridade do ntfy: use um número de 1 a 5.".into());
        }
    }
    if let Some(click) = v.get("click_url").and_then(Value::as_str) {
        let click = click.trim();
        if !click.is_empty() && !regex::Regex::new(r"^https?://\S+$").unwrap().is_match(click) {
            return Err("Link do ntfy: use um endereço http ou https completo.".into());
        }
    }
    Ok(())
}

/// Aplica o corpo a um canal como notify.update_channel. Campo de segredo vazio mantém o salvo;
/// trocar o servidor do ntfy apaga o token; push só muda por inscrição e pela chave gerada.
pub fn aplica_canal(cfg: &mut Value, nome: &str, corpo: &Map<String, Value>) -> Result<(), String> {
    if !alertas_config::CANAIS.contains(&nome) {
        return Err("Canal desconhecido.".into());
    }
    if nome == "ntfy" {
        checa_ntfy(corpo)?;
    }
    if nome == "telegram" {
        if let Some(chat) = corpo.get("chat_id").and_then(Value::as_str) {
            let chat = chat.trim();
            if !chat.is_empty() && !regex::Regex::new(r"^(-?\d+|@[A-Za-z0-9_]{5,})$").unwrap().is_match(chat) {
                return Err("Chat ID do Telegram: use o número do chat ou @nome_do_canal.".into());
            }
        }
        if let Some(thread) = corpo.get("message_thread_id").and_then(Value::as_str) {
            let thread = thread.trim();
            if !thread.is_empty() && !thread.chars().all(|c| c.is_ascii_digit()) {
                return Err("Tópico do Telegram: use só o número do tópico (message_thread_id).".into());
            }
        }
    }
    if nome == "ntfy" {
        if let Some(novo) = corpo.get("server").and_then(Value::as_str) {
            let novo = novo.trim();
            if !novo.is_empty() && Some(novo) != cfg["ntfy"]["server"].as_str() {
                cfg["ntfy"]["token"] = json!("");
            }
        }
    }
    const SEGREDOS: [&str; 3] = ["bot_token", "password", "token"];
    for (chave, valor) in corpo {
        if nome == "push" && ["subscriptions", "vapid_private", "vapid_public"].contains(&chave.as_str()) {
            continue;
        }
        if valor.is_null() {
            continue;
        }
        if let Some(t) = valor.as_str() {
            if t.trim().is_empty() && SEGREDOS.contains(&chave.as_str()) {
                continue;
            }
            cfg[nome][chave] = json!(t.trim());
        } else {
            cfg[nome][chave] = valor.clone();
        }
    }
    Ok(())
}

/// Grava notifications.json com permissão 600, como notify._write.
fn grava_canais(arquivo: &std::path::Path, cfg: &Value) -> Result<(), String> {
    if let Some(dir) = arquivo.parent() {
        fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    let tmp = arquivo.with_extension("tmp");
    let _ = fs::remove_file(&tmp);
    let mut fh = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&tmp)
        .map_err(|e| e.to_string())?;
    use std::io::Write;
    fh.write_all(serde_json::to_string_pretty(cfg).map_err(|e| e.to_string())?.as_bytes())
        .map_err(|e| e.to_string())?;
    drop(fh);
    fs::rename(&tmp, arquivo).map_err(|e| e.to_string())
}

pub async fn atualiza_canal(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Path(canal): Path<String>,
    Json(corpo): Json<Map<String, Value>>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    let arquivo = dados().join("notifications.json");
    let _trava = trava_canais();
    let texto = match le_opcional(&arquivo) {
        Ok(t) => t,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let mut cfg = match alertas_config::canais(texto.as_deref()) {
        Ok(c) => c,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    if let Err(m) = aplica_canal(&mut cfg, &canal, &corpo) {
        return err(StatusCode::BAD_REQUEST, m);
    }
    if let Err(m) = grava_canais(&arquivo, &cfg) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, m);
    }
    Json(canais_publicos(&cfg)).into_response()
}

/// POST /api/notifications/test/{canal}: envio de teste, ignora "enabled", como notify.send_test.
/// Os quatro canais (ntfy, Telegram, MQTT, push) são do Rust.
pub async fn testa_canal(
    State(st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Path(canal): Path<String>,
) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só administradores alteram isto.");
    }
    if !alertas_config::CANAIS.contains(&canal.as_str()) {
        return err(StatusCode::BAD_REQUEST, "Falha no teste: Canal desconhecido.");
    }
    let arquivo = dados().join("notifications.json");
    let cfg = match le_canais(&arquivo) {
        Ok(c) => c,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let texto_teste = "Teste de notificação do VerticeLab.";
    let resultado = match canal.as_str() {
        "ntfy" => crate::notify::send_ntfy(&st.http, &cfg["ntfy"], texto_teste).await,
        "mqtt" => crate::notify::send_mqtt(&cfg["mqtt"], texto_teste).await,
        "push" => {
            // Como _send_push: inscrição cancelada (404/410) sai da lista; outro HTTP não reprova o teste.
            let agora_s = agora() as u64;
            match crate::alertas_envio::envia_push(&st.http, &cfg["push"], texto_teste, agora_s).await {
                Ok(r) if !r.mortas.is_empty() => {
                    let _trava = trava_canais();
                    crate::alertas_laco::apaga_inscricoes(&arquivo, &r.mortas)
                }
                Ok(_) => Ok(()),
                Err(m) => Err(m),
            }
        }
        _ => {
            let base = std::env::var("VERTICELAB_TELEGRAM_API").unwrap_or_else(|_| "https://api.telegram.org".into());
            crate::alertas_envio::envia_telegram(&st.http, &base, &cfg["telegram"], texto_teste).await
        }
    };
    match resultado {
        Ok(()) => {
            registra_atividade("notificações", &format!("teste enviado pelo canal {canal}"));
            Json(json!({"status": "ok"})).into_response()
        }
        Err(m) => err(StatusCode::BAD_REQUEST, format!("Falha no teste: {m}")),
    }
}

/// GET /api/notifications/push/key: chave VAPID pública para Web Push, igual a app/main.py notify_push_key.
/// Gera o par VAPID na primeira execução. Requer sessão.
pub async fn push_key() -> Response {
    let arquivo = dados().join("notifications.json");
    let texto = match le_opcional(&arquivo) {
        Ok(t) => t,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let cfg = match alertas_config::canais(texto.as_deref()) {
        Ok(c) => c,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let mut public_key = cfg["push"]["vapid_public"].as_str().unwrap_or("").to_string();
    if public_key.is_empty() {
        match gera_vapid(&arquivo, &cfg) {
            Ok(chave) => public_key = chave,
            Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
        }
    }
    Json(json!({"public_key": public_key})).into_response()
}

/// Gera o par de chaves VAPID na primeira vez, igual a app/notify.py ensure_vapid.
fn gera_vapid(arquivo: &std::path::Path, cfg: &Value) -> Result<String, String> {
    use sec1::EncodeEcPrivateKey;
    use p256::SecretKey;
    use p256::elliptic_curve::sec1::ToEncodedPoint;
    use base64::engine::general_purpose::URL_SAFE_NO_PAD as B64;
    use base64::Engine;

    let secret = SecretKey::random(&mut rand::rngs::OsRng);
    let pem = secret.to_sec1_pem(sec1::LineEnding::LF)
        .map_err(|e| format!("Erro ao gerar PEM: {e}"))?
        .to_string();
    let raw = secret.public_key().to_encoded_point(false).as_bytes().to_vec();
    let public_key = B64.encode(&raw);

    let mut cfg = cfg.clone();
    cfg["push"]["vapid_private"] = json!(pem);
    cfg["push"]["vapid_public"] = json!(&public_key);
    grava_canais(arquivo, &cfg)?;
    Ok(public_key)
}

#[derive(Deserialize)]
pub struct PushSubscribeBody {
    pub endpoint: String,
    #[serde(default)]
    pub expirationTime: Option<i64>,
    pub keys: Option<serde_json::Map<String, Value>>,
}

/// POST /api/notifications/push/subscribe: registra subscription de Web Push, igual a app/main.py notify_push_subscribe.
/// Requer sessão.
pub async fn push_subscribe(
    Json(sub): Json<PushSubscribeBody>,
) -> Response {
    if sub.endpoint.is_empty() {
        return err(StatusCode::BAD_REQUEST, "Inscrição de push inválida.");
    }
    let arquivo = dados().join("notifications.json");
    let texto = match le_opcional(&arquivo) {
        Ok(t) => t,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let mut cfg = match alertas_config::canais(texto.as_deref()) {
        Ok(c) => c,
        Err(m) => return err(StatusCode::INTERNAL_SERVER_ERROR, m),
    };
    let mut nova_sub = serde_json::Map::new();
    nova_sub.insert("endpoint".into(), json!(&sub.endpoint));
    if let Some(exp) = sub.expirationTime {
        nova_sub.insert("expirationTime".into(), json!(exp));
    }
    if let Some(keys) = sub.keys {
        nova_sub.insert("keys".into(), Value::Object(keys));
    }

    if let Some(subs) = cfg["push"]["subscriptions"].as_array_mut() {
        let mut lista: Vec<Value> = subs
            .iter()
            .filter(|s| s["endpoint"].as_str() != Some(&sub.endpoint))
            .cloned()
            .collect();
        lista.push(Value::Object(nova_sub));
        cfg["push"]["subscriptions"] = Value::Array(lista);
    }

    if let Err(m) = grava_canais(&arquivo, &cfg) {
        return err(StatusCode::INTERNAL_SERVER_ERROR, m);
    }
    Json(json!({"status": "ok"})).into_response()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn canal_trocar_servidor_apaga_token_e_segredo_vazio_mantem() {
        let mut cfg = alertas_config::canais(Some("{\"ntfy\": {\"server\": \"https://antigo.exemplo\", \"token\": \"tk_SEGREDO\"}}")).unwrap();
        let corpo = json!({"server": "https://novo.exemplo", "token": "  "});
        aplica_canal(&mut cfg, "ntfy", corpo.as_object().unwrap()).unwrap();
        assert_eq!(cfg["ntfy"]["token"], "");
        assert_eq!(cfg["ntfy"]["server"], "https://novo.exemplo");
        let ruim = json!({"server": "https://ntfy.sh/topico"});
        let erro = aplica_canal(&mut cfg, "ntfy", ruim.as_object().unwrap()).unwrap_err();
        assert!(erro.starts_with("Servidor do ntfy"));
        assert!(aplica_canal(&mut cfg, "xyz", &Map::new()).is_err());
    }

    #[test]
    fn valida_limite_e_horario_como_o_python() {
        let base = alertas_config::ajustes(None);
        let mut v = aplica(&base, &AjustesBody { limits: Some([("disk".into(), 40)].into()), enabled: None,
            quiet: None, wait_minutes: None, repeat_hours: None }).err().unwrap().to_string();
        assert_eq!(v, "O limite precisa ficar entre 50 e 99.");
        v = aplica(&base, &AjustesBody { limits: None, enabled: None, quiet: None,
            wait_minutes: Some(61), repeat_hours: None }).err().unwrap();
        assert_eq!(v, "A espera vai de 0 a 60 minutos.");
        let ok = aplica(&base, &AjustesBody { limits: None, enabled: None,
            quiet: Some(json!({"start": "7:05"}).as_object().unwrap().clone()), wait_minutes: None, repeat_hours: None }).unwrap();
        assert_eq!(ok["quiet"]["start"], "07:05");
    }

    #[test]
    fn canais_publicos_nao_vaza_segredo() {
        let cfg = alertas_config::canais(Some(
            "{\"telegram\": {\"bot_token\": \"123:SEGREDO\", \"chat_id\": \"1\"}}",
        ))
        .unwrap();
        let visao = canais_publicos(&cfg).to_string();
        assert!(!visao.contains("SEGREDO"));
        assert!(visao.contains("\"has_token\":true"));
    }

    #[test]
    fn muted_expirado_some_e_zero_fica_sem_prazo() {
        let cfg = alertas_config::ajustes(Some("{\"muted\": {\"web\": 0, \"antigo\": 1}}"));
        let visao = ajustes_visao(&cfg, 100.0);
        let muted = visao["muted"].as_array().unwrap();
        assert_eq!(muted.len(), 1);
        assert_eq!(muted[0]["app"], "web");
        assert!(muted[0]["until"].is_null());
    }
}
