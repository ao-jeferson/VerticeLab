//! /diagnosis completo (app/app_diagnosis.py::gather e diagnose, mais app_update.overview): lê o Docker pelo
//! socket e monta os fatos para o diagnóstico já provado (app_diagnostico e app_diagnostico_leitura).
//! A atualização vem de app_update_visao, e a rota é registrada no main.rs, ainda pendente de CI.

use crate::app_diagnostico::diagnose;
use crate::app_diagnostico_leitura::fatos;
use crate::app_diagnostico_sonda::sonda_porta;
use crate::app_update_visao::visao_geral;
use crate::host_servicos::{containers_docker, get_bruto};
use crate::tunel_estado::logs_sem_quadros;
use serde_json::{json, Value};

/// O app tem versão nova? Igual ao any(...) do Python sobre app_update.overview().
pub fn atualizacao_do_app(estado: &Value, apps: &[String], nome: &str) -> bool {
    visao_geral(estado, apps)["apps"]
        .as_array()
        .is_some_and(|itens| itens.iter().any(|a| a["app"] == nome && a["available"] == true))
}

/// Lê o app pelo socket e devolve a entrada do diagnóstico (a leitura do gather). Err = Docker não respondeu.
pub async fn le_app(nome: &str, rotas: &[Value], atualizacao: bool) -> Result<Value, ()> {
    let inspect = match get_bruto(&format!("/containers/{nome}/json")).await {
        Ok(b) => serde_json::from_slice::<Value>(&b).map_err(|_| ())?,
        // get_bruto põe o status na mensagem: 404 é container que não existe, e o diagnóstico segue com exists false.
        Err(e) if e.contains(" 404") => {
            return Ok(json!({"nome": nome, "ausente": true, "rotas": rotas, "atualizacao": atualizacao}));
        }
        Err(_) => return Err(()),
    };
    let estado = inspect.get("State").cloned().unwrap_or(Value::Null);
    let rodando = estado.get("Status").and_then(Value::as_str) == Some("running");
    let logs = match get_bruto(&format!("/containers/{nome}/logs?stdout=1&stderr=1&tail=300")).await {
        Ok(quadros) => logs_sem_quadros(&quadros),
        Err(_) => String::new(),
    };
    let stats = if rodando {
        match get_bruto(&format!("/containers/{nome}/stats?stream=false")).await {
            Ok(b) => serde_json::from_slice::<Value>(&b).unwrap_or(Value::Null),
            Err(_) => Value::Null,
        }
    } else {
        Value::Null
    };
    // Vizinhos: os containers do mesmo projeto Compose (sem o próprio app, que a leitura filtra).
    let mut projeto: Vec<Value> = Vec::new();
    let tem_projeto = inspect["Config"]["Labels"].get("com.docker.compose.project").is_some();
    if tem_projeto {
        if let Ok(lista) = containers_docker().await {
            for c in lista.as_array().cloned().unwrap_or_default() {
                let id = c.get("Id").and_then(Value::as_str).unwrap_or("").to_string();
                let Ok(b) = get_bruto(&format!("/containers/{id}/json")).await else { continue };
                let Ok(i) = serde_json::from_slice::<Value>(&b) else { continue };
                projeto.push(json!({
                    "name": i.get("Name").and_then(Value::as_str).unwrap_or("").trim_start_matches('/'),
                    "labels": i["Config"]["Labels"].clone(),
                    "status": i["State"]["Status"].clone(),
                }));
            }
        }
    }
    // Porta: só para o app que roda; sem IP das redes, não há o que afirmar (None).
    let porta = if rodando {
        let ips: Vec<&str> = inspect["NetworkSettings"]["Networks"]
            .as_object()
            .map(|redes| redes.values().filter_map(|r| r.get("IPAddress").and_then(Value::as_str)).collect())
            .unwrap_or_default();
        sonda_porta(&inspect, &ips).await.map(Value::from).unwrap_or(Value::Null)
    } else {
        Value::Null
    };
    Ok(json!({
        "nome": nome,
        "ausente": false,
        "inspect": inspect,
        "stats": stats,
        "logs": logs,
        "projeto": projeto,
        "rotas": rotas,
        "atualizacao": atualizacao,
        "porta_aberta": porta,
    }))
}

/// Diagnóstico completo do app: leitura pelo socket, fatos e achados (o mesmo que /diagnosis do Python).
pub async fn diagnostico(nome: &str, rotas: &[Value], atualizacao: bool) -> Result<Value, ()> {
    let entrada = le_app(nome, rotas, atualizacao).await?;
    Ok(diagnose(&fatos(&entrada)))
}

#[cfg(test)]
mod testes {
    use super::*;
    use std::collections::HashMap;

    /// Quadro do stream do Docker: tipo, três zeros e o tamanho em 4 bytes (big endian), e o texto.
    fn quadro(texto: &str) -> Vec<u8> {
        let mut v = vec![1u8, 0, 0, 0];
        v.extend_from_slice(&(texto.len() as u32).to_be_bytes());
        v.extend_from_slice(texto.as_bytes());
        v
    }

    /// Socket Docker falso: responde cada caminho com o corpo pedido (JSON, ou quadro para os logs).
    fn socket(respostas: HashMap<String, Vec<u8>>) -> std::path::PathBuf {
        use std::io::{Read, Write};
        let agora = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos();
        let caminho = std::env::temp_dir().join(format!("vl-diag-{}-{agora}.sock", std::process::id()));
        let _ = std::fs::remove_file(&caminho);
        let ouvinte = std::os::unix::net::UnixListener::bind(&caminho).unwrap();
        std::thread::spawn(move || {
            for fluxo in ouvinte.incoming() {
                let Ok(mut s) = fluxo else { continue };
                let mut buf = [0u8; 4096];
                let n = s.read(&mut buf).unwrap_or(0);
                let alvo = String::from_utf8_lossy(&buf[..n]).split_whitespace().nth(1).unwrap_or("").to_string();
                let (status, corpo) = match respostas.get(&alvo) {
                    Some(c) => ("200 OK", c.clone()),
                    None => ("404 Not Found", Vec::new()),
                };
                let cabecalho = format!("HTTP/1.0 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n", corpo.len());
                let _ = s.write_all(cabecalho.as_bytes());
                let _ = s.write_all(&corpo);
            }
        });
        caminho
    }

    #[tokio::test]
    async fn diagnosis_completo_bate_com_o_python() {
        let _trava = crate::host_servicos::TRAVA_DOCKER_HOST.lock().unwrap_or_else(|p| p.into_inner());
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_diagnosis_completo_casos.json")).unwrap();
        let mut respostas: HashMap<String, Vec<u8>> = HashMap::new();
        for (caminho, corpo) in f["respostas"].as_object().unwrap() {
            let bytes = if caminho.contains("/logs?") {
                quadro(corpo.as_str().unwrap())
            } else {
                corpo.to_string().into_bytes()
            };
            respostas.insert(caminho.clone(), bytes);
        }
        let caminho = socket(respostas);
        // SAFETY: trava acima; só os testes com DOCKER_HOST usam essa variável.
        unsafe { std::env::set_var("DOCKER_HOST", format!("unix://{}", caminho.display())) };

        let rotas: Vec<Value> = f["rotas"].as_array().unwrap().clone();
        let estado: Value = f["estado"].clone();
        let apps: Vec<String> = f["apps"].as_array().unwrap().iter().map(|a| a.as_str().unwrap().to_string()).collect();
        let atualizacao = atualizacao_do_app(&estado, &apps, "meuapp");
        assert_eq!(atualizacao, f["atualizacao"].as_bool().unwrap());
        let obtido = diagnostico("meuapp", &rotas, atualizacao).await.expect("socket falso respondeu");
        let _ = std::fs::remove_file(&caminho);
        assert_eq!(obtido, f["resultado"], "diagnóstico completo diferente do Python");
    }
}
