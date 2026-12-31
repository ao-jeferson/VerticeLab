//! Dados do app que somem quando o container é recriado, como app/app_data.py (service_mounts, unsaved, version_risk).
//! Só as funções puras; o diff do Docker e as montagens publicadas ficam com quem chama.

use serde_json::{json, Value};

/// Pastas de dados que ficam só dentro do container: não cobertas por nenhuma montagem atual.
pub fn unsaved(caminhos: &[String], atual: &[(String, String)]) -> Vec<String> {
    caminhos
        .iter()
        .filter(|p| !atual.iter().any(|(t, _)| p.as_str() == t || p.starts_with(&format!("{t}/"))))
        .cloned()
        .collect()
}

/// Risco de trocar o compose publicado; None se os dados seguem no lugar (como version_risk no Python).
pub fn version_risk(caminhos: &[String], atual: &[(String, String)], destino: &[(String, String)], em_uso: bool) -> Option<Value> {
    let perdidos = if em_uso { unsaved(caminhos, atual) } else { Vec::new() };
    let atual_nao = unsaved(caminhos, atual);
    let escondidos: Vec<String> = unsaved(caminhos, destino).into_iter().filter(|p| !atual_nao.contains(p)).collect();
    if perdidos.is_empty() && escondidos.is_empty() {
        None
    } else {
        Some(json!({"lost": perdidos, "hidden": escondidos}))
    }
}

/// Montagens do serviço como pares (destino, origem), na ordem do dicionário do Python.
pub fn montagens(compose: &str, servico: &str) -> Vec<(String, String)> {
    service_mounts(compose, servico)
        .as_object()
        .map(|m| m.iter().map(|(k, v)| (k.clone(), v.as_str().unwrap_or("").to_string())).collect())
        .unwrap_or_default()
}

/// Montagens do serviço: destino (sem barra final) -> origem, a partir do YAML do compose (service_mounts).
pub fn service_mounts(compose: &str, servico: &str) -> Value {
    let Ok(doc) = serde_yaml_ng::from_str::<Value>(compose) else { return json!({}) };
    let cfg = doc.get("services").and_then(|s| s.get(servico)).cloned().unwrap_or(Value::Null);
    let itens = cfg.get("volumes").and_then(Value::as_array).cloned().unwrap_or_default();
    let mut achados = serde_json::Map::new();
    for item in itens {
        let (origem, destino) = match &item {
            Value::Object(m) => (m.get("source").cloned().unwrap_or(Value::Null), m.get("target").cloned().unwrap_or(Value::Null)),
            outro => {
                let texto = match outro {
                    Value::String(s) => s.clone(),
                    x => x.to_string(),
                };
                let mut partes = texto.splitn(2, ':');
                let origem = partes.next().unwrap_or("").to_string();
                let resto = partes.next().unwrap_or("");
                let destino = resto.split(':').next().unwrap_or("").to_string();
                (Value::String(origem), Value::String(destino))
            }
        };
        let texto = |v: &Value| match v {
            Value::String(s) => s.clone(),
            Value::Null => String::new(),
            x => x.to_string(),
        };
        let (o, d) = (texto(&origem), texto(&destino));
        if !o.is_empty() && !d.is_empty() {
            achados.insert(d.trim_end_matches('/').to_string(), Value::String(o));
        }
    }
    Value::Object(achados)
}

#[cfg(test)]
mod paridade_python {
    use super::*;

    fn pares(v: &Value) -> Vec<(String, String)> {
        v.as_array().unwrap().iter().map(|p| (p[0].as_str().unwrap().to_string(), p[1].as_str().unwrap().to_string())).collect()
    }

    fn textos(v: &Value) -> Vec<String> {
        v.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect()
    }

    // Casos gerados por tests/gerar_dados_risco_casos.py a partir de app/app_data.py.
    #[test]
    fn dados_de_risco_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/dados_risco_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let e = &caso["entrada"];
            let obtido = match caso["op"].as_str().unwrap() {
                "service_mounts" => service_mounts(e["compose"].as_str().unwrap(), e["service"].as_str().unwrap()),
                "unsaved" => json!(unsaved(&textos(&e["paths"]), &pares(&e["current"]))),
                "version_risk" => version_risk(&textos(&e["paths"]), &pares(&e["current"]), &pares(&e["target"]), e["in_use"].as_bool().unwrap())
                    .unwrap_or(Value::Null),
                outra => panic!("operação desconhecida {outra}"),
            };
            if obtido != caso["saida"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["saida"]));
            }
        }
        assert!(falhas.is_empty(), "dados de risco diferentes do Python:\n{}", falhas.join("\n"));
    }
}
