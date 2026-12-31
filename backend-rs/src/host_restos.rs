//! Restos de apps removidos em /srv/stacks (dados e compose sem app instalado), igual a host_orphans.orfaos.
//! Só lista: nada é apagado. A leitura do `du` e a lista de containers vêm de fora.
//! Fixture: tests/fixtures/host_restos_casos.json, gerada por scripts/gera-fixture-orfas.py.

use regex::Regex;
use serde_json::{json, Value};
use std::collections::BTreeSet;

const STACKS: &str = "/srv/stacks";
const RESERVADAS: [&str; 8] = ["komodo", "kopia", "stacks", "repos", "builds", "compose", "ssl", "keys"];

/// `instalados`: nomes de containers e projetos, já em minúsculas (como no Python).
pub fn orfaos(linhas: &[String], instalados: &BTreeSet<String>) -> Value {
    let id_valido = Regex::new(r"^[a-z0-9][a-z0-9._-]{0,80}$").expect("regex fixa");
    let mut itens: Vec<(u64, String, Value)> = Vec::new();
    for linha in linhas {
        let Some((tam, caminho)) = linha.split_once('\t') else { continue };
        if tam.is_empty() || !tam.chars().all(|c| c.is_ascii_digit()) {
            continue;
        }
        let tamanho: u64 = tam.parse().unwrap_or(0);
        let (tipo, nome) = if let Some(resto) = caminho.strip_prefix(&format!("{STACKS}/stacks/")) {
            let _ = resto;
            ("compose", caminho.rsplit('/').next().unwrap_or(""))
        } else if caminho.starts_with(&format!("{STACKS}/")) {
            ("dados", caminho.rsplit('/').next().unwrap_or(""))
        } else {
            continue;
        };
        if !id_valido.is_match(nome) || RESERVADAS.contains(&nome) || instalados.contains(&nome.to_lowercase()) {
            continue;
        }
        itens.push((tamanho, caminho.to_string(), json!({"pasta": caminho, "nome": nome, "tipo": tipo, "tamanho": tamanho})));
    }
    // Ordem do Python: maior tamanho primeiro; empate pelo caminho.
    itens.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
    let total: u64 = itens.iter().map(|i| i.0).sum();
    let lista: Vec<Value> = itens.into_iter().map(|i| i.2).collect();
    json!({"itens": lista, "total": total})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn restos_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_restos_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let linhas: Vec<String> = serde_json::from_value(caso["linhas"].clone()).unwrap();
            let instalados: BTreeSet<String> = caso["containers"]
                .as_array()
                .unwrap()
                .iter()
                .flat_map(|c| {
                    let mut v = vec![c["Names"][0].as_str().unwrap().trim_start_matches('/').to_lowercase()];
                    if let Some(p) = c["Labels"].get("com.docker.compose.project").and_then(Value::as_str) {
                        v.push(p.to_lowercase());
                    }
                    v
                })
                .collect();
            assert_eq!(orfaos(&linhas, &instalados), caso["resultado"], "caso: {}", caso["nome"]);
        }
    }
}
