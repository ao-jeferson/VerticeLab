//! GET /api/host/networks, igual a app/main.py::list_networks: redes Docker do servidor, sem none e host,
//! em ordem; a padrão é "proxy" quando ela existe.

use serde_json::{json, Value};

/// Nomes de rede como o Python: sem "none" e "host", ordenados.
pub fn nomes_visiveis(nomes: &[String]) -> Vec<String> {
    let mut saida: Vec<String> = nomes.iter().filter(|n| n.as_str() != "none" && n.as_str() != "host").cloned().collect();
    saida.sort();
    saida
}

pub fn resposta(nomes: &[String]) -> Value {
    let visiveis = nomes_visiveis(nomes);
    let padrao = if visiveis.iter().any(|n| n == "proxy") { "proxy" } else { "" };
    json!({"networks": visiveis, "default": padrao})
}

/// Nomes das redes pelo socket do Docker (GET /networks). Erro: None, como o 503 do Python.
pub async fn nomes_do_docker() -> Option<Vec<String>> {
    let bruto = crate::host_servicos::get_bruto("/networks").await.ok()?;
    let lista: Value = serde_json::from_slice(&bruto).ok()?;
    let itens = lista.as_array()?;
    Some(itens.iter().filter_map(|n| n.get("Name").and_then(Value::as_str).map(String::from)).collect())
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn redes_batem_com_o_python() {
        let nomes: Vec<String> = ["host", "proxy", "none", "bridge", "app-x"].iter().map(|s| s.to_string()).collect();
        let r = resposta(&nomes);
        assert_eq!(r["networks"], json!(["app-x", "bridge", "proxy"]));
        assert_eq!(r["default"], json!("proxy"));
        let sem = resposta(&["bridge".to_string()]);
        assert_eq!(sem["default"], json!(""));
    }
}
