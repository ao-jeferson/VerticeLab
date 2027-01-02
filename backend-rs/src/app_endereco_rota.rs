//! Glue de /address (app/main.py::app_public_address e _check_address): lê o Traefik, o container pelo socket
//! e o modo de exposição, e passa tudo para a decisão já provada (app_alcance::decisao).
//! A rota não entra no roteador ainda; a prova usa servidores HTTP locais e o socket Docker falso.

use crate::app_alcance::{alcance_do_host, decisao, problema_do_container, Entradas};
use crate::host_servicos::get_bruto;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::time::Duration;

const LIMITE: Duration = Duration::from_secs(3);

/// Rotas do Traefik (GET /api/http/routers). None se não respondeu ou a resposta não é lista.
pub async fn roteadores(cliente: &reqwest::Client, traefik_url: &str) -> Option<Vec<Value>> {
    let r = cliente.get(format!("{traefik_url}/api/http/routers")).timeout(LIMITE).send().await.ok()?;
    if !r.status().is_success() {
        return None;
    }
    let corpo: Value = r.json().await.ok()?;
    corpo.as_array().cloned()
}

/// Problema do container, lido pelo socket. Sem socket, "" (como DockerException no Python).
pub async fn problema_pelo_socket(nome: &str) -> String {
    match get_bruto(&format!("/containers/{nome}/json")).await {
        Ok(bruto) => match serde_json::from_slice::<Value>(&bruto) {
            Ok(attrs) => problema_do_container(Some(&attrs)),
            Err(_) => String::new(),
        },
        // get_bruto põe o status na mensagem: 404 é container que não existe (NotFound no Python).
        Err(e) if e.contains(" 404") => problema_do_container(None),
        Err(_) => String::new(),
    }
}

/// Modo de exposição direto (DNS apontando para este servidor). Sem configuração lida, não é direto.
pub fn exposicao_direta(cfg: Option<&HashMap<String, String>>) -> bool {
    cfg.and_then(|c| c.get("exposure")).map(String::as_str) == Some("direct")
}

/// Endereço do app: lê o Traefik e o container, classifica o alcance e decide a resposta de /address.
/// `base_host` é https://host em produção; nos testes, o servidor local.
pub async fn checa(
    nome: &str,
    host: &str,
    cfg: Option<&HashMap<String, String>>,
    cliente_traefik: &reqwest::Client,
    traefik_url: &str,
    cliente_host: &reqwest::Client,
    base_host: &str,
    boot_id: &str,
) -> Value {
    let rotas = roteadores(cliente_traefik, traefik_url).await;
    // Como no Python: o container só é lido quando a rota falha, ou quando o Traefik não respondeu.
    let precisa_do_container = match &rotas {
        None => true,
        Some(r) => crate::app_endereco::problema_de_rota(r, host).is_some(),
    };
    let problema_container = if precisa_do_container { problema_pelo_socket(nome).await } else { String::new() };
    let alcance = alcance_do_host(cliente_host, base_host, boot_id).await;
    let codigo_final = if alcance == "here" {
        Some(match cliente_host.get(format!("{base_host}/")).timeout(LIMITE).send().await {
            Ok(r) => r.status().as_u16(),
            Err(_) => 504,
        })
    } else {
        None
    };
    decisao(&Entradas {
        host,
        roteadores: rotas.as_deref(),
        problema_container: &problema_container,
        alcance,
        direto: exposicao_direta(cfg),
        codigo_final,
    })
}

/// Identificador desta execução do backend Rust (o painel compara a prova de alcance com ele).
pub fn boot_id() -> &'static str {
    static BOOT: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    BOOT.get_or_init(|| {
        let agora = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0);
        format!("{}-{agora}", std::process::id())
    })
}

/// Endereço do Traefik: TRAEFIK_API_URL, com o mesmo padrão do Python.
pub fn traefik_url() -> String {
    std::env::var("TRAEFIK_API_URL").unwrap_or_else(|_| "http://verticelab-traefik:8080".into())
}

/// Domínio do app pelos rótulos do compose, na ordem do YAML (como o dict do Python). Vazio se não há.
pub fn host_do_compose(compose: &str, nome: &str) -> String {
    let Ok(raiz) = serde_yaml_ng::from_str::<Value>(compose) else { return String::new() };
    let Some(servico) = raiz.get("services").and_then(|s| s.get(nome)).filter(|s| s.is_object()) else {
        return String::new();
    };
    let rotulos: Vec<String> = match servico.get("labels") {
        Some(Value::Object(mapa)) => mapa
            .iter()
            .map(|(k, v)| match v {
                Value::String(t) => format!("{k}={t}"),
                outro => format!("{k}={}", outro.as_str().map(String::from).unwrap_or_else(|| outro.to_string())),
            })
            .collect(),
        Some(Value::Array(lista)) => lista.iter().filter_map(|x| x.as_str().map(String::from)).collect(),
        _ => Vec::new(),
    };
    crate::app_endereco::host_de(&rotulos)
}

/// Lê o compose do app. Ausente: Ok(None). Ilegível (não é UTF-8, sem permissão): Err, que vira 500
/// como a exceção não tratada do Python. Antes de olhar o domínio, como no Python.
pub fn le_compose(caminho: &std::path::Path) -> Result<Option<String>, ()> {
    if !caminho.exists() {
        return Ok(None);
    }
    std::fs::read_to_string(caminho).map(Some).map_err(|_| ())
}

/// O que a rota faz com o compose, antes da checagem: Err = 500; Ok(None) = state none; Ok(Some(host)) = checa.
pub fn passo_do_compose(lido: Result<Option<String>, ()>, dominio: &str, nome: &str) -> Result<Option<String>, ()> {
    let texto = lido?;
    let host = match texto {
        Some(t) => host_do_compose(&t, nome),
        None => String::new(),
    };
    if dominio.is_empty() || host.is_empty() {
        return Ok(None);
    }
    Ok(Some(host))
}

/// Corpo da prova de alcance (GET /.well-known/verticelab): o identificador desta execução.
pub fn prova_de_alcance() -> Value {
    json!({"boot_id": boot_id()})
}

#[cfg(test)]
mod testes {
    use super::*;
    use serde_json::json;

    type Mapa = HashMap<String, (u16, String)>;

    /// Servidor HTTP local: responde pelo caminho pedido, ou 404.
    async fn servidor(mapa: Mapa) -> String {
        use tokio::io::{AsyncReadExt, AsyncWriteExt};
        let ouvinte = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let base = format!("http://{}", ouvinte.local_addr().unwrap());
        tokio::spawn(async move {
            loop {
                let Ok((mut s, _)) = ouvinte.accept().await else { break };
                let mapa = mapa.clone();
                tokio::spawn(async move {
                    let mut buf = [0u8; 2048];
                    let n = s.read(&mut buf).await.unwrap_or(0);
                    let caminho = String::from_utf8_lossy(&buf[..n]).split_whitespace().nth(1).unwrap_or("").to_string();
                    let (status, corpo) = mapa.get(&caminho).cloned().unwrap_or((404, String::new()));
                    let resposta = format!("HTTP/1.1 {status} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{corpo}", corpo.len());
                    let _ = s.write_all(resposta.as_bytes()).await;
                });
            }
        });
        base
    }

    /// Socket Docker falso: responde o caminho pedido, ou 404. Devolve o caminho do socket.
    fn socket_docker(mapa: Mapa) -> std::path::PathBuf {
        use std::io::{Read, Write};
        let agora = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos();
        let caminho = std::env::temp_dir().join(format!("vl-endereco-{}-{agora}.sock", std::process::id()));
        let _ = std::fs::remove_file(&caminho);
        let ouvinte = std::os::unix::net::UnixListener::bind(&caminho).unwrap();
        std::thread::spawn(move || {
            for fluxo in ouvinte.incoming() {
                let Ok(mut s) = fluxo else { continue };
                let mut buf = [0u8; 2048];
                let n = s.read(&mut buf).unwrap_or(0);
                let alvo = String::from_utf8_lossy(&buf[..n]).split_whitespace().nth(1).unwrap_or("").to_string();
                let (status, corpo) = mapa.get(&alvo).cloned().unwrap_or((404, String::new()));
                let resposta = format!("HTTP/1.0 {status} X\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{corpo}", corpo.len());
                let _ = s.write_all(resposta.as_bytes());
            }
        });
        caminho
    }

    fn container_no_ar() -> String {
        json!({"State": {"Status": "running", "Health": {"Status": "healthy"}}, "NetworkSettings": {"Networks": {"proxy": {}}}}).to_string()
    }

    fn rota_ativa(host: &str) -> String {
        json!([{"provider": "docker", "name": "meuapp@docker", "rule": format!("Host(`{host}`)"), "status": "enabled", "middlewares": []}]).to_string()
    }

    #[tokio::test]
    async fn roteadores_le_o_traefik_e_recusa_erro() {
        let cliente = reqwest::Client::new();
        let base = servidor(HashMap::from([("/api/http/routers".to_string(), (200, rota_ativa("app.exemplo.com")))])).await;
        assert_eq!(roteadores(&cliente, &base).await.unwrap().len(), 1);
        let base = servidor(HashMap::from([("/api/http/routers".to_string(), (500, "erro".to_string()))])).await;
        assert!(roteadores(&cliente, &base).await.is_none());
    }

    #[tokio::test]
    async fn container_pelo_socket_e_checa_o_endereco_ponta_a_ponta() {
        let _trava = crate::host_servicos::TRAVA_DOCKER_HOST.lock().unwrap_or_else(|p| p.into_inner());
        let socket = socket_docker(HashMap::from([
            ("/containers/meuapp/json".to_string(), (200, container_no_ar())),
        ]));
        // SAFETY: a trava acima; só os testes com DOCKER_HOST usam essa variável.
        unsafe { std::env::set_var("DOCKER_HOST", format!("unix://{}", socket.display())) };
        assert_eq!(problema_pelo_socket("meuapp").await, "");
        assert_eq!(problema_pelo_socket("outro").await, "O container do app não foi encontrado.");

        let cliente = reqwest::Client::builder().redirect(reqwest::redirect::Policy::none()).build().unwrap();
        let boot = "boot-rota";
        let prova = json!({"boot_id": boot}).to_string();
        let base = servidor(HashMap::from([
            ("/api/http/routers".to_string(), (200, rota_ativa("app.exemplo.com"))),
            ("/.well-known/verticelab".to_string(), (200, prova.clone())),
            ("/".to_string(), (200, String::new())),
        ]))
        .await;
        // No ar, rota ativa e app respondendo 200: ok.
        let r = checa("meuapp", "app.exemplo.com", None, &cliente, &base, &cliente, &base, boot).await;
        assert_eq!(r["state"], "ok");
        assert_eq!(r["message"], "");

        // Sem rota no Traefik: wrong, com a frase da rota e nada do container (ele está no ar).
        let base = servidor(HashMap::from([
            ("/api/http/routers".to_string(), (200, "[]".to_string())),
            ("/.well-known/verticelab".to_string(), (200, prova.clone())),
        ]))
        .await;
        let r = checa("meuapp", "app.exemplo.com", None, &cliente, &base, &cliente, &base, boot).await;
        assert_eq!(r["state"], "wrong");
        assert_eq!(r["message"], "O Traefik ainda não tem a rota deste app.");

        // Traefik fora do ar: wrong com a frase do Traefik; exposição direta vem da configuração.
        let base = servidor(HashMap::from([("/api/http/routers".to_string(), (500, "x".to_string()))])).await;
        let mut cfg = HashMap::new();
        cfg.insert("exposure".to_string(), "direct".to_string());
        let r = checa("meuapp", "app.exemplo.com", Some(&cfg), &cliente, &base, &cliente, &base, boot).await;
        assert_eq!(r["state"], "wrong");
        assert_eq!(r["message"], "O Traefik deste servidor não responde.");
        assert!(exposicao_direta(Some(&cfg)));
        assert!(!exposicao_direta(None));
        let _ = std::fs::remove_file(&socket);
    }

    /// Prova de integração com o banco: lê setup_config pelo ler_config e compara com o que o Python gravou e leu.
    /// Só roda com VERTICELAB_DATABASE_URL apontando para um banco de TESTE (a suíte normal pula este teste).
    #[tokio::test]
    async fn ler_config_do_banco_bate_com_o_python() {
        let Ok(url) = std::env::var("VERTICELAB_DATABASE_URL") else {
            eprintln!("sem VERTICELAB_DATABASE_URL: prova de integração pulada");
            return;
        };
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/setup_config_casos.json")).unwrap();
        let lido = crate::credenciais::ler_config().await.expect("banco de teste respondeu");
        let esperado: HashMap<String, String> = serde_json::from_value(f["lido"].clone()).unwrap();
        assert_eq!(lido, esperado, "setup_config lido pelo Rust é diferente do que o Python leu");
        assert!(exposicao_direta(Some(&lido)), "a exposição gravada é direct");

        // Banco fora do ar: erro curto, sem derrubar nada. (A porta 1 não tem servidor.)
        unsafe { std::env::set_var("VERTICELAB_DATABASE_URL", "postgres://postgres@127.0.0.1:1/postgres") };
        assert!(crate::credenciais::ler_config().await.is_err());
        unsafe { std::env::set_var("VERTICELAB_DATABASE_URL", url) };
    }

    /// Domínio pelo compose: a mesma saída do app_address.host_of com o app_options do Python.
    #[test]
    fn host_do_compose_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_compose_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in f["casos"].as_array().unwrap() {
            let obtido = host_do_compose(caso["compose"].as_str().unwrap(), caso["nome"].as_str().unwrap());
            if Value::from(obtido.clone()) != caso["resultado"] {
                falhas.push(format!("{}: obtido {obtido:?}, esperado {}", caso["titulo"], caso["resultado"]));
            }
        }
        assert!(falhas.is_empty(), "host do compose diferente do Python:\n{}", falhas.join("\n"));
    }

    /// Compose ausente, inválido, ilegível e domínio vazio: a mesma saída do app_public_address do Python.
    #[test]
    fn compose_sem_host_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_endereco_compose_casos.json")).unwrap();
        let dir = std::env::temp_dir().join(format!("vl-compose-{}", std::process::id()));
        let mut falhas = Vec::new();
        for caso in f["casos"].as_array().unwrap() {
            let _ = std::fs::remove_dir_all(&dir);
            let pasta = dir.join("App").join("meuapp");
            let caminho = pasta.join("docker-compose.yml");
            if let Some(hex) = caso["conteudo_hex"].as_str() {
                std::fs::create_dir_all(&pasta).unwrap();
                let bytes: Vec<u8> = (0..hex.len()).step_by(2).map(|i| u8::from_str_radix(&hex[i..i + 2], 16).unwrap()).collect();
                std::fs::write(&caminho, bytes).unwrap();
            }
            let dominio = caso["dominio"].as_str().unwrap();
            let obtido = passo_do_compose(le_compose(&caminho), dominio, "meuapp");
            let esperado = &caso["resultado"];
            let ok = match (obtido.clone(), esperado.get("erro")) {
                (Err(()), Some(_)) => true,
                (Ok(None), None) => esperado["resposta"]["state"] == "none",
                _ => false,
            };
            if !ok {
                falhas.push(format!("{}: obtido {obtido:?}, esperado {esperado}", caso["titulo"]));
            }
        }
        let _ = std::fs::remove_dir_all(&dir);
        assert!(falhas.is_empty(), "compose diferente do Python:\n{}", falhas.join("\n"));
    }

    #[test]
    fn prova_de_alcance_devolve_o_boot_desta_execucao() {
        assert_eq!(prova_de_alcance()["boot_id"], json!(boot_id()));
    }
}
