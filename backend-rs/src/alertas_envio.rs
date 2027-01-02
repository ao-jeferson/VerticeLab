//! Envio dos avisos pelos canais, igual a notify.dispatch_all e os _send_* de app/notify.py.
//! Um canal que falha não para os outros. Segredo (token do Telegram, chaves do push) nunca vai para mensagem de erro.
#![allow(dead_code)]

use crate::notify;
use crate::webpush::{self, PushErro};
use serde_json::{json, Value};
use std::time::Duration;

pub const ASSUNTO_VAPID: &str = "mailto:admin@verticelab.local";

/// Igual a bool do Python: texto vazio, zero, nulo e falso são falsos.
pub fn verdadeiro(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64().map(|f| f != 0.0).unwrap_or(false),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

pub fn valida_telegram(cfg: &Value) -> Result<(), String> {
    if !verdadeiro(&cfg["bot_token"]) || !verdadeiro(&cfg["chat_id"]) {
        return Err("Telegram sem token do bot ou chat_id.".into());
    }
    Ok(())
}

/// Resposta que não é 200, com a mesma mensagem do Python.
pub fn telegram_erro_status(codigo: u16) -> String {
    format!("Telegram respondeu HTTP {codigo}")
}

/// Envia ao Telegram. `base` é https://api.telegram.org em produção; o teste aponta para um endereço que recusa.
/// Erro de conexão sai sem a URL, porque a URL leva o token.
pub async fn envia_telegram(client: &reqwest::Client, base: &str, cfg: &Value, texto: &str) -> Result<(), String> {
    valida_telegram(cfg)?;
    let token = cfg["bot_token"].as_str().unwrap_or_default();
    let url = format!("{}/bot{token}/sendMessage", base.trim_end_matches('/'));
    let mut payload = json!({"chat_id": cfg["chat_id"],
        "text": texto.chars().take(4096).collect::<String>(),
        "disable_notification": cfg["silent"].as_bool().unwrap_or(false),
        "link_preview_options": {"is_disabled": true}});
    if let Some(thread) = cfg["message_thread_id"].as_str().and_then(|s| s.trim().parse::<i64>().ok()) {
        payload["message_thread_id"] = json!(thread);
    }
    let resp = client
        .post(url)
        .json(&payload)
        .timeout(Duration::from_secs(10))
        .send()
        .await
        .map_err(|e| format!("Telegram indisponível: {}", e.without_url()))?;
    let codigo = resp.status().as_u16();
    if codigo != 200 {
        let body: Value = resp.json().await.unwrap_or_else(|_| json!({}));
        let mut detail: String = body["description"].as_str().unwrap_or("").chars().take(200).collect();
        if let Some(retry) = body["parameters"]["retry_after"].as_i64() {
            detail += &format!(" (tente de novo em {retry} s)");
        }
        return Err(if detail.trim().is_empty() { telegram_erro_status(codigo) }
                   else { format!("{}: {detail}", telegram_erro_status(codigo)) });
    }
    Ok(())
}

/// Resultado do push: as inscrições que o navegador cancelou (o Python as tira da lista) e o erro local, se houve.
pub struct PushResultado {
    pub mortas: Vec<String>,
}

/// Igual a notify._send_push: sem chaves, erro. Por inscrição, 404/410 marca como morta; outro HTTP é engolido,
/// como no Python; erro local (chave, payload) vira erro.
pub async fn envia_push(client: &reqwest::Client, cfg: &Value, texto: &str, agora: u64) -> Result<PushResultado, String> {
    let chave = cfg["vapid_private"].as_str().unwrap_or_default();
    if chave.is_empty() {
        return Err("Push sem chaves VAPID.".into());
    }
    let mut mortas = Vec::new();
    for sub in cfg["subscriptions"].as_array().cloned().unwrap_or_default() {
        match webpush::send_push(client, &sub, chave, ASSUNTO_VAPID, texto, agora).await {
            Ok(()) => {}
            Err(PushErro::Cancelada) => mortas.push(sub["endpoint"].as_str().unwrap_or_default().to_string()),
            Err(PushErro::Http(_)) => {}
            Err(PushErro::Outro(e)) => return Err(e),
        }
    }
    Ok(PushResultado { mortas })
}

/// Resultado do despacho: se algum canal enviou (ou nenhum falhou), as falhas (canal, motivo) e as inscrições mortas.
pub struct Despacho {
    pub ok: bool,
    pub falhas: Vec<(String, String)>,
    pub mortas: Vec<String>,
}

/// Igual a notify.dispatch_all: envia por todos os canais ligados. `telegram_base` é o endereço do Telegram.
pub async fn despacha(client: &reqwest::Client, telegram_base: &str, cfg: &Value, texto: &str, agora: u64) -> Despacho {
    let mut enviados = Vec::new();
    let mut falhas = Vec::new();
    let mut mortas = Vec::new();
    for canal in notify_canais() {
        let secao = &cfg[canal];
        if !verdadeiro(&secao["enabled"]) {
            continue;
        }
        let resultado: Result<bool, String> = match canal {
            "ntfy" => notify::send_ntfy(client, secao, texto).await.map(|_| true),
            "telegram" => envia_telegram(client, telegram_base, secao, texto).await.map(|_| true),
            "mqtt" => notify::send_mqtt(secao, texto).await.map(|_| true),
            _ => envia_push(client, secao, texto, agora).await.map(|r| {
                mortas.extend(r.mortas);
                true
            }),
        };
        match resultado {
            Ok(enviou) => enviados.push(enviou),
            Err(motivo) => falhas.push((canal.to_string(), motivo)),
        }
    }
    Despacho {
        ok: enviados.iter().any(|e| *e) || falhas.is_empty(),
        falhas,
        mortas,
    }
}

fn notify_canais() -> [&'static str; 4] {
    ["ntfy", "telegram", "mqtt", "push"]
}

#[cfg(test)]
mod tests {
    use super::*;

    fn canal_desligado() -> Value {
        json!({"enabled": false})
    }

    #[test]
    fn telegram_sem_token_ou_chat_e_erro() {
        assert!(valida_telegram(&json!({"bot_token": "", "chat_id": "-1"})).is_err());
        assert!(valida_telegram(&json!({"bot_token": "123:x", "chat_id": 0})).is_err());
        assert!(valida_telegram(&json!({"bot_token": "123:x", "chat_id": "-1"})).is_ok());
    }

    #[test]
    fn status_diferente_de_200_tem_a_mensagem_do_python() {
        assert_eq!(telegram_erro_status(401), "Telegram respondeu HTTP 401");
    }

    #[tokio::test]
    async fn erro_de_conexao_nao_leva_o_token() {
        let cliente = reqwest::Client::new();
        let cfg = json!({"bot_token": "123:SEGREDO-TESTE", "chat_id": "-100"});
        let erro = envia_telegram(&cliente, "http://127.0.0.1:1", &cfg, "oi").await.unwrap_err();
        assert!(erro.starts_with("Telegram indisponível"), "{erro}");
        assert!(!erro.contains("SEGREDO-TESTE"), "{erro}");
    }

    #[tokio::test]
    async fn um_canal_que_falha_nao_para_os_outros() {
        let cliente = reqwest::Client::new();
        let cfg = json!({
            "ntfy": canal_desligado(),
            "telegram": {"enabled": true, "bot_token": "123:SEGREDO-TESTE", "chat_id": "-100"},
            "mqtt": canal_desligado(),
            "push": canal_desligado(),
        });
        let d = despacha(&cliente, "http://127.0.0.1:1", &cfg, "oi", 0).await;
        assert!(!d.ok);
        assert_eq!(d.falhas.len(), 1);
        assert_eq!(d.falhas[0].0, "telegram");
        assert!(!d.falhas[0].1.contains("SEGREDO-TESTE"));
    }

    #[tokio::test]
    async fn sem_canal_ligado_nada_falhou_e_o_envio_conta_como_ok() {
        let cliente = reqwest::Client::new();
        let cfg = json!({"ntfy": canal_desligado(), "telegram": canal_desligado(), "mqtt": canal_desligado(), "push": canal_desligado()});
        let d = despacha(&cliente, "http://127.0.0.1:1", &cfg, "oi", 0).await;
        assert!(d.ok);
        assert!(d.falhas.is_empty());
    }
}
