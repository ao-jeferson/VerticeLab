//! Certificados do Traefik (acme.json), igual a host_certs.certificados. Só lê datas e domínios:
//! a chave privada que está no arquivo nunca sai daqui. A leitura do X.509 usa x509-parser,
//! sem verificação de assinatura (só not_after).
//! Fixture: tests/fixtures/host_certificados_casos.json, gerada por scripts/gera-fixture-orfas.py.

use base64::{engine::general_purpose::STANDARD, Engine};
use chrono::DateTime;
use serde_json::{json, Value};

/// PEM -> DER, lendo só o bloco CERTIFICATE. None se não for um certificado.
fn der_do_pem(pem: &[u8]) -> Option<Vec<u8>> {
    let texto = std::str::from_utf8(pem).ok()?;
    let mut corpo = String::new();
    let mut dentro = false;
    for linha in texto.lines() {
        let linha = linha.trim();
        if linha == "-----BEGIN CERTIFICATE-----" {
            dentro = true;
        } else if linha == "-----END CERTIFICATE-----" {
            break;
        } else if dentro {
            corpo.push_str(linha);
        }
    }
    if corpo.is_empty() {
        return None;
    }
    STANDARD.decode(corpo).ok()
}

/// Igual a _not_after: data de validade em segundos Unix, ou None se o PEM não for válido.
fn fim_do_pem(pem: &[u8]) -> Option<i64> {
    let der = der_do_pem(pem)?;
    let (_, cert) = x509_parser::parse_x509_certificate(&der).ok()?;
    Some(cert.validity().not_after.timestamp())
}

/// Igual a certificados(): `acme` é o conteúdo do acme.json (None se não há arquivo); `agora` em segundos Unix.
pub fn certificados(acme: Option<&Value>, agora: i64) -> Value {
    let Some(dados) = acme else {
        return json!({"arquivo": false, "itens": []});
    };
    let mut itens: Vec<(i64, Value)> = Vec::new();
    if let Some(resolvedores) = dados.as_object() {
        for resolvedor in resolvedores.values() {
            let Some(lista) = resolvedor.get("Certificates").and_then(Value::as_array) else { continue };
            for item in lista {
                let main = item["domain"]["main"].as_str().unwrap_or("").to_string();
                let sans: Vec<String> = item["domain"]["sans"]
                    .as_array()
                    .map(|a| a.iter().filter_map(Value::as_str).map(String::from).collect())
                    .unwrap_or_default();
                let mut nomes = vec![main];
                nomes.extend(sans);
                let Some(pem) = item["certificate"].as_str().and_then(|c| STANDARD.decode(c).ok()) else { continue };
                let Some(fim) = fim_do_pem(&pem) else { continue };
                if !nomes.iter().any(|n| !n.is_empty()) {
                    continue;
                }
                let dominios: Vec<String> = nomes.into_iter().filter(|n| !n.is_empty()).collect();
                // timedelta.days: piso da divisão por um dia (negativo também).
                let dias = (fim - agora).div_euclid(86_400);
                let valido = DateTime::from_timestamp(fim, 0)
                    .map(|d| d.format("%Y-%m-%dT%H:%M:%S+00:00").to_string())
                    .unwrap_or_default();
                itens.push((dias, json!({"dominios": dominios, "valido_ate": valido, "dias_restantes": dias})));
            }
        }
    }
    itens.sort_by_key(|(dias, _)| *dias);
    let lista: Vec<Value> = itens.into_iter().map(|(_, v)| v).collect();
    json!({"arquivo": true, "itens": lista})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn certificados_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_certificados_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let agora = DateTime::parse_from_rfc3339(caso["agora"].as_str().unwrap()).unwrap().timestamp();
            let acme = if caso["acme"].is_null() { None } else { Some(&caso["acme"]) };
            assert_eq!(certificados(acme, agora), caso["resultado"], "caso: {}", caso["nome"]);
        }
    }
}
