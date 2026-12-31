//! Dados do app gravados dentro do container, fora de qualquer pasta (aviso de `unsafe_paths`).
//! Porte de app/app_folders.py::layer_files e unsafe_paths. Módulo separado para a checagem de dados
//! fora de pasta do data_risk da [R9] usar o mesmo código.
//!
//! O diff vem do Docker (`container_changes`). Saber se um caminho é arquivo (não pasta) exige o stat
//! do arquivo dentro do container, que o bollard 0.18 não expõe; quem chama passa esse teste em `e_arquivo`.

use crate::app_folders::{by_app, service_of};
use serde_json::{json, Value};
use std::collections::BTreeSet;

const NOISE_ROOTS: &[&str] = &[
    "/tmp", "/run", "/var/run", "/var/tmp", "/var/log", "/var/cache", "/var/lib/apt", "/var/lib/dpkg",
    "/dev", "/proc", "/sys", "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot",
];
const NOISE_PARTS: &[&str] = &[".cache", "cache", ".npm", "__pycache__", "log", "logs", "tmp", "temp", ".pm2"];

fn inside(path: &str, root: &str) -> bool {
    path == root || path.starts_with(&format!("{root}/"))
}

fn overlap(a: &str, b: &str) -> bool {
    inside(a, b) || inside(b, a)
}

/// Mesmo que `NOISE_NAMES.fullmatch` do Python: sufixos de arquivo temporário e históricos de shell.
fn ruido_no_nome(nome: &str) -> bool {
    [".pid", ".sock", ".lock", ".pyc", ".log"].iter().any(|s| nome.ends_with(s))
        || [".bash_history", ".ash_history", ".python_history", ".psql_history", ".wget-hsts"].contains(&nome)
}

/// Caminhos gravados na camada do container que parecem dados do app (kinds 0 e 1 do Docker).
pub fn layer_files(mudancas: &[Value], montagens: &[String]) -> Vec<String> {
    let caminhos: BTreeSet<String> = mudancas
        .iter()
        .filter(|c| matches!(c.get("Kind").and_then(Value::as_i64), Some(0) | Some(1)))
        .filter_map(|c| c.get("Path").and_then(Value::as_str).map(str::to_string))
        .collect();
    // Python: p.rsplit("/", 1)[0] para cada caminho; o que é pai de outro não entra.
    let pais: BTreeSet<String> = caminhos.iter().map(|p| p.rsplit_once('/').map_or(String::new(), |(a, _)| a.to_string())).collect();
    let mut guardados = Vec::new();
    for caminho in caminhos.difference(&pais) {
        if NOISE_ROOTS.iter().any(|r| inside(caminho, r)) || montagens.iter().any(|m| overlap(caminho, m)) {
            continue;
        }
        let partes: Vec<&str> = caminho.trim_matches('/').split('/').collect();
        let minusculas: Vec<String> = partes.iter().map(|p| p.to_lowercase()).collect();
        if minusculas.iter().any(|p| NOISE_PARTS.contains(&p.as_str())) {
            continue;
        }
        let ultimo = partes.last().copied().unwrap_or("");
        if ruido_no_nome(ultimo) {
            continue;
        }
        guardados.push(caminho.clone());
    }
    guardados
}

/// Por serviço do app, os arquivos fora de pasta (até 5 por serviço). `mudancas_de` lê o diff de um
/// container; `e_arquivo` diz se o caminho é arquivo (não pasta) dentro dele.
pub fn unsafe_paths<M, A>(app: &str, containers: &[Value], mudancas_de: M, e_arquivo: A) -> Result<Vec<Value>, String>
where
    M: Fn(&str) -> Result<Vec<Value>, String>,
    A: Fn(&str, &str) -> bool,
{
    let mut achados = Vec::new();
    for c in by_app(containers).get(app).map(Vec::as_slice).unwrap_or(&[]) {
        let id = c.get("Id").and_then(Value::as_str).unwrap_or("");
        let mudancas = mudancas_de(id)?;
        let montagens: Vec<String> = c
            .get("Mounts")
            .and_then(Value::as_array)
            .map(|v| v.iter().filter_map(|m| m.get("Destination").and_then(Value::as_str).map(str::to_string)).collect())
            .unwrap_or_default();
        // Poucos bastam para avisar: confere só os 30 primeiros e devolve até 5.
        let arquivos: Vec<String> = layer_files(&mudancas, &montagens)
            .into_iter()
            .take(30)
            .filter(|p| e_arquivo(id, p))
            .collect();
        if !arquivos.is_empty() {
            let usados: Vec<String> = arquivos.into_iter().take(5).collect();
            achados.push(json!({ "service": service_of(c), "files": usados }));
        }
    }
    Ok(achados)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn mudanca(caminho: &str, tipo: i64) -> Value {
        json!({ "Path": caminho, "Kind": tipo })
    }

    #[test]
    fn pai_de_outro_caminho_nao_entra_e_ruido_some() {
        let mudancas = vec![
            mudanca("/app/dados", 1),
            mudanca("/app/dados/usuarios.db", 1),
            mudanca("/app/cache/x.bin", 1),
            mudanca("/app/relatorio.log", 1),
            mudanca("/tmp/teste", 1),
            mudanca("/app/apagado", 2),
        ];
        let guardados = layer_files(&mudancas, &[]);
        assert_eq!(guardados, vec!["/app/dados/usuarios.db".to_string()]);
    }

    #[test]
    fn caminho_de_montagem_nao_entra() {
        let mudancas = vec![mudanca("/dados/x.db", 1)];
        assert!(layer_files(&mudancas, &["/dados".to_string()]).is_empty());
    }

    #[test]
    fn unsafe_paths_pede_o_diff_e_filtra_por_arquivo() {
        let containers = vec![json!({
            "Id": "web1",
            "Names": ["/web1"],
            "Labels": { "com.docker.compose.project": "blog", "com.docker.compose.service": "web" },
            "Mounts": [],
            "State": "running",
        })];
        let achados = unsafe_paths(
            "blog",
            &containers,
            |id| {
                assert_eq!(id, "web1");
                Ok(vec![mudanca("/app/banco.sqlite", 1), mudanca("/app/pasta", 1)])
            },
            |_, caminho| caminho == "/app/banco.sqlite",
        )
        .unwrap();
        assert_eq!(achados, vec![json!({ "service": "web", "files": ["/app/banco.sqlite"] })]);
    }
}

/// Caminho do socket do Docker, como o bollard escolhe (DOCKER_HOST ou o padrão).
fn caminho_socket() -> String {
    std::env::var("DOCKER_HOST")
        .ok()
        .and_then(|h| h.strip_prefix("unix://").map(String::from))
        .unwrap_or_else(|| "/var/run/docker.sock".to_string())
}

/// Percent-encoding do caminho da query, como urllib.parse.quote do Python (mantém "/").
fn codifica(caminho: &str) -> String {
    caminho
        .bytes()
        .map(|b| match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' | b'/' => (b as char).to_string(),
            _ => format!("%{b:02X}"),
        })
        .collect()
}

/// Lê o modo do cabeçalho X-Docker-Container-Path-Stat (base64 de JSON). None se não vier.
pub fn modo_do_cabecalho(bruto: &str) -> Option<u64> {
    use base64::{engine::general_purpose::STANDARD, Engine};
    let linha = bruto.lines().find(|l| l.to_ascii_lowercase().starts_with("x-docker-container-path-stat:"))?;
    let valor = linha.splitn(2, ':').nth(1)?.trim();
    let json: Value = serde_json::from_slice(&STANDARD.decode(valor).ok()?).ok()?;
    json.get("mode").and_then(Value::as_u64)
}

/// `e_arquivo` do Python: HEAD em /containers/{id}/archive. Não é arquivo se for pasta (bit de diretório) ou se
/// o caminho sumiu; qualquer falha de leitura conta como "não é arquivo", como no Python.
pub async fn e_arquivo_no_container(id: &str, caminho: &str) -> bool {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    const DIR_BIT: u64 = 1 << 31;
    let Ok(mut socket) = tokio::net::UnixStream::connect(caminho_socket()).await else {
        return false;
    };
    let pedido = format!(
        "HEAD /containers/{id}/archive?path={} HTTP/1.0\r\nHost: docker\r\n\r\n",
        codifica(caminho)
    );
    if socket.write_all(pedido.as_bytes()).await.is_err() {
        return false;
    }
    let mut bruto = Vec::new();
    if socket.read_to_end(&mut bruto).await.is_err() {
        return false;
    }
    let texto = String::from_utf8_lossy(&bruto);
    let primeira = texto.lines().next().unwrap_or("");
    if !primeira.split_whitespace().nth(1).map_or(false, |c| c == "200") {
        return false;
    }
    modo_do_cabecalho(&texto).map_or(false, |m| m & DIR_BIT == 0)
}

#[cfg(test)]
mod stat_tests {
    use super::*;

    #[test]
    fn modo_vem_do_cabecalho_em_base64() {
        // {"mode": 2147484141} em base64: arquivo com bit de diretório.
        let json = r#"{"name":"x","size":3,"mode":2147484141,"mtime":"2026-01-01T00:00:00Z","linkTarget":""}"#;
        use base64::{engine::general_purpose::STANDARD, Engine};
        let cabecalho = format!("HTTP/1.0 200 OK\r\nX-Docker-Container-Path-Stat: {}\r\n\r\n", STANDARD.encode(json));
        assert_eq!(modo_do_cabecalho(&cabecalho), Some(2147484141));
        assert_eq!(modo_do_cabecalho("HTTP/1.0 200 OK\r\n\r\n"), None);
    }

    #[test]
    fn caminho_e_codificado_mantendo_barra() {
        assert_eq!(codifica("/app/meu arquivo.db"), "/app/meu%20arquivo.db");
    }
}
