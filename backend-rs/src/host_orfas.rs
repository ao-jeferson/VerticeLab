//! Pastas de /srv/stacks sem app instalado nem da plataforma, igual a host_admin.orphan_stacks.
//! Só lê: nada é apagado. Sem Docker, o chamador recebe lista vazia (como no Python).
//! Fixture: tests/fixtures/host_orfas_casos.json, gerada por scripts/gera-fixture-orfas.py com Docker falso.

use regex::Regex;
use serde_json::Value;
use std::collections::BTreeSet;

const RESERVADAS: [&str; 8] = ["komodo", "kopia", "stacks", "repos", "builds", "compose", "ssl", "keys"];

/// Igual a app_removal.APP_ID_RE (fullmatch).
fn id_de_app_valido(nome: &str) -> bool {
    Regex::new(r"^[a-z0-9][a-z0-9._-]{0,80}$").map(|re| re.is_match(nome)).unwrap_or(false)
}

/// Nomes de containers e de projetos do Compose que a pasta pode ter.
fn nomes_em_uso(containers: &[Value]) -> BTreeSet<String> {
    let mut nomes = BTreeSet::new();
    for c in containers {
        if let Some(primeiro) = c.get("Names").and_then(Value::as_array).and_then(|n| n.first()).and_then(Value::as_str) {
            nomes.insert(primeiro.trim_start_matches('/').to_string());
        }
        if let Some(projeto) = c.get("Labels").and_then(|l| l.get("com.docker.compose.project")).and_then(Value::as_str) {
            nomes.insert(projeto.to_string());
        }
    }
    nomes
}

/// Igual a orphan_stacks: pastas que não são de container nem de projeto, não são reservadas
/// e têm nome de app válido. Ordenadas.
pub fn orfas(pastas: &[String], containers: &[Value]) -> Vec<String> {
    let em_uso = nomes_em_uso(containers);
    let mut saida: Vec<String> = pastas
        .iter()
        .filter(|p| !em_uso.contains(*p) && !RESERVADAS.contains(&p.as_str()) && id_de_app_valido(p))
        .cloned()
        .collect();
    saida.sort();
    saida
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn orfas_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_orfas_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let pastas: Vec<String> = serde_json::from_value(caso["pastas"].clone()).unwrap();
            let containers: Vec<Value> = if caso["erro"].as_bool().unwrap() {
                Vec::new()
            } else {
                caso["containers"].as_array().unwrap().clone()
            };
            let esperado: Vec<String> = serde_json::from_value(caso["saida"].clone()).unwrap();
            // Docker indisponível: o chamador não tem lista; o Python devolve vazio.
            let resultado = if caso["erro"].as_bool().unwrap() { Vec::new() } else { orfas(&pastas, &containers) };
            assert_eq!(resultado, esperado, "caso: {}", caso["nome"]);
        }
    }
}
