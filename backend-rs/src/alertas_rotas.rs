//! Rotas publicadas pelo Traefik, iguais a app/app_route.py::from_routers e app/main.py::_build_routes.
//! Lê o mesmo tests/fixtures/rotas_traefik_casos.json que tests/test_rotas_traefik_parity.py.
#![allow(dead_code)]

use serde_json::{json, Value};
use std::time::Duration;

/// Igual a app_route.responds: 2xx/3xx, e 401/403 (o serviço está de pé e só pede login).
pub fn responds(code: u16) -> bool {
    (200..400).contains(&code) || code == 401 || code == 403
}

/// Primeiro Host(`...`) da regra, como a expressão do Python: nome não vazio sem crase, seguido de `).
fn host_da_regra(rule: &str) -> Option<&str> {
    let marca = "Host(`";
    let mut inicio = 0;
    while let Some(pos) = rule[inicio..].find(marca) {
        let depois = inicio + pos + marca.len();
        if let Some(fim) = rule[depois..].find('`') {
            let host = &rule[depois..depois + fim];
            if !host.is_empty() && rule[depois + fim + 1..].starts_with(')') {
                return Some(host);
            }
        }
        inicio = depois;
    }
    None
}

/// Rotas do Traefik a partir dos routers do provedor docker. ok e http_code entram depois, pela checagem.
pub fn from_routers(routers: &[Value]) -> Vec<Value> {
    routers
        .iter()
        .filter(|r| r["provider"].as_str() == Some("docker"))
        .filter_map(|r| {
            let rule = r["rule"].as_str().unwrap_or("");
            let host = host_da_regra(rule)?;
            let name = r["name"].as_str().unwrap_or("").split('@').next().unwrap_or("").to_string();
            let meios: Vec<String> = r["middlewares"]
                .as_array()
                .map(|a| a.iter().map(|m| m.as_str().unwrap_or("").to_string()).collect())
                .unwrap_or_default();
            let tem = |sufixo: &str| meios.iter().any(|m| m.split('@').next().unwrap_or("") == format!("{name}-{sufixo}"));
            Some(json!({
                "name": name,
                "host": host,
                "url": format!("https://{host}"),
                "rule": rule,
                "ratelimit": tem("ratelimit"),
                "geoblock": tem("geoblock"),
            }))
        })
        .collect()
}

/// Checagem de uma rota: (ok, código). Erro de conexão vira ok false, código 0.
pub async fn checa(client: &reqwest::Client, url: &str) -> (bool, u16) {
    match client.get(url).timeout(Duration::from_secs(2)).send().await {
        Ok(r) => {
            let code = r.status().as_u16();
            (responds(code), code)
        }
        Err(_) => (false, 0),
    }
}

/// Monta a lista do alerta como _build_routes: routers do Traefik, depois a saúde de cada rota.
pub async fn monta(client: &reqwest::Client, traefik_url: &str, domain: &str) -> Value {
    if domain.is_empty() {
        return json!({"routes": []});
    }
    let resp = client
        .get(format!("{traefik_url}/api/http/routers"))
        .timeout(Duration::from_secs(3))
        .send()
        .await
        .and_then(|r| r.error_for_status());
    let routers: Vec<Value> = match resp {
        Ok(r) => match r.json().await {
            Ok(v) => v,
            Err(e) => return json!({"routes": [], "error": e.to_string()}),
        },
        Err(e) => return json!({"routes": [], "error": e.to_string()}),
    };
    let mut routes = from_routers(&routers);
    let checagens = futures_util::future::join_all(routes.iter().map(|r| {
        let url = r["url"].as_str().unwrap_or("").to_string();
        async move { checa(client, &url).await }
    }))
    .await;
    for (route, (ok, code)) in routes.iter_mut().zip(checagens) {
        route["ok"] = json!(ok);
        route["http_code"] = json!(code);
    }
    json!({"routes": routes})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lista_e_resposta_batem_com_o_fixture_do_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/rotas_traefik_casos.json")).unwrap();
        for caso in f["rotas"].as_array().unwrap() {
            let routers = caso["routers"].as_array().unwrap();
            assert_eq!(Value::Array(from_routers(routers)), caso["esperado"], "{}", caso["nome"]);
        }
        for caso in f["resposta"].as_array().unwrap() {
            let codigo = caso["codigo"].as_u64().unwrap() as u16;
            assert_eq!(json!(responds(codigo)), caso["esperado"], "{codigo}");
        }
    }
}
