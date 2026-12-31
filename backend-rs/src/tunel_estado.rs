//! Estado do túnel, igual a infra_apply.tunnel_state (GET /api/setup/tunnel). Lê o container
//! cloudflared pelo socket do Docker (estado, logs tail 200) e as conexões pelas métricas /ready.
//! Sem o container: "off". O texto dos logs nunca sai: a resposta é só o rótulo.
//! Fixture: tests/fixtures/tunel_estado_casos.json, gerada pelo Python com Docker e métricas falsos.

use crate::{host_servicos, tunel_motivo};
use serde_json::{json, Value};
use std::time::Duration;

pub const CONTAINER: &str = "verticelab-cloudflared";
pub const PORTA_METRICAS: u16 = 20241;

/// Igual a tunnel_state, sem I/O: `existe` (há container), `rodando`, `conexoes` e os logs.
pub fn estado(existe: bool, rodando: bool, conexoes: i64, logs: &str) -> &'static str {
    if !existe {
        return "off";
    }
    if rodando && conexoes > 0 {
        return "connected";
    }
    tunel_motivo::motivo(logs)
}

/// Logs do Docker sem TTY vêm em quadros: 1 byte de fluxo, 3 zeros, tamanho (4 bytes, big-endian), conteúdo.
pub fn logs_sem_quadros(bruto: &[u8]) -> String {
    let mut texto = Vec::new();
    let mut i = 0usize;
    while i + 8 <= bruto.len() {
        let tamanho = u32::from_be_bytes([bruto[i + 4], bruto[i + 5], bruto[i + 6], bruto[i + 7]]) as usize;
        let inicio = i + 8;
        let fim = (inicio + tamanho).min(bruto.len());
        texto.extend_from_slice(&bruto[inicio..fim]);
        i = fim;
    }
    String::from_utf8_lossy(&texto).into_owned()
}

/// Conexões abertas segundo o cloudflared (/ready). Qualquer falha vira 0, como no Python.
pub async fn conexoes() -> i64 {
    let url = format!("http://{CONTAINER}:{PORTA_METRICAS}/ready");
    let Ok(cliente) = reqwest::Client::builder().timeout(Duration::from_secs(2)).no_proxy().build() else { return 0 };
    let Ok(resposta) = cliente.get(url).send().await else { return 0 };
    let Ok(corpo) = resposta.json::<Value>().await else { return 0 };
    corpo.get("readyConnections").and_then(Value::as_i64).unwrap_or(0)
}

/// Resposta da rota: {"state": ...}. Docker indisponível é erro (o chamador responde 503).
pub async fn resposta(lista: &Value, logs_do: impl std::future::Future<Output = Result<Vec<u8>, String>>) -> Result<Value, String> {
    let achado = lista.as_array().and_then(|a| {
        a.iter().find(|c| c["Names"].as_array().is_some_and(|n| n.iter().any(|x| x.as_str() == Some(&format!("/{CONTAINER}")))))
    });
    let existe = achado.is_some();
    let rodando = achado.is_some_and(|c| c["State"].as_str() == Some("running"));
    let conexoes = if rodando { conexoes().await } else { 0 };
    let logs = if existe {
        let bruto = logs_do.await?;
        logs_sem_quadros(&bruto)
    } else {
        String::new()
    };
    Ok(json!({"state": estado(existe, rodando, conexoes, &logs)}))
}

/// Quadros de logs do container (tail 200) pelo socket, sem TTY.
pub async fn logs_do_socket(id: &str) -> Result<Vec<u8>, String> {
    host_servicos::get_bruto(&format!("/containers/{id}/logs?stdout=1&stderr=1&tail=200")).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn estado_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/tunel_estado_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let (existe, rodando, logs) = match &caso["container"] {
                Value::Null => (false, false, String::new()),
                c => (true, c[0] == "running", c[1].as_str().unwrap().to_string()),
            };
            let conexoes = caso["conexoes"].as_i64().unwrap();
            let r = estado(existe, rodando, conexoes, &logs);
            assert_eq!(Value::String(r.to_string()), caso["resultado"], "caso: {}", caso["nome"]);
        }
    }

    #[test]
    fn quadros_do_docker_viram_texto() {
        let mut bruto = vec![1u8, 0, 0, 0, 0, 0, 0, 3];
        bruto.extend_from_slice(b"abc");
        bruto.extend_from_slice(&[2u8, 0, 0, 0, 0, 0, 0, 2]);
        bruto.extend_from_slice(b"de");
        assert_eq!(logs_sem_quadros(&bruto), "abcde");
    }
}
