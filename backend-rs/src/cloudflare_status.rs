//! GET /api/cloudflare (status), igual a cloudflare_api.router().status. Só diz se há túnel e se há
//! token da API guardado; o valor do token nunca sai daqui.
//! Fixture: tests/fixtures/cloudflare_status_casos.json, gerada pelo roteador real do Python com config falsa.

use serde_json::{json, Value};
use std::collections::HashMap;

/// Igual a cloudflare.PERMISSIONS.
pub const PERMISSOES: &str = "Conta > Cloudflare Tunnel > Editar, Zona > DNS > Editar e Zona > Zona > Ler";
/// Chave da config onde fica o token da API (cloudflare_api.KEY).
pub const CHAVE_TOKEN_API: &str = "cloudflare_api_token";

/// Igual ao status(): `dominio` vazio conta como sem domínio.
pub fn status(cfg: &HashMap<String, String>, dominio: &str) -> Value {
    let tem = |k: &str| cfg.get(k).is_some_and(|v| !v.is_empty());
    let usa = !dominio.is_empty() && tem("cloudflare_tunnel_token") && cfg.get("exposure").map(String::as_str) != Some("direct");
    json!({"available": usa, "token": tem(CHAVE_TOKEN_API), "permissions": PERMISSOES})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn status_bate_com_o_python_e_nao_vaza_o_token() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/cloudflare_status_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let cfg: HashMap<String, String> = serde_json::from_value(caso["cfg"].clone()).unwrap();
            let dominio = caso["dominio"].as_str().unwrap();
            let resultado = status(&cfg, dominio);
            assert_eq!(resultado, caso["resultado"], "caso: {}", caso["nome"]);
            assert!(!resultado.to_string().contains("token-ci-falso"), "token na resposta");
        }
    }
}
