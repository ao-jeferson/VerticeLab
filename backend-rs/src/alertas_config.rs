//! Ajustes do alerta e canais de notificação, iguais a alerts.Settings.read e notify._read.
//! Lê o mesmo tests/fixtures/config_alertas_casos.json que tests/test_config_alertas_parity.py.
#![allow(dead_code)]

use serde_json::{json, Map, Value};

const TIPOS: [&str; 7] = ["disk", "memory", "temp", "app", "service", "smart", "backup"];
pub const CANAIS: [&str; 4] = ["ntfy", "telegram", "mqtt", "push"];

fn padroes_alertas() -> Map<String, Value> {
    let ativos: Map<String, Value> = TIPOS.iter().map(|t| (t.to_string(), json!(true))).collect();
    let mut m = Map::new();
    m.insert("limits".into(), json!({"disk": 85, "memory": 90, "temp": 80}));
    m.insert("enabled".into(), Value::Object(ativos));
    m.insert("wait_minutes".into(), json!(3));
    m.insert("repeat_hours".into(), json!(6));
    m.insert("quiet".into(), json!({"enabled": false, "start": "22:00", "end": "07:00", "timezone": "UTC"}));
    m.insert("muted".into(), json!({}));
    m
}

/// {**padrão, **guardado} para objetos; valor guardado para os demais; padrão quando falta.
fn junta(padrao: &Value, guardado: Option<&Value>) -> Value {
    match (padrao, guardado) {
        (Value::Object(p), Some(Value::Object(g))) => {
            let mut m = p.clone();
            for (k, v) in g {
                m.insert(k.clone(), v.clone());
            }
            Value::Object(m)
        }
        (Value::Object(_), _) => padrao.clone(),
        (_, Some(v)) => v.clone(),
        (_, None) => padrao.clone(),
    }
}

/// Ajustes do alerta: arquivo ausente ou ilegível vira o padrão, como alerts.Settings.read.
pub fn ajustes(texto: Option<&str>) -> Value {
    let guardado: Value = texto
        .and_then(|t| serde_json::from_str(t).ok())
        .filter(Value::is_object)
        .unwrap_or_else(|| json!({}));
    let padroes = padroes_alertas();
    let mut saida = Map::new();
    for (chave, padrao) in &padroes {
        saida.insert(chave.clone(), junta(padrao, guardado.get(chave)));
    }
    Value::Object(saida)
}

fn padrao_canais() -> Value {
    json!({
        "ntfy": {"enabled": false, "server": "https://ntfy.sh", "topic": "", "token": "", "priority": 4, "click_url": ""},
        "telegram": {"enabled": false, "bot_token": "", "chat_id": "", "message_thread_id": "", "silent": false},
        "mqtt": {"enabled": false, "host": "", "port": 1883, "topic": "verticelab/alerts", "username": "", "password": ""},
        "push": {"enabled": false, "vapid_private": "", "vapid_public": "", "subscriptions": []},
    })
}

/// Canais: sem arquivo, o padrão. Arquivo ilegível é erro, como notify._read (a rodada então é pulada).
pub fn canais(texto: Option<&str>) -> Result<Value, String> {
    let mut cfg = padrao_canais();
    if let Some(t) = texto {
        // A mensagem do serde não leva o conteúdo do arquivo, então não vaza segredo.
        let guardado: Value = serde_json::from_str(t).map_err(|e| format!("notifications.json ilegível: {e}"))?;
        for nome in CANAIS {
            if let Some(g) = guardado.get(nome).and_then(Value::as_object) {
                if let Some(secao) = cfg[nome].as_object_mut() {
                    for (k, v) in g {
                        secao.insert(k.clone(), v.clone());
                    }
                }
            }
        }
    }
    Ok(cfg)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ajustes_e_canais_batem_com_o_fixture_do_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/config_alertas_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            let alertas = caso["alertas"].as_str();
            let notificacoes = caso["notificacoes"].as_str();
            assert_eq!(ajustes(alertas), caso["ajustes"], "ajustes: {nome}");
            assert_eq!(canais(notificacoes).unwrap(), caso["canais"], "canais: {nome}");
        }
    }

    #[test]
    fn canais_ilegiveis_sao_erro_sem_o_conteudo() {
        let erro = canais(Some("{\"telegram\": {\"bot_token\": \"123:SEGREDO\"")).unwrap_err();
        assert!(!erro.contains("SEGREDO"));
    }
}
