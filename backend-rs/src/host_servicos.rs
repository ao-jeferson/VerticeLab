//! Leituras de serviços do host e de espaço do Docker, iguais a app/host_admin.py.
//! Os testes usam tests/fixtures/host_servicos_docker_casos.json, gerado pelo Python.
//! As rotas ainda não estão ligadas: o Python segue atendendo até a paridade do CI.
use serde_json::{json, Value};

/// Mesmo NO_RESTART de app/host_admin.py.
pub const NAO_REINICIAR: &[&str] = &[
    "docker.", "containerd.", "dbus", "systemd-", "networking.", "NetworkManager", "wpa_supplicant",
    "ifup@", "getty@", "serial-getty@", "console-getty.", "user@", "verticelab-update.",
];

/// Igual a str.split(None, 4) do Python: até 4 campos separados por espaço; o resto vem sem espaço inicial.
fn divide_cinco(linha: &str) -> Vec<&str> {
    let mut campos = Vec::new();
    let mut resto = linha.trim_start();
    while !resto.is_empty() && campos.len() < 4 {
        let fim = resto.find(char::is_whitespace).unwrap_or(resto.len());
        campos.push(&resto[..fim]);
        resto = resto[fim..].trim_start();
    }
    if !resto.is_empty() {
        campos.push(resto);
    }
    campos
}

/// Mesmo SERVICES_SCRIPT de app/host_admin.py: serviços em execução ou com falha, mais timers com falha.
pub const SCRIPT_SERVICOS: &str = "
LC_ALL=C systemctl list-units --type=service --state=running,failed --plain --no-legend --no-pager
LC_ALL=C systemctl list-units --type=timer --state=failed --plain --no-legend --no-pager
exit 0
";

/// Mesmo LOGS_SCRIPT de app/host_admin.py: journalctl com os argumentos vindos de fora.
pub const SCRIPT_LOGS: &str = "exec journalctl -o short-iso --no-pager -n 200 \"$@\"";

/// Mesmo UNIT_RE de app/host_admin.py, com fullmatch (âncoras aqui).
pub fn unidade_valida(unidade: &str) -> bool {
    regex::Regex::new(r"^[A-Za-z0-9_][A-Za-z0-9_@.:\\-]{0,200}\.service$")
        .map(|re| re.is_match(unidade))
        .unwrap_or(false)
}

/// Igual a host_admin.services: a linha do systemctl vira um serviço, depois ordenado (falhas primeiro, nome sem caixa).
pub fn servicos(saida: &str, nao_reiniciar: &[&str]) -> Vec<Value> {
    let mut itens: Vec<Value> = Vec::new();
    for linha in saida.lines() {
        let campos = divide_cinco(linha);
        if campos.len() >= 4 {
            let nome = campos[0];
            let estado = campos[2];
            let descricao = if campos.len() > 4 { campos[4] } else { "" };
            let reiniciavel = nome.ends_with(".service") && !nao_reiniciar.iter().any(|p| nome.starts_with(p));
            itens.push(json!({
                "name": nome,
                "state": estado,
                "description": descricao,
                "restartable": reiniciavel,
            }));
        }
    }
    itens.sort_by(|a, b| {
        let fa = a["state"] != "failed";
        let fb = b["state"] != "failed";
        fa.cmp(&fb).then_with(|| {
            a["name"].as_str().unwrap_or("").to_lowercase().cmp(&b["name"].as_str().unwrap_or("").to_lowercase())
        })
    });
    itens
}

fn inteiro(v: &Value, chave: &str) -> i64 {
    v.get(chave).and_then(|x| x.as_i64()).unwrap_or(0)
}

/// Igual a host_admin.docker_usage a partir da resposta de /system/df.
pub fn uso_docker(usage: &Value) -> Value {
    let imagens: Vec<&Value> = usage["Images"].as_array().map(|a| a.iter().collect()).unwrap_or_default();
    let sem_uso: Vec<&Value> = imagens.iter().copied().filter(|i| inteiro(i, "Containers") == 0).collect();
    let cache: Vec<&Value> = usage["BuildCache"]
        .as_array()
        .map(|a| a.iter().filter(|c| !c["InUse"].as_bool().unwrap_or(false)).collect())
        .unwrap_or_default();

    let proprio = |i: &Value| -> i64 { (inteiro(i, "Size") - inteiro(i, "SharedSize").max(0)).max(0) };
    let pendurada = |i: &Value| -> bool {
        let tags = i["RepoTags"].as_array().cloned().unwrap_or_default();
        !tags.iter().any(|t| t.as_str() != Some("<none>:<none>"))
    };

    let mut contagem = 0i64;
    let mut tamanho = 0i64;
    for i in sem_uso.iter().filter(|i| pendurada(i)) {
        contagem += 1;
        tamanho += proprio(i);
    }
    let mut nao_penduradas: Vec<(String, i64)> = sem_uso
        .iter()
        .filter(|i| !pendurada(i))
        .map(|i| (i["RepoTags"][0].as_str().unwrap_or("").to_string(), proprio(i)))
        .collect();
    // sort_by é estável, igual ao sorted() do Python com key=-size.
    nao_penduradas.sort_by(|a, b| b.1.cmp(&a.1));
    let cache_total: i64 = cache
        .iter()
        .filter(|c| !c["Shared"].as_bool().unwrap_or(false))
        .map(|c| inteiro(c, "Size"))
        .sum();

    json!({
        "total": inteiro(usage, "LayersSize"),
        "leftovers": {"count": contagem, "size": tamanho},
        "unused": nao_penduradas.into_iter().map(|(n, s)| json!({"name": n, "size": s})).collect::<Vec<_>>(),
        "cache": cache_total,
    })
}

/// Trava dos testes que trocam DOCKER_HOST: eles não podem rodar ao mesmo tempo.
#[cfg(test)]
pub static TRAVA_DOCKER_HOST: std::sync::Mutex<()> = std::sync::Mutex::new(());

/// Caminho do socket do Docker, como o bollard escolhe com connect_with_defaults (DOCKER_HOST ou o padrão).
pub fn caminho_socket() -> String {
    std::env::var("DOCKER_HOST")
        .ok()
        .and_then(|h| h.strip_prefix("unix://").map(String::from))
        .unwrap_or_else(|| "/var/run/docker.sock".to_string())
}

/// Tira o cabeçalho HTTP e devolve (status_code, corpo). Se vier em partes, junta os pedaços.
fn corpo_http_com_status(bruto: &[u8]) -> Result<(u16, Vec<u8>), String> {
    let fim = bruto.windows(4).position(|w| w == b"\r\n\r\n").ok_or("resposta sem cabeçalho")?;
    let cabecalho = String::from_utf8_lossy(&bruto[..fim]).to_string();
    let corpo = &bruto[fim + 4..];
    let primeira = cabecalho.lines().next().unwrap_or("");
    let status = primeira.split_whitespace().nth(1).and_then(|c| c.parse().ok()).unwrap_or(500);
    let em_partes = cabecalho.lines().any(|l| l.to_ascii_lowercase().starts_with("transfer-encoding:") && l.to_ascii_lowercase().contains("chunked"));
    if !em_partes {
        return Ok((status, corpo.to_vec()));
    }
    let mut saida = Vec::new();
    let mut resto = corpo;
    loop {
        let linha_fim = resto.windows(2).position(|w| w == b"\r\n").ok_or("pedaço sem tamanho")?;
        let tamanho = usize::from_str_radix(String::from_utf8_lossy(&resto[..linha_fim]).trim(), 16).map_err(|_| "tamanho de pedaço inválido")?;
        resto = &resto[linha_fim + 2..];
        if tamanho == 0 {
            return Ok((status, saida));
        }
        if resto.len() < tamanho {
            return Err("pedaço incompleto".into());
        }
        saida.extend_from_slice(&resto[..tamanho]);
        resto = &resto[tamanho + 2..];
    }
}

/// Tira o cabeçalho HTTP e, se vier em partes, junta os pedaços. Recusa status diferente de 200.
pub fn corpo_http(bruto: &[u8]) -> Result<Vec<u8>, String> {
    let (status, corpo) = corpo_http_com_status(bruto)?;
    if status != 200 {
        return Err(format!("status inesperado: HTTP {status}"));
    }
    Ok(corpo)
}

/// GET genérico pelo socket do Docker; devolve (status, corpo em bytes) com chunked já tratado.
/// Usado para rotas que precisam diferenciar status como 404 (container não existe) de erros reais.
pub async fn get_bruto_com_status(caminho: &str) -> Result<(u16, Vec<u8>), String> {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let mut socket = tokio::net::UnixStream::connect(caminho_socket()).await.map_err(|e| format!("socket: {e}"))?;
    let pedido = format!("GET {caminho} HTTP/1.0\r\nHost: docker\r\n\r\n");
    socket.write_all(pedido.as_bytes()).await.map_err(|e| format!("envio: {e}"))?;
    let mut bruto = Vec::new();
    socket.read_to_end(&mut bruto).await.map_err(|e| format!("leitura: {e}"))?;
    corpo_http_com_status(&bruto)
}

/// Chama GET /system/df com type=image e type=build-cache direto no socket, como o Python faz pelo SDK.
/// GET genérico pelo socket do Docker; devolve o corpo (com chunked já tratado).
pub async fn get_bruto(caminho: &str) -> Result<Vec<u8>, String> {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let mut socket = tokio::net::UnixStream::connect(caminho_socket()).await.map_err(|e| format!("socket: {e}"))?;
    let pedido = format!("GET {caminho} HTTP/1.0\r\nHost: docker\r\n\r\n");
    socket.write_all(pedido.as_bytes()).await.map_err(|e| format!("envio: {e}"))?;
    let mut bruto = Vec::new();
    socket.read_to_end(&mut bruto).await.map_err(|e| format!("leitura: {e}"))?;
    corpo_http(&bruto)
}

/// Lista de containers (todos) pelo socket, igual a docker.containers(all=True) do Python.
pub async fn containers_docker() -> Result<Value, String> {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let mut socket = tokio::net::UnixStream::connect(caminho_socket()).await.map_err(|e| format!("socket: {e}"))?;
    socket
        .write_all(b"GET /containers/json?all=1 HTTP/1.0\r\nHost: docker\r\n\r\n")
        .await
        .map_err(|e| format!("envio: {e}"))?;
    let mut bruto = Vec::new();
    socket.read_to_end(&mut bruto).await.map_err(|e| format!("leitura: {e}"))?;
    let corpo = corpo_http(&bruto)?;
    serde_json::from_slice(&corpo).map_err(|e| format!("json: {e}"))
}

pub async fn df_docker() -> Result<Value, String> {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let mut socket = tokio::net::UnixStream::connect(caminho_socket()).await.map_err(|e| format!("socket: {e}"))?;
    socket
        .write_all(b"GET /system/df?type=image&type=build-cache HTTP/1.0\r\nHost: docker\r\n\r\n")
        .await
        .map_err(|e| format!("envio: {e}"))?;
    let mut bruto = Vec::new();
    socket.read_to_end(&mut bruto).await.map_err(|e| format!("leitura: {e}"))?;
    let corpo = corpo_http(&bruto)?;
    serde_json::from_slice(&corpo).map_err(|e| format!("json: {e}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Value {
        let texto = include_str!("../../tests/fixtures/host_servicos_docker_casos.json");
        serde_json::from_str(texto).expect("fixture inválido")
    }

    #[test]
    fn corpo_http_lida_com_corpo_simples_e_em_pedacos() {
        let simples = b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\n{}";
        assert_eq!(corpo_http(simples).unwrap(), b"{}".to_vec());
        let em_pedacos = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n4\r\n{\"a\"\r\n3\r\n:1}\r\n0\r\n\r\n";
        assert_eq!(corpo_http(em_pedacos).unwrap(), b"{\"a\":1}".to_vec());
        assert!(corpo_http(b"HTTP/1.0 500 X\r\n\r\n").is_err());
    }

    #[test]
    fn unidade_aceita_e_recusa_como_o_python() {
        assert!(unidade_valida("nginx.service"));
        assert!(unidade_valida("a@b.service"));
        assert!(!unidade_valida("nginx"));
        assert!(!unidade_valida("nginx.service; rm"));
        assert!(!unidade_valida(".service"));
        assert!(!unidade_valida("nginx.service\n"));
    }

    #[test]
    fn servicos_batem_com_o_python() {
        let f = fixture();
        let saida = f["services"]["saida"].as_str().unwrap();
        let rust = servicos(saida, NAO_REINICIAR);
        assert_eq!(Value::Array(rust), f["services"]["resultado"]);
    }

    #[test]
    fn uso_do_docker_bate_com_o_python() {
        let f = fixture();
        assert_eq!(uso_docker(&f["docker"]["usage"]), f["docker"]["resultado"]);
    }
}
