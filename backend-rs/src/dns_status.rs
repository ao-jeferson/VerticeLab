//! GET /api/dns/status, igual a api/dns.py: AdGuard ou Pi-hole pela URL do ambiente (DNS_API_URL).
//! Só lê o status; nada é gravado. Sem URL, diz "não configurado" sem fazer chamada.
//! Fixture: tests/fixtures/dns_status_casos.json, gerada pela função real do Python com servidores falsos.

use serde_json::{json, Value};
use std::time::Duration;

/// Endereço do status: AdGuard usa /control/status, Pi-hole usa /admin/api.php?summary.
pub fn endereco(url: &str, tipo: &str) -> String {
    if tipo == "adguard" {
        format!("{url}/control/status")
    } else {
        format!("{url}/admin/api.php?summary")
    }
}

/// Monta a resposta a partir do resultado da chamada: código HTTP ou erro de conexão.
/// Igual ao Python: abaixo de 400 é online; senão "HTTP <código>"; erro vira "offline (...)".
pub fn monta(url: &str, tipo: &str, chamada: Result<u16, String>) -> Value {
    if url.is_empty() {
        return json!({"configured": false, "type": tipo, "status": "Não configurado (defina DNS_API_URL)"});
    }
    let status = match chamada {
        Ok(codigo) if codigo < 400 => "online".to_string(),
        Ok(codigo) => format!("HTTP {codigo}"),
        Err(erro) => format!("offline ({erro})"),
    };
    json!({"configured": true, "type": tipo, "status": status})
}

/// Lê DNS_API_URL e DNS_TYPE (padrão adguard, como no Python) e consulta com 2,5 s de limite.
pub async fn consulta() -> Value {
    let url = std::env::var("DNS_API_URL").unwrap_or_default();
    let tipo = std::env::var("DNS_TYPE").unwrap_or_else(|_| "adguard".to_string());
    if url.is_empty() {
        return monta(&url, &tipo, Ok(0));
    }
    let chamada = match reqwest::Client::builder().timeout(Duration::from_millis(2500)).build() {
        Ok(cliente) => match cliente.get(endereco(&url, &tipo)).send().await {
            Ok(r) => Ok(r.status().as_u16()),
            Err(e) => Err(e.to_string()),
        },
        Err(e) => Err(e.to_string()),
    };
    monta(&url, &tipo, chamada)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn status_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/dns_status_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let url = if caso["url"].as_str().unwrap().is_empty() { String::new() } else { "http://x".to_string() };
            let tipo = caso["tipo"].as_str().unwrap();
            let chamada = match &caso["entrada"] {
                Value::Number(n) => Ok(n.as_u64().unwrap() as u16),
                _ => Err("conexão recusada".to_string()),
            };
            let resultado = monta(&url, tipo, chamada);
            if caso["entrada"] == json!("erro") {
                // O texto do erro depende da biblioteca HTTP; o contrato é o prefixo e o resto da forma.
                assert_eq!(resultado["configured"], caso["resultado"]["configured"]);
                assert_eq!(resultado["type"], caso["resultado"]["type"]);
                assert!(resultado["status"].as_str().unwrap().starts_with("offline ("));
            } else {
                assert_eq!(resultado, caso["resultado"], "caso: {}", caso["nome"]);
            }
        }
    }

    #[test]
    fn endereco_por_tipo() {
        assert_eq!(endereco("http://d", "adguard"), "http://d/control/status");
        assert_eq!(endereco("http://d", "pihole"), "http://d/admin/api.php?summary");
    }
}
