//! Canal ntfy, igual a app/notify.py::_send_ntfy.
//! Lê o mesmo tests/fixtures/notificacao_ntfy_casos.json que tests/test_notificacao_ntfy_parity.py.
//! Ainda não é chamado: o avaliador continua no Python até o último PR de canal (ver avaliador.rs).
#![allow(dead_code)]

use rumqttc::{AsyncClient, Event, MqttOptions, Outgoing, QoS};
use serde_json::{json, Value};
use std::time::Duration;

/// Corpo JSON que o ntfy recebe na publicação na raiz do servidor.
pub fn payload(topic: &str, text: &str) -> Value {
    payload_cfg(&json!({"topic": topic}), text)
}

pub fn payload_cfg(cfg: &Value, text: &str) -> Value {
    let mut p = json!({"topic": cfg["topic"].as_str().unwrap_or(""), "title": "VerticeLab",
        "message": text, "tags": ["warning"], "priority": cfg["priority"].as_i64().unwrap_or(4)});
    let click = cfg["click_url"].as_str().unwrap_or("").trim();
    if !click.is_empty() {
        p["click"] = json!(click);
    }
    p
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
        .json(&payload_cfg(cfg, text))
        .timeout(Duration::from_secs(10));
    let token = cfg["token"].as_str().unwrap_or("");
    if !token.is_empty() {
        req = req.bearer_auth(token);
    }
    let resp = req.send().await.map_err(|e| e.to_string())?;
    let status = resp.status().as_u16();
    if status != 200 {
        let detail = resp.json::<Value>().await.ok()
            .and_then(|b| b["error"].as_str().map(|s| s.chars().take(160).collect::<String>()))
            .unwrap_or_default();
        return Err(if detail.is_empty() { status_error(status) } else { format!("{}: {detail}", status_error(status)) });
    }
    Ok(())
}

/// Publica o aviso no broker MQTT (QoS 0, sem retenção), como paho.mqtt.publish.single em app/notify.py::_send_mqtt.
pub async fn send_mqtt(cfg: &Value, text: &str) -> Result<(), String> {
    let host = cfg["host"].as_str().unwrap_or("");
    if host.is_empty() {
        return Err("MQTT sem endereço do broker.".into());
    }
    let port = match &cfg["port"] {
        Value::Number(n) => n.as_u64().unwrap_or(1883) as u16,
        Value::String(s) => s.trim().parse().unwrap_or(1883),
        _ => 1883,
    };
    let topic = cfg["topic"].as_str().unwrap_or("");
    let mut opts = MqttOptions::new(format!("verticelab-{}", std::process::id()), host, port);
    opts.set_keep_alive(Duration::from_secs(10));
    let user = cfg["username"].as_str().unwrap_or("");
    if !user.is_empty() {
        opts.set_credentials(user, cfg["password"].as_str().unwrap_or(""));
    }
    let (client, mut eventloop) = AsyncClient::new(opts, 10);
    client
        .publish(topic, QoS::AtMostOnce, false, text.as_bytes().to_vec())
        .await
        .map_err(|e| e.to_string())?;
    let enviado = tokio::time::timeout(Duration::from_secs(10), async {
        loop {
            match eventloop.poll().await {
                Ok(Event::Outgoing(Outgoing::Publish(_))) => return Ok(()),
                Ok(_) => continue,
                Err(e) => return Err(e.to_string()),
            }
        }
    })
    .await
    .map_err(|_| "MQTT não respondeu a tempo".to_string())?;
    let _ = client.disconnect().await;
    enviado
}

#[cfg(test)]
mod tests {
    use super::*;
    use tokio::{
        io::{AsyncReadExt, AsyncWriteExt},
        net::TcpListener,
    };

    fn mqtt_casos() -> Vec<Value> {
        serde_json::from_str(include_str!("../../tests/fixtures/mqtt_casos.json")).unwrap()
    }

    /// Lê um pacote MQTT: (primeiro byte, corpo).
    async fn ler_pacote(sock: &mut tokio::net::TcpStream) -> (u8, Vec<u8>) {
        let tipo = sock.read_u8().await.unwrap();
        let mut restante = 0usize;
        let mut mult = 1usize;
        loop {
            let b = sock.read_u8().await.unwrap();
            restante += (b & 0x7f) as usize * mult;
            mult *= 128;
            if b & 0x80 == 0 {
                break;
            }
        }
        let mut corpo = vec![0u8; restante];
        sock.read_exact(&mut corpo).await.unwrap();
        (tipo, corpo)
    }

    /// Corretor de uma conexão: aceita o CONNECT, responde CONNACK e devolve (CONNECT, tópico, mensagem).
    async fn corretor() -> (u16, tokio::task::JoinHandle<(Vec<u8>, String, Vec<u8>)>) {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let porta = listener.local_addr().unwrap().port();
        let handle = tokio::spawn(async move {
            let (mut sock, _) = listener.accept().await.unwrap();
            let (tipo, connect) = ler_pacote(&mut sock).await;
            assert_eq!(tipo, 0x10, "esperava CONNECT");
            sock.write_all(&[0x20, 0x02, 0x00, 0x00]).await.unwrap();
            let (tipo, publish) = ler_pacote(&mut sock).await;
            assert_eq!(tipo & 0xf0, 0x30, "esperava PUBLISH");
            let tam = u16::from_be_bytes([publish[0], publish[1]]) as usize;
            let topico = String::from_utf8(publish[2..2 + tam].to_vec()).unwrap();
            (connect, topico, publish[2 + tam..].to_vec())
        });
        (porta, handle)
    }

    #[tokio::test]
    async fn publica_o_mesmo_topico_e_texto_que_o_python() {
        for caso in mqtt_casos() {
            let nome = caso["nome"].as_str().unwrap();
            let esperado = &caso["esperado"];
            if let Some(erro) = esperado.get("erro") {
                let mut cfg = caso["cfg"].clone();
                cfg["host"] = json!("");
                assert_eq!(send_mqtt(&cfg, "x").await.unwrap_err(), erro.as_str().unwrap(), "{nome}");
                continue;
            }
            let (porta, broker) = corretor().await;
            let mut cfg = caso["cfg"].clone();
            cfg["host"] = json!("127.0.0.1");
            cfg["port"] = json!(porta);
            send_mqtt(&cfg, caso["texto"].as_str().unwrap()).await.unwrap();
            let (connect, topico, mensagem) = broker.await.unwrap();
            assert_eq!(topico, esperado["topic"].as_str().unwrap(), "{nome}");
            assert_eq!(String::from_utf8(mensagem).unwrap(), esperado["payload"].as_str().unwrap(), "{nome}");
            let usuario = esperado["auth"]["username"].as_str();
            match usuario {
                Some(u) => {
                    assert!(connect.windows(u.len()).any(|w| w == u.as_bytes()), "{nome}: usuário no CONNECT");
                    let senha = esperado["auth"]["password"].as_str().unwrap();
                    assert!(connect.windows(senha.len()).any(|w| w == senha.as_bytes()), "{nome}: senha no CONNECT");
                }
                None => {}
            }
        }
    }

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
