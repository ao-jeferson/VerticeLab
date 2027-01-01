//! Plano de unificação de discos, igual a host_storage.unify_plan (parte pura).
//! O caller passa os containers do Docker e a saída do stat dos devices (pelo auxiliar).
//! Fixture: tests/fixtures/storage_unificacao_casos.json, gerada pelo Python com entradas fixas.
use crate::disco_pastas;
use serde_json::{json, Value};
use std::collections::BTreeMap;

const DESTINO: &str = "/srv/stacks";

fn caminho_seguro(p: &str) -> bool {
    regex::Regex::new(r"^/[A-Za-z0-9._/-]{1,300}$").map(|re| re.is_match(p)).unwrap_or(false)
}

/// Pastas montadas por container em execução (bind com caminho absoluto), sem barra final.
fn montagens_em_uso(containers: &[Value]) -> Vec<String> {
    let mut saida = Vec::new();
    for c in containers {
        if c["State"].as_str() != Some("running") {
            continue;
        }
        for m in c.get("Mounts").and_then(|m| m.as_array()).map(|a| a.as_slice()).unwrap_or(&[]) {
            let origem = m["Source"].as_str().unwrap_or("");
            if m["Type"].as_str() == Some("bind") && origem.starts_with('/') {
                saida.push(origem.trim_end_matches('/').to_string());
            }
        }
    }
    saida
}

/// Pastas de app que o plano confere: caminhos seguros, em ordem. Igual a roots do Python.
pub fn raizes(containers: &[Value]) -> Vec<String> {
    disco_pastas::pastas(containers).keys().filter(|p| caminho_seguro(p)).cloned().collect()
}

/// Igual a unify_plan: itens de pastas em outro disco, ou o erro quando /srv/stacks não existe.
pub fn plano(containers: &[Value], dispositivos: &str) -> Value {
    let donos = disco_pastas::pastas(containers);
    let raizes: Vec<String> = donos.keys().filter(|p| caminho_seguro(p)).cloned().collect();
    let mut dispositivos_por_caminho: BTreeMap<String, String> = BTreeMap::new();
    for linha in dispositivos.lines() {
        if let Some((dev, caminho)) = linha.split_once('\t') {
            dispositivos_por_caminho.insert(caminho.to_string(), dev.to_string());
        }
    }
    let Some(dev_destino) = dispositivos_por_caminho.get(DESTINO).cloned() else {
        return json!({"target": DESTINO, "items": [], "error": "/srv/stacks não existe no servidor."});
    };
    let ocupados = montagens_em_uso(containers);
    let mut itens = Vec::new();
    for caminho in &raizes {
        if caminho == DESTINO || caminho.starts_with(&format!("{DESTINO}/")) {
            continue;
        }
        let Some(dev) = dispositivos_por_caminho.get(caminho) else { continue };
        if *dev == dev_destino {
            continue;
        }
        let nome = caminho.trim_end_matches('/').rsplit('/').next().unwrap_or("");
        let busy = ocupados.iter().any(|b| b == caminho || b.starts_with(&format!("{caminho}/")));
        let apps: Vec<String> = donos[caminho].iter().cloned().collect();
        itens.push(json!({"path": caminho, "target": format!("{DESTINO}/{nome}"), "busy": busy, "apps": apps}));
    }
    json!({"target": DESTINO, "items": itens})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn plano_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/storage_unificacao_casos.json")).unwrap();
        let containers = f["containers"].as_array().unwrap();
        let dispositivos = f["dispositivos"].as_str().unwrap();
        // Ordem dos itens: o Python segue a ordem das raízes (sorted), e o Rust também.
        assert_eq!(plano(containers, dispositivos), f["saida"]);
    }
}
