//! Canal ntfy, igual a app/notify.py::_send_ntfy.
//! Lê o mesmo tests/fixtures/notificacao_ntfy_casos.json que tests/test_notificacao_ntfy_parity.py.
//! Ainda não é chamado: o avaliador continua no Python até o último PR de canal (ver avaliador.rs).
#![allow(dead_code)]

use serde_json::{json, Value};
use std::time::Duration;

/// Corpo JSON que o ntfy recebe na publicação na raiz do servidor.
pub fn payload(topic: &str, text: &str) -> Value {
    json!({"topic": topic, "title": "VerticeLab", "message": text, "tags": ["warning"]})
}

/// Mensagem de erro igual à do Python para cada código que não é 200.
pub fn status_error(status: u16) -> String {
    let reason = match status {
        401 => Some("token recusado"),
        403 => Some("sem permissão para o tópico"),
        429 => Some("limite de envios atingido"),
        _ => None,
    };
    match reason {
        Some(r) => format!("ntfy respondeu HTTP {status} ({r})"),
        None => format!("ntfy respondeu HTTP {status}"),
    }
}

/// Envia um aviso ao ntfy. cfg é a seção "ntfy" de notifications.json.
pub async fn send_ntfy(client: &reqwest::Client, cfg: &Value, text: &str) -> Result<(), String> {
    let topic = cfg["topic"].as_str().unwrap_or("");
    if topic.is_empty() {
        return Err("ntfy sem tópico.".into());
    }
    let server = cfg["server"].as_str().unwrap_or("").trim_end_matches('/');
    let mut req = client
        .post(server)
        .json(&payload(topic, text))
        .timeout(Duration::from_secs(10));
    let token = cfg["token"].as_str().unwrap_or("");
    if !token.is_empty() {
        req = req.bearer_auth(token);
    }
    let resp = req.send().await.map_err(|e| e.to_string())?;
    let status = resp.status().as_u16();
    if status != 200 {
        return Err(status_error(status));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use tokio::{
        io::{AsyncReadExt, AsyncWriteExt},
        net::TcpListener,
    };

    fn casos() -> Vec<Value> {
        serde_json::from_str(include_str!("../../tests/fixtures/notificacao_ntfy_casos.json")).unwrap()
    }

    #[test]
    fn payload_e_erros_batem_com_o_fixture() {
        for caso in casos() {
            let nome = caso["nome"].as_str().unwrap();
            let cfg = &caso["cfg"];
            let esperado = &caso["esperado"];
            if cfg["topic"].as_str().unwrap_or("").is_empty() {
                assert_eq!(esperado["erro"], "ntfy sem tópico.", "{nome}");
                continue;
            }
            assert_eq!(payload(cfg["topic"].as_str().unwrap(), caso["texto"].as_str().unwrap()), esperado["json"], "{nome}");
            let status = caso["status"].as_u64().unwrap() as u16;
            if status == 200 {
                assert!(esperado.get("erro").is_none(), "{nome}");
            } else {
                assert_eq!(status_error(status), esperado["erro"], "{nome}");
            }
            let token = cfg["token"].as_str().unwrap_or("");
            let auth = esperado["headers"].get("Authorization").and_then(|v| v.as_str());
            assert_eq!(auth.map(String::from), (!token.is_empty()).then(|| format!("Bearer {token}")), "{nome}");
        }
    }

    /// Servidor de uma resposta só: devolve a requisição lida e responde com o status dado.
    async fn servidor(status: u16) -> (String, tokio::task::JoinHandle<String>) {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let url = format!("http://{}", listener.local_addr().unwrap());
        let handle = tokio::spawn(async move {
            let (mut sock, _) = listener.accept().await.unwrap();
            let mut buf = Vec::new();
            let mut tmp = [0u8; 4096];
            loop {
                let n = sock.read(&mut tmp).await.unwrap();
                buf.extend_from_slice(&tmp[..n]);
                if let Some(fim) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
                    let cabecalho = String::from_utf8_lossy(&buf[..fim]).to_lowercase();
                    let tamanho: usize = cabecalho
                        .lines()
                        .find_map(|l| l.strip_prefix("content-length: "))
                        .and_then(|v| v.trim().parse().ok())
                        .unwrap_or(0);
                    if buf.len() >= fim + 4 + tamanho {
                        break;
                    }
                }
                if n == 0 {
                    break;
                }
            }
            let resposta = format!("HTTP/1.1 {status} X\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
            sock.write_all(resposta.as_bytes()).await.unwrap();
            String::from_utf8_lossy(&buf).to_string()
        });
        (url, handle)
    }

    #[tokio::test]
    async fn envia_com_token_e_aceita_200() {
        let (url, pedido) = servidor(200).await;
        let cfg = json!({"enabled": true, "server": format!("{url}/"), "topic": "casa", "token": "tk-teste"});
        let client = reqwest::Client::new();
        send_ntfy(&client, &cfg, "Teste").await.unwrap();
        let recebido = pedido.await.unwrap();
        assert!(recebido.contains("Authorization: Bearer tk-teste") || recebido.contains("authorization: Bearer tk-teste"));
        assert!(recebido.contains("\"topic\":\"casa\""));
    }

    #[tokio::test]
    async fn token_recusado_vira_a_mesma_mensagem_do_python() {
        let (url, _pedido) = servidor(401).await;
        let cfg = json!({"enabled": true, "server": url, "topic": "casa", "token": "x"});
        let erro = send_ntfy(&reqwest::Client::new(), &cfg, "x").await.unwrap_err();
        assert_eq!(erro, "ntfy respondeu HTTP 401 (token recusado)");
    }
}
