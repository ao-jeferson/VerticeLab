//! Endereço do app no domínio (app/app_address.py): classificação da resposta, problema do container
//! e texto de ajuda. Parte pura: a chamada HTTP fica no I/O da rota, em passo próprio.

use serde_json::{json, Value};

/// Respostas em que o login da Cloudflare vem antes do app: daqui não dá para ver o que há atrás.
const SUFIXO_CLOUDFLARE_ACESSO: &str = ".cloudflareaccess.com";

/// O que a checagem viu ao pedir https://host/.well-known/verticelab.
pub enum Alcance<'a> {
    /// A chamada não completou: tempo esgotado ou erro de conexão/certificado.
    Timeout,
    ErroDeConexao,
    Resposta { status: u16, location: Option<&'a str>, cf_mitigado: bool, corpo: Option<&'a Value> },
}

/// here, other, offline ou unknown. Mesma ordem de regras do reach() do Python.
pub fn classifica(alcance: &Alcance, boot_id: &str) -> &'static str {
    match alcance {
        Alcance::Timeout => "unknown",
        Alcance::ErroDeConexao => "offline",
        Alcance::Resposta { status, location, cf_mitigado, corpo } => {
            if *status == 200 && corpo.and_then(|c| c.get("boot_id")).and_then(Value::as_str) == Some(boot_id) {
                return "here";
            }
            let redireciona = matches!(status, 301 | 302 | 303 | 307 | 308) && location.is_some();
            if redireciona {
                let host = location
                    .and_then(|l| reqwest::Url::parse(l).ok())
                    .and_then(|u| u.host_str().map(str::to_string))
                    .unwrap_or_default();
                if host.ends_with(SUFIXO_CLOUDFLARE_ACESSO) {
                    return "unknown";
                }
            }
            if *cf_mitigado || matches!(status, 401 | 403 | 429) {
                return "unknown";
            }
            if *status >= 500 { "offline" } else { "other" }
        }
    }
}

/// Por que o app não responde no container (ou "" se está no ar). Como container_problem no Python.
pub fn problema_do_container(attrs: Option<&Value>) -> String {
    let Some(attrs) = attrs else {
        return "O container do app não foi encontrado.".into();
    };
    let estado = attrs.get("State").cloned().unwrap_or(Value::Null);
    if estado.get("Status").and_then(Value::as_str) != Some("running") {
        return "O container do app não está no ar. Veja os logs dele em Apps.".into();
    }
    let saude = estado.get("Health").and_then(|h| h.get("Status")).and_then(Value::as_str);
    if saude == Some("starting") {
        return "O app ainda está iniciando.".into();
    }
    if saude == Some("unhealthy") {
        return "O app está no ar, mas acusa falha. Veja os logs dele em Apps.".into();
    }
    let redes = attrs.get("NetworkSettings").and_then(|n| n.get("Networks")).and_then(Value::as_object);
    if !redes.is_some_and(|r| r.contains_key("proxy")) {
        return "O container do app não está na rede proxy, por onde o Traefik chega até ele.".into();
    }
    String::new()
}

/// Texto de correção: o DNS direto ou o túnel da Cloudflare. Como fix_help no Python.
pub fn ajuda_de_correcao(host: &str, direto: bool) -> String {
    if direto {
        format!("Aponte o DNS de {host} para o IP deste servidor, com as portas 80 e 443 liberadas.")
    } else {
        format!(
            "Na Cloudflare, abra o túnel deste servidor e inclua o endereço público {host}, com o serviço \
             http://verticelab-traefik:80. Se já existir um registro de DNS com esse nome, confira antes se outro servidor o usa."
        )
    }
}

/// Caminho que o Traefik entrega ao painel em qualquer domínio (CHECK_PATH no Python).
pub const CAMINHO_DE_PROVA: &str = "/.well-known/verticelab";
const LIMITE: std::time::Duration = std::time::Duration::from_secs(6);

/// Pede o caminho de prova na base dada (https://host em produção) e classifica a resposta.
/// O cliente deve ser montado sem seguir redirecionamentos, como o httpx padrão do Python.
pub async fn alcance_do_host(cliente: &reqwest::Client, base: &str, boot_id: &str) -> &'static str {
    let url = format!("{base}{CAMINHO_DE_PROVA}");
    match cliente.get(url).timeout(LIMITE).send().await {
        Err(e) if e.is_timeout() => classifica(&Alcance::Timeout, boot_id),
        Err(_) => classifica(&Alcance::ErroDeConexao, boot_id),
        Ok(r) => {
            let status = r.status().as_u16();
            let location = r.headers().get(reqwest::header::LOCATION).and_then(|v| v.to_str().ok()).map(str::to_string);
            let cf = r.headers().contains_key("cf-mitigated");
            let corpo: Option<Value> = r.json().await.ok();
            classifica(
                &Alcance::Resposta { status, location: location.as_deref(), cf_mitigado: cf, corpo: corpo.as_ref() },
                boot_id,
            )
        }
    }
}

/// Entradas da decisão final do endereço: o que a rota leu do Traefik, do container, do alcance e da configuração.
pub struct Entradas<'a> {
    pub host: &'a str,
    /// None quando o Traefik não respondeu (ou a resposta não é lista).
    pub roteadores: Option<&'a [Value]>,
    pub problema_container: &'a str,
    pub alcance: &'a str,
    pub direto: bool,
    /// Código de GET https://host/ quando o alcance é here (504 se a chamada falhou).
    pub codigo_final: Option<u16>,
}

fn resposta(estado: &str, mensagem: String, host: &str) -> Value {
    json!({"state": estado, "url": format!("https://{host}"), "message": mensagem})
}

/// Decisão final de /address, na ordem do _check_address do Python: Traefik, container, alcance e código.
pub fn decisao(e: &Entradas) -> Value {
    let host = e.host;
    let problema_rota = match e.roteadores {
        None => Some("O Traefik deste servidor não responde.".to_string()),
        Some(rotas) => crate::app_endereco::problema_de_rota(rotas, host),
    };
    if let Some(problema) = problema_rota {
        return resposta("wrong", format!("{problema} {}", e.problema_container).trim().to_string(), host);
    }
    match e.alcance {
        "other" | "offline" => {
            let quem = if e.alcance == "other" { "leva a outro servidor, não a este" } else { "não abre pela internet" };
            let mensagem = format!("O app está instalado, mas {host} {quem}. {}", ajuda_de_correcao(host, e.direto));
            let mut r = resposta("wrong", mensagem, host);
            r["host"] = json!(host);
            r
        }
        "unknown" => resposta(
            "unknown",
            format!("Não deu para confirmar daqui se {host} chega a este servidor. Abra o endereço para conferir."),
            host,
        ),
        _ => {
            let codigo = e.codigo_final.unwrap_or(504);
            if matches!(codigo, 502 | 503 | 504) {
                resposta(
                    "wrong",
                    "O endereço chega a este servidor, mas o app não responde. Ele pode estar iniciando, ou a porta interna está errada.".into(),
                    host,
                )
            } else {
                resposta("ok", String::new(), host)
            }
        }
    }
}

#[cfg(test)]
mod testes {
    use super::*;


    #[test]
    fn alcance_container_e_ajuda_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_endereco_casos.json")).unwrap();
        let boot = f["boot_id"].as_str().unwrap();
        let mut falhas = Vec::new();
        for caso in f["reach"].as_array().unwrap() {
            let e = &caso["entrada"];
            let obtido = if let Some(erro) = e.get("erro").and_then(Value::as_str) {
                let alcance = if erro == "TimeoutException" { Alcance::Timeout } else { Alcance::ErroDeConexao };
                classifica(&alcance, boot)
            } else {
                let corpo = if e["corpo_invalido"].as_bool() == Some(true) { None } else { e.get("corpo").filter(|c| !c.is_null()) };
                let alcance = Alcance::Resposta {
                    status: e["status"].as_u64().unwrap() as u16,
                    location: e["location"].as_str(),
                    cf_mitigado: e["cf_mitigated"].as_bool().unwrap_or(false),
                    corpo,
                };
                classifica(&alcance, boot)
            };
            if Value::from(obtido) != caso["resultado"] {
                falhas.push(format!("{}: obtido {obtido}, esperado {}", caso["titulo"], caso["resultado"]));
            }
        }
        for caso in f["container"].as_array().unwrap() {
            let attrs = caso.get("attrs").filter(|a| !a.is_null());
            let obtido = problema_do_container(attrs);
            if Value::from(obtido.clone()) != caso["resultado"] {
                falhas.push(format!("{} (container): obtido {obtido:?}, esperado {}", caso["titulo"], caso["resultado"]));
            }
        }
        for caso in f["ajuda"].as_array().unwrap() {
            let obtido = ajuda_de_correcao(caso["host"].as_str().unwrap(), caso["direto"].as_bool().unwrap());
            if Value::from(obtido.clone()) != caso["resultado"] {
                falhas.push(format!("ajuda {}: obtido {obtido:?}", caso["host"]));
            }
        }
        assert!(falhas.is_empty(), "endereço diferente do Python:\n{}", falhas.join("\n"));
    }

    /// Servidor HTTP local de teste: responde sempre com a mesma resposta crua.
    async fn servidor_com(resposta: String) -> String {
        use tokio::io::{AsyncReadExt, AsyncWriteExt};
        let ouvinte = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let base = format!("http://{}", ouvinte.local_addr().unwrap());
        tokio::spawn(async move {
            loop {
                let Ok((mut s, _)) = ouvinte.accept().await else { break };
                let resposta = resposta.clone();
                tokio::spawn(async move {
                    let mut buf = [0u8; 2048];
                    let _ = s.read(&mut buf).await;
                    let _ = s.write_all(resposta.as_bytes()).await;
                });
            }
        });
        base
    }

    #[tokio::test]
    async fn alcance_pela_rede_bate_com_as_regras() {
        let cliente = reqwest::Client::builder().redirect(reqwest::redirect::Policy::none()).build().unwrap();
        let corpo = r#"{"boot_id":"boot-rede"}"#;

        // Painel certo: 200 com o boot desta execução.
        let base = servidor_com(format!("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{corpo}", corpo.len())).await;
        assert_eq!(alcance_do_host(&cliente, &base, "boot-rede").await, "here");

        // Login da Cloudflare antes do app: redirecionamento que não dá para ver.
        let base = servidor_com("HTTP/1.1 302 Found\r\nLocation: https://equipe.cloudflareaccess.com/login\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".into()).await;
        assert_eq!(alcance_do_host(&cliente, &base, "boot-rede").await, "unknown");

        // Porta sem nada escutando: recusa conexão, então offline.
        let fechada = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let porta = fechada.local_addr().unwrap().port();
        drop(fechada);
        assert_eq!(alcance_do_host(&cliente, &format!("http://127.0.0.1:{porta}"), "boot-rede").await, "offline");
    }

    #[test]
    fn decisao_bate_com_o_check_address_do_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_endereco_decisao_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in f["casos"].as_array().unwrap() {
            let e = &caso["entrada"];
            let rotas: Option<Vec<Value>> = e["roteadores"].as_array().cloned();
            let entradas = Entradas {
                host: e["host"].as_str().unwrap(),
                roteadores: rotas.as_deref(),
                problema_container: e["problema_container"].as_str().unwrap(),
                alcance: e["alcance"].as_str().unwrap(),
                direto: e["direto"].as_bool().unwrap(),
                codigo_final: e["codigo_final"].as_u64().map(|c| c as u16),
            };
            let obtido = decisao(&entradas);
            if obtido != caso["resultado"] {
                falhas.push(format!("{}: obtido {obtido}, esperado {}", caso["titulo"], caso["resultado"]));
            }
        }
        assert!(falhas.is_empty(), "decisão diferente do Python:\n{}", falhas.join("\n"));
    }
}
