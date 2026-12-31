//! Montagem da lista de servidores do Komodo, igual a komodo_setup.list_servers (só a parte pura).
//! As chamadas à API (ListServers, ListStacks, estatísticas) ficam no caller. A chave é a que já
//! está gravada: o Rust não cria chave (isso é a parte de escrita do Python, _ensure_key).
//! Fixture: tests/fixtures/komodo_servidores_casos.json, gerada pelo Python com respostas fixas.
use serde_json::{json, Map, Value};

/// Mesmo PERIPHERY_ADDRESS de app/komodo_setup.py.
pub const PERIPHERY_ADDRESS: &str = "https://verticelab-komodo-periphery:8120";

/// Junta servidores, aplicações (stacks) e estatísticas como o Python. Servidor sem estatística sai com null.
pub fn monta_servidores(servidores: &Value, stacks: &Value, estatisticas: &Map<String, Value>) -> Vec<Value> {
    let mut apps_por_servidor: std::collections::HashMap<String, Vec<String>> = std::collections::HashMap::new();
    if let Some(lista) = stacks.as_array() {
        for stack in lista {
            let servidor = stack["info"]["server_id"].as_str().unwrap_or("").to_string();
            if !servidor.is_empty() {
                apps_por_servidor
                    .entry(servidor)
                    .or_default()
                    .push(stack["name"].as_str().unwrap_or("").to_string());
            }
        }
    }
    let mut saida = Vec::new();
    for s in servidores.as_array().map(|a| a.as_slice()).unwrap_or(&[]) {
        let id = s["id"].as_str().unwrap_or("").to_string();
        let endereco = s["info"]["address"].as_str().unwrap_or("").trim_end_matches('/').to_string();
        let mut apps = apps_por_servidor.get(&id).cloned().unwrap_or_default();
        apps.sort_by_key(|a| a.to_lowercase());
        saida.push(json!({
            "id": id,
            "name": s["name"].as_str().unwrap_or(""),
            "address": endereco,
            "state": s["info"]["state"].as_str().unwrap_or(""),
            "local": endereco == PERIPHERY_ADDRESS,
            "apps": apps,
            "stats": estatisticas.get(&id).cloned().unwrap_or(Value::Null),
        }));
    }
    saida
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lista_de_servidores_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/komodo_servidores_casos.json")).unwrap();
        let estatisticas = f["stats"].as_object().cloned().unwrap_or_default();
        let rust = monta_servidores(&f["servers"], &f["stacks"], &estatisticas);
        assert_eq!(Value::Array(rust), f["saida"]);
        assert_eq!(f["periphery"].as_str().unwrap(), PERIPHERY_ADDRESS);
    }
}
