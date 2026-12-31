//! Portas do servidor ocupadas pelos composes do repositório (_compose_host_ports e _host_ports_in_use no Python).
//! A escuta do servidor entra como argumento: no Python vem de host_net, que lê o próprio host.

use crate::app_options::texto;
use serde_json::Value;
use std::collections::BTreeSet;

pub const RESERVADAS: [i64; 5] = [80, 443, 8000, 9120, 51515];

/// Portas publicadas no host por um compose, nas formas curta e longa.
pub fn portas_do_compose(compose: &str) -> Vec<i64> {
    let Ok(raiz) = serde_yaml_ng::from_str::<Value>(compose) else { return Vec::new() };
    let servicos = raiz.get("services").and_then(Value::as_object).cloned().unwrap_or_default();
    let mut achadas = Vec::new();
    for servico in servicos.values() {
        let Some(itens) = servico.get("ports").and_then(Value::as_array) else { continue };
        for item in itens {
            let host = match item {
                Value::Object(o) => o.get("published").map(texto).unwrap_or_default(),
                outro => {
                    let t = texto(outro);
                    let partes: Vec<&str> = t.split('/').next().unwrap_or("").split(':').collect();
                    if partes.len() > 1 { partes[partes.len() - 2].to_string() } else { String::new() }
                }
            };
            if !host.is_empty() && host.chars().all(|c| c.is_ascii_digit()) {
                if let Ok(n) = host.parse::<i64>() {
                    achadas.push(n);
                }
            }
        }
    }
    achadas
}

/// Portas ocupadas e as que o próprio app já publica. `composes`: (pasta do app, texto do compose).
pub fn em_uso(composes: &[(String, String)], app_id: &str, escutando: &BTreeSet<i64>) -> (BTreeSet<i64>, Vec<i64>) {
    let mut outras: BTreeSet<i64> = BTreeSet::new();
    let mut proprias: Vec<i64> = Vec::new();
    for (pasta, texto_compose) in composes {
        let portas = portas_do_compose(texto_compose);
        if pasta == app_id {
            proprias = portas;
        } else {
            outras.extend(portas);
        }
    }
    let mut ocupadas: BTreeSet<i64> = RESERVADAS.iter().copied().collect();
    ocupadas.extend(outras);
    ocupadas.extend(escutando.iter().filter(|p| !proprias.contains(p)).copied());
    (ocupadas, proprias)
}

/// Porta do host para o app sem domínio (_app_host_port). None: não há porta livre (o Python responde 409).
pub fn porta_do_app(porta: i64, host_port: Option<i64>, usadas: &BTreeSet<i64>, proprias: &[i64], extra: &BTreeSet<i64>) -> Option<i64> {
    if let Some(h) = host_port.filter(|h| *h != 0) {
        return Some(h);
    }
    if let Some(p) = proprias.first().filter(|p| !extra.contains(p)) {
        return Some(*p);
    }
    let mut ocupadas = usadas.clone();
    ocupadas.extend(extra.iter().copied());
    let mut porta_livre = if porta >= 1024 { porta } else { 8080 };
    while ocupadas.contains(&porta_livre) {
        porta_livre += 1;
    }
    (porta_livre <= 65535).then_some(porta_livre)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn portas_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/portas_host_casos.json")).unwrap();
        for c in f["portas"].as_array().unwrap() {
            let obtido = portas_do_compose(c["entrada"].as_str().unwrap());
            let esperado: Vec<i64> = serde_json::from_value(c["esperado"].clone()).unwrap();
            assert_eq!(obtido, esperado, "{}", c["entrada"]);
        }
        for c in f["em_uso"].as_array().unwrap() {
            let pastas: Vec<(String, String)> = c["pastas"].as_object().unwrap().iter().map(|(k, v)| (k.clone(), v.as_str().unwrap().to_string())).collect();
            let escutando: BTreeSet<i64> = serde_json::from_value(c["escutando"].clone()).unwrap();
            let (usadas, proprias) = em_uso(&pastas, c["app"].as_str().unwrap(), &escutando);
            let usadas: Vec<i64> = usadas.into_iter().collect();
            assert_eq!(usadas, serde_json::from_value::<Vec<i64>>(c["esperado"]["usadas"].clone()).unwrap(), "{}", c["nome"]);
            assert_eq!(proprias, serde_json::from_value::<Vec<i64>>(c["esperado"]["proprias"].clone()).unwrap(), "{}", c["nome"]);
        }
    }

    #[test]
    fn porta_do_app_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/portas_host_casos.json")).unwrap();
        for c in f["app"].as_array().unwrap() {
            let usadas: BTreeSet<i64> = serde_json::from_value(c["usadas"].clone()).unwrap();
            let extra: BTreeSet<i64> = serde_json::from_value(c["extra"].clone()).unwrap();
            let proprias: Vec<i64> = serde_json::from_value(c["proprias"].clone()).unwrap();
            let host_port: Option<i64> = c["host_port"].as_i64();
            let obtido = porta_do_app(c["porta"].as_i64().unwrap(), host_port, &usadas, &proprias, &extra);
            assert_eq!(obtido, c["esperado"].as_i64(), "{}", c["nome"]);
        }
    }
}
