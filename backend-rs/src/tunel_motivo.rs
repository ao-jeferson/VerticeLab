//! Motivo do túnel Cloudflare a partir das últimas linhas de log do cloudflared, igual a
//! infra_apply._TUNNEL_LOGS e tunnel_state. A saída é só um rótulo; o texto do log nunca sai.
//! Fixture: tests/fixtures/tunel_motivo_casos.json, gerada pelo Python com um token de teste na linha.

use regex::Regex;
use serde_json::Value;

/// Igual a _TUNNEL_LOGS (sem diferenciar maiúsculas). O último achado vence.
/// Sem achado, "connecting".
pub fn motivo(logs: &str) -> &'static str {
    let re = Regex::new(
        r"(?i)(?P<rejected>Unauthorized|token is not valid)|(?P<network>edge discovery: error|Could not lookup srv|failed to dial|Unable to establish connection)",
    )
    .expect("regex fixa");
    let mut ultimo = "connecting";
    for c in re.captures_iter(logs) {
        if c.name("rejected").is_some() {
            ultimo = "rejected";
        } else if c.name("network").is_some() {
            ultimo = "network";
        }
    }
    ultimo
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn motivo_bate_com_o_python_e_nao_vaza_o_token() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/tunel_motivo_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let logs = caso["logs"].as_str().unwrap();
            let resultado = motivo(logs);
            assert_eq!(Value::String(resultado.to_string()), caso["resultado"], "caso: {}", caso["nome"]);
            assert!(!resultado.contains("eyJ"), "token no resultado");
        }
    }
}
