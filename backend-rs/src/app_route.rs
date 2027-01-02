//! Rotas atuais do app no domínio, a partir das labels do compose (app_route.parse_routes no Python).

use regex::Regex;
use serde_json::{json, Value};
use std::collections::BTreeSet;
use std::sync::OnceLock;

fn host_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"Host\(`([^`]+)`\)").unwrap())
}

/// Rotas atuais (principal = router com o nome do app).
pub fn parse_routes(labels: &[String], app_id: &str, dominio: &str) -> Vec<Value> {
    let mut pares: std::collections::HashMap<String, String> = std::collections::HashMap::new();
    for x in labels {
        if let Some((k, v)) = x.split_once('=') {
            pares.insert(k.trim().to_string(), v.trim().to_string());
        }
    }
    let padrao = Regex::new(&format!(r"^traefik\.http\.routers\.({}(?:-\d+)?)\.rule$", regex::escape(app_id))).unwrap();
    let nomes: BTreeSet<String> = pares.keys().filter_map(|k| padrao.captures(k).map(|c| c[1].to_string())).collect();
    let mut nomes: Vec<String> = nomes.into_iter().collect();
    // Ordena como o Python: o nome do app primeiro, depois em ordem de texto.
    nomes.sort_by_key(|n| (n != app_id, n.clone()));
    let mut rotas: Vec<Value> = Vec::new();
    for nome in &nomes {
        let porta = pares.get(&format!("traefik.http.services.{nome}.loadbalancer.server.port")).cloned().unwrap_or_default();
        let https = pares.get(&format!("traefik.http.routers.{nome}.tls")).map(String::as_str) == Some("true")
            || pares.get(&format!("traefik.http.services.{nome}.loadbalancer.server.scheme")).map(String::as_str) == Some("https");
        let regra = pares.get(&format!("traefik.http.routers.{nome}.rule")).cloned().unwrap_or_default();
        for c in host_re().captures_iter(&regra) {
            let host = c[1].to_string();
            let sub = if dominio.is_empty() { host.clone() } else { host.strip_suffix(&format!(".{dominio}")).unwrap_or(&host).to_string() };
            let principal = nome == app_id && !rotas.iter().any(|r| r["primary"] == json!(true));
            rotas.push(json!({
                "subdomain": sub,
                "host": host,
                "primary": principal,
                "port": porta.parse::<u64>().ok(),
                "https": https,
            }));
        }
    }
    rotas
}

/// Corpo de GET /api/apps/{nome}/route (app_route_state). None: compose ausente (404 no handler).
pub fn estado(compose: Option<&str>, app_id: &str, dominio: &str, risco: Value) -> Option<Value> {
    let compose = compose?;
    let servico = crate::protecao_app::routed_service(compose, app_id);
    let labels = servico.clone().unwrap_or_default();
    let host = if servico.is_some() && !dominio.is_empty() { crate::app_endereco::host_de(&labels) } else { String::new() };
    if host.is_empty() {
        return Some(json!({"available": false, "domain": dominio, "host": "", "subdomain": "", "routes": [], "data_risk": risco}));
    }
    let sub = host.strip_suffix(&format!(".{dominio}")).unwrap_or(&host).to_string();
    Some(json!({
        "available": true,
        "domain": dominio,
        "host": host,
        "subdomain": sub,
        "routes": parse_routes(&labels, app_id, dominio),
        "data_risk": risco,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rotas_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/rota_app_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let compose = caso["compose"].as_str().unwrap();
            let dominio = caso["dominio"].as_str().unwrap();
            let mut obtido = estado(Some(compose), "meuapp", dominio, Value::Null).unwrap();
            obtido.as_object_mut().unwrap().remove("data_risk");
            if obtido != caso["esperado"] {
                falhas.push(format!("{dominio}: {obtido} != {}", caso["esperado"]));
            }
        }
        assert!(falhas.is_empty(), "divergências: {falhas:#?}");
    }
}
