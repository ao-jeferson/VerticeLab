//! Leituras de alertas e notificações no Rust: GET /api/notifications/channels e GET /api/alerts/settings.
//! Porta de app/main.py (notify_channels, get_alert_settings) e app/notify.public_view / alerts.Settings.
//! Sem segredo na resposta: token, senha e chaves push saem só como "tem ou não tem".

use crate::{alertas, alertas_config, alertas_estado, err, AppState};
use axum::{
    extract::{Query, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::Deserialize;
use serde_json::{json, Map, Value};
use std::{fs, path::PathBuf, time::{SystemTime, UNIX_EPOCH}};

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
        },
        "telegram": {
            "enabled": tg["enabled"], "chat_id": tg["chat_id"],
            "has_token": !texto(&tg["bot_token"]).is_empty(),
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

#[cfg(test)]
mod tests {
    use super::*;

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
