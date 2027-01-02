//! Casa as pastas de um backup com as que o app usa agora, igual a app_folders.match. Função pura.
//! Fixture: tests/fixtures/casa_pastas_casos.json (scripts/gera-fixture-casa-pastas.py).
use serde_json::Value;
use std::collections::HashSet;

fn usos(pasta: &Value) -> HashSet<(String, String)> {
    pasta["uses"]
        .as_array()
        .map(|v| {
            v.iter()
                .map(|u| (u["service"].as_str().unwrap_or("").to_string(), u["dest"].as_str().unwrap_or("").to_string()))
                .collect()
        })
        .unwrap_or_default()
}

/// Pares (chave salva, chave atual) e as chaves salvas sem destino, na ordem do Python.
pub fn casa(salvas: &[Value], atuais: &[Value]) -> (Vec<(String, String)>, Vec<String>) {
    let mut pares = Vec::new();
    let mut faltando = Vec::new();
    let mut tomadas: HashSet<String> = HashSet::new();
    for antiga in salvas {
        let uso_antigo = usos(antiga);
        let livres: Vec<&Value> = atuais
            .iter()
            .filter(|f| !tomadas.contains(f["key"].as_str().unwrap_or("")))
            .collect();
        let alvo = livres
            .iter()
            .find(|f| usos(f).iter().any(|u| uso_antigo.contains(u)))
            .or_else(|| {
                livres.iter().find(|f| {
                    f["kind"] == antiga["kind"] && f["source"] == antiga["source"]
                })
            });
        match alvo {
            Some(f) => {
                let chave = f["key"].as_str().unwrap_or("").to_string();
                tomadas.insert(chave.clone());
                pares.push((antiga["key"].as_str().unwrap_or("").to_string(), chave));
            }
            None => faltando.push(antiga["key"].as_str().unwrap_or("").to_string()),
        }
    }
    (pares, faltando)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn casa_como_o_python() {
        let casos: Value = serde_json::from_str(include_str!("../../tests/fixtures/casa_pastas_casos.json")).unwrap();
        for c in casos.as_array().unwrap() {
            let salvas = c["salvas"].as_array().unwrap();
            let atuais = c["atuais"].as_array().unwrap();
            let (pares, faltando) = casa(salvas, atuais);
            let pares_obtidos: Vec<Vec<String>> = pares.into_iter().map(|(a, b)| vec![a, b]).collect();
            let pares_esperados: Vec<Vec<String>> = c["pares"]
                .as_array()
                .unwrap()
                .iter()
                .map(|p| p.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect())
                .collect();
            assert_eq!(pares_obtidos, pares_esperados, "caso {}", c["nome"]);
            let faltando_esperado: Vec<String> =
                c["faltando"].as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect();
            assert_eq!(faltando, faltando_esperado, "caso {}", c["nome"]);
        }
    }
}
