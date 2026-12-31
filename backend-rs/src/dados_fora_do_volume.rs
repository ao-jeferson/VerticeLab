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
