//! Sugestões de ajuste do host, igual a host_admin.tuning (leitura; nada é aplicado aqui).
//! Os valores vêm do TUNING_SCRIPT pelo auxiliar; as órfãs vêm de host_orfas.
//! Fixture: tests/fixtures/host_tuning_casos.json, gerada por scripts/gera-fixture-orfas.py.

use serde_json::{json, Value};
use std::collections::BTreeMap;

pub const JOURNAL_LIMIT: u64 = 200 * 1000 * 1000;
pub const APT_CACHE_LIMIT: u64 = 100 * 1000 * 1000;

/// Igual a TUNING_SCRIPT do Python.
pub const SCRIPT_AJUSTE: &str = "\necho \"journal=$(du -sb /var/log/journal 2>/dev/null | cut -f1)\"\necho \"apt_cache=$(du -sb /var/cache/apt/archives 2>/dev/null | cut -f1)\"\necho \"autoremove=$(LC_ALL=C apt-get -s autoremove 2>/dev/null | grep -c '^Remv ')\"\necho \"tmp_old=$(find /tmp /var/tmp -xdev -mindepth 1 -mtime +10 2>/dev/null | wc -l)\"\necho \"stacks=$(ls -1 /srv/stacks 2>/dev/null | tr '\n' ' ')\"\necho \"failed=$(LC_ALL=C systemctl list-units --type=service --state=failed --plain --no-legend --no-pager 2>/dev/null | wc -l)\"\nexit 0\n";

/// Igual a _tuning_values: chave=valor por linha; a primeira '=' separa; o valor é aparado.
pub fn valores(saida: &str) -> BTreeMap<String, String> {
    let mut mapa = BTreeMap::new();
    for linha in saida.lines() {
        if let Some((chave, valor)) = linha.split_once('=') {
            mapa.insert(chave.to_string(), valor.trim().to_string());
        }
    }
    mapa
}

/// Igual a number(): só vira número se forem dígitos; senão 0.
fn numero(v: &BTreeMap<String, String>, chave: &str) -> u64 {
    match v.get(chave) {
        Some(s) if !s.is_empty() && s.chars().all(|c| c.is_ascii_digit()) => s.parse().unwrap_or(0),
        _ => 0,
    }
}

/// Igual a tuning(): sugestões na ordem do Python. `orfas` já vem filtrada por host_orfas.
pub fn itens(v: &BTreeMap<String, String>, orfas: &[String]) -> Vec<Value> {
    let mut itens = Vec::new();
    if numero(v, "journal") > JOURNAL_LIMIT {
        itens.push(json!({"id": "journal", "title": "Logs do sistema antigos", "detail": "Logs do journald com mais de 14 dias.", "size": numero(v, "journal"), "apply": true}));
    }
    if numero(v, "apt_cache") > APT_CACHE_LIMIT {
        itens.push(json!({"id": "apt-cache", "title": "Cache do apt", "detail": "Pacotes baixados que já foram instalados.", "size": numero(v, "apt_cache"), "apply": true}));
    }
    if numero(v, "autoremove") > 0 {
        itens.push(json!({"id": "autoremove", "title": "Pacotes órfãos", "detail": format!("{} pacote(s) que nada mais usa.", numero(v, "autoremove")), "size": null, "apply": true}));
    }
    if numero(v, "tmp_old") > 0 {
        itens.push(json!({"id": null, "title": "Arquivos temporários antigos", "detail": format!("{} item(ns) em /tmp e /var/tmp com mais de 10 dias. Confira antes de apagar; o painel não apaga por ora.", numero(v, "tmp_old")), "size": null, "apply": false}));
    }
    for nome in orfas {
        itens.push(json!({"id": null, "orphan": nome, "title": format!("Pasta órfã: {nome}"), "detail": "Em /srv/stacks, sem app instalado. Apagar é definitivo.", "size": null, "apply": false}));
    }
    if numero(v, "failed") > 0 {
        itens.push(json!({"id": null, "title": "Serviços com falha", "detail": format!("{} serviço(s) parado(s) por erro. Veja em Serviços e logs.", numero(v, "failed")), "size": null, "apply": false}));
    }
    itens
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::host_orfas;

    #[test]
    fn ajuste_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_tuning_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let saida = caso["saida"].as_str().unwrap();
            let v = valores(saida);
            let pastas: Vec<String> = v.get("stacks").map(|s| s.split_whitespace().map(String::from).collect()).unwrap_or_default();
            // Docker indisponível: o Python devolve lista vazia de órfãs.
            let orfas = if caso["erro"].as_bool().unwrap() {
                Vec::new()
            } else {
                host_orfas::orfas(&pastas, caso["containers"].as_array().unwrap())
            };
            let esperado = caso["itens"].as_array().unwrap().clone();
            assert_eq!(itens(&v, &orfas), esperado, "caso: {}", caso["nome"]);
        }
    }
}
