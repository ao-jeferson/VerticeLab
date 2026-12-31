//! Tamanho dos logs do journald e dos containers, igual a app/host_logs.py.
//! Só mostra; nada aqui apaga ou gira logs. O auxiliar monta as duas pastas
//! só para leitura, sem rede, com DAC_READ_SEARCH, como o Python.

use serde_json::{json, Value};
use std::collections::HashMap;

pub const JOURNAL: &str = "/var/log/journal";
pub const CONTAINERS: &str = "/var/lib/docker/containers";

/// Mesmo script de host_logs._tamanhos.
fn script() -> String {
    format!(
        "du -sb -- \"{JOURNAL}\" 2>/dev/null; \
         find \"{CONTAINERS}\" -mindepth 2 -maxdepth 2 -name \"*-json.log\" -printf \"%s\\t%f\\n\" 2>/dev/null; exit 0"
    )
}

/// Configuração do auxiliar, igual à chamada de host_helper.run do Python.
pub fn configura() -> Value {
    json!({
        "entrypoint": ["sh"],
        "command": ["-c", script()],
        "labels": {},
        "network_mode": "none",
        "environment": {},
        "mounts": [],
        "tmpfs": {},
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": ["DAC_READ_SEARCH"],
        "devices": [],
        "volumes": {
            JOURNAL: { "bind": JOURNAL, "mode": "ro" },
            CONTAINERS: { "bind": CONTAINERS, "mode": "ro" },
        },
        "pid_mode": null,
        "privileged": false,
    })
}

/// Nomes por id a partir da lista de containers do Docker (todos).
/// Sem Docker, mapa vazio, como o _nomes_por_id do Python em erro.
pub fn nomes_por_id(containers: &[Value]) -> HashMap<String, String> {
    let mut nomes = HashMap::new();
    for c in containers {
        let (Some(id), Some(nome)) = (
            c.get("Id").and_then(Value::as_str),
            c.get("Names").and_then(Value::as_array).and_then(|n| n.first()).and_then(Value::as_str),
        ) else {
            continue;
        };
        nomes.insert(id.to_string(), nome.to_string());
    }
    nomes
}

/// Igual a host_logs.tamanhos a partir das linhas do script e dos nomes.
pub fn tamanhos(linhas: &[String], nomes: &HashMap<String, String>) -> Value {
    let mut journal: i64 = 0;
    let mut containers: Vec<(String, i64)> = Vec::new();
    for linha in linhas {
        let partes: Vec<&str> = linha.split('\t').collect();
        if partes.len() != 2 || partes[0].is_empty() || !partes[0].bytes().all(|b| b.is_ascii_digit()) {
            continue;
        }
        let Ok(tamanho) = partes[0].parse::<i64>() else { continue };
        let alvo = partes[1];
        if alvo == JOURNAL {
            journal = tamanho;
        } else if let Some(ident) = alvo.strip_suffix("-json.log") {
            let nome = nomes
                .get(ident)
                .cloned()
                .unwrap_or_else(|| ident.chars().take(12).collect());
            containers.push((nome.trim_start_matches('/').to_string(), tamanho));
        }
    }
    // sort_by é estável, igual ao sorted() do Python com key=-tamanho.
    containers.sort_by(|a, b| b.1.cmp(&a.1));
    let total: i64 = containers.iter().map(|c| c.1).sum();
    json!({
        "journal": journal,
        "containers": containers.iter().take(15)
            .map(|(nome, tamanho)| json!({"nome": nome, "tamanho": tamanho}))
            .collect::<Vec<_>>(),
        "total_containers": total,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tamanhos_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_logs_limpeza_casos.json")).unwrap();
        for caso in f["logs"].as_array().unwrap() {
            let linhas: Vec<String> = serde_json::from_value(caso["linhas"].clone()).unwrap();
            let containers = caso["containers"].as_array().cloned().unwrap_or_default();
            let resultado = tamanhos(&linhas, &nomes_por_id(&containers));
            assert_eq!(resultado, caso["resultado"], "caso: {}", caso["nome"]);
        }
    }

    #[test]
    fn script_e_montagens_iguais_ao_python() {
        let cfg = configura();
        assert_eq!(cfg["command"][1].as_str().unwrap(), script());
        assert_eq!(cfg["volumes"][JOURNAL]["mode"], "ro");
        assert_eq!(cfg["volumes"][CONTAINERS]["mode"], "ro");
        assert_eq!(cfg["network_mode"], "none");
        assert_eq!(cfg["cap_add"][0], "DAC_READ_SEARCH");
    }
}
