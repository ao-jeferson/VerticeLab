//! Sonda da porta do app (app/app_diagnosis.py::probe_port) e chamada ao socket do Docker,
//! provadas com sockets locais de teste. Sem Docker de verdade.

use serde_json::Value;
use std::time::Duration;
use tokio::net::TcpStream;

const TEMPO_LIMITE: Duration = Duration::from_secs(1);

/// Portas TCP expostas em ordem numérica (como sorted do Python).
pub fn portas_tcp(atributos: &Value) -> Vec<u16> {
    let mut portas: Vec<u16> = atributos
        .get("Config")
        .and_then(|c| c.get("ExposedPorts"))
        .and_then(Value::as_object)
        .map(|m| {
            m.keys()
                .filter(|k| k.ends_with("/tcp"))
                .filter_map(|k| k.split('/').next()?.parse().ok())
                .collect()
        })
        .unwrap_or_default();
    portas.sort();
    portas
}

/// A porta interna aceita conexão a partir do painel? Sim, não (recusa) ou None (não dá para afirmar).
/// `ips_das_redes` vem na ordem das redes; redes sem IP são ignoradas.
pub async fn sonda_porta(atributos: &Value, ips_das_redes: &[&str]) -> Option<bool> {
    let porta = *portas_tcp(atributos).first()?;
    let mut recusou = false;
    for ip in ips_das_redes.iter().filter(|ip| !ip.is_empty()) {
        match tokio::time::timeout(TEMPO_LIMITE, TcpStream::connect((*ip, porta))).await {
            Ok(Ok(_)) => return Some(true),
            Ok(Err(e)) if e.kind() == std::io::ErrorKind::ConnectionRefused => recusou = true,
            _ => continue,
        }
    }
    if recusou { Some(false) } else { None }
}

#[cfg(test)]
mod testes {
    use super::*;
    use serde_json::json;
    use std::net::TcpListener;

    fn porta_fechada() -> u16 {
        let s = TcpListener::bind("127.0.0.1:0").unwrap();
        let porta = s.local_addr().unwrap().port();
        drop(s);
        porta
    }

    #[tokio::test]
    async fn sonda_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_diagnostico_sonda_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in f["casos"].as_array().unwrap() {
            // Mantém o ouvinte vivo durante a sonda.
            let ouvinte = TcpListener::bind("127.0.0.1:0").unwrap();
            let porta = if caso["ouvinte"].as_bool().unwrap() { ouvinte.local_addr().unwrap().port() } else { porta_fechada() };
            let expostas: serde_json::Map<String, Value> = caso["portas"]
                .as_array()
                .unwrap()
                .iter()
                .map(|p| (p.as_str().unwrap().replace("{PORTA}", &porta.to_string()), json!({})))
                .collect();
            let atributos = json!({"Config": {"ExposedPorts": expostas}});
            let ips: Vec<&str> = caso["redes_ip"].as_array().unwrap().iter().map(|i| i.as_str().unwrap()).collect();
            let obtido = sonda_porta(&atributos, &ips).await;
            let esperado = caso["resultado"].as_bool();
            if obtido != esperado {
                falhas.push(format!("{}: obtido {obtido:?}, esperado {esperado:?}", caso["titulo"]));
            }
        }
        assert!(falhas.is_empty(), "sonda diferente do Python:\n{}", falhas.join("\n"));
    }

    #[tokio::test]
    async fn chamada_ao_socket_do_docker_chega_no_caminho_certo() {
        use std::io::{Read, Write};
        let agora = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos();
        let caminho = std::env::temp_dir().join(format!("vl-docker-{}-{agora}.sock", std::process::id()));
        let _ = std::fs::remove_file(&caminho);
        let ouvinte = std::os::unix::net::UnixListener::bind(&caminho).unwrap();
        std::thread::spawn(move || {
            if let Ok((mut s, _)) = ouvinte.accept() {
                let mut buf = [0u8; 2048];
                let n = s.read(&mut buf).unwrap_or(0);
                let linha = String::from_utf8_lossy(&buf[..n]).lines().next().unwrap_or("").to_string();
                let corpo = json!({"linha": linha}).to_string();
                let resposta = format!("HTTP/1.0 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{corpo}", corpo.len());
                let _ = s.write_all(resposta.as_bytes());
            }
        });
        let _trava = crate::host_servicos::TRAVA_DOCKER_HOST.lock().unwrap_or_else(|p| p.into_inner());
        // SAFETY: só este teste e o de /usage mudam DOCKER_HOST, e os dois usam a mesma trava.
        unsafe { std::env::set_var("DOCKER_HOST", format!("unix://{}", caminho.display())) };
        let bruto = crate::host_servicos::get_bruto("/containers/meuapp/json").await;
        let _ = std::fs::remove_file(&caminho);
        let corpo: Value = serde_json::from_slice(&bruto.expect("socket local respondeu")).unwrap();
        assert_eq!(corpo["linha"], "GET /containers/meuapp/json HTTP/1.0");
    }
}
