//! Detalhe de uma versão do app (parte de /api/apps/{name}/versions), igual a main._version_detail.
//! Os textos do compose (git show de cada versão) entram como dados; quem chama lê o Git.
//! Usa version_notes (le, imagens, mudancas), já trazido da R9 sem alteração.
//! Fixture: tests/fixtures/versao_detalhe_casos.json, gerada pelo Python com os mesmos textos.

use crate::version_notes;
use serde_json::{json, Map, Value};

/// `version`: {sha, subject, author, body}. `compose` é o texto da versão; `compose_antiga` da anterior, se houver.
/// `git_user_name` é lido de GIT_USER_NAME env var; usado para determinar se a versão é "Painel" ou "Git".
pub fn detalhe(version: &Value, compose: &str, compose_antiga: Option<&str>, git_user_name: &str) -> Value {
    let notas = version_notes::le(version["body"].as_str().unwrap_or(""));
    let autor = version["author"].as_str().unwrap_or("");
    let assunto = version["subject"].as_str().unwrap_or("");
    // Pares "servico: imagem@digest" das notas, como dict(item.partition(": ")[::2]).
    let mut registrados: Map<String, Value> = Map::new();
    for item in notas["entering"].as_array().map(Vec::as_slice).unwrap_or(&[]) {
        let texto = item.as_str().unwrap_or("");
        let (chave, valor) = match texto.split_once(": ") {
            Some((c, v)) => (c.to_string(), v.to_string()),
            None => (texto.to_string(), String::new()),
        };
        registrados.insert(chave, json!(valor));
    }
    let origem_nota = notas["origin"].as_str().unwrap_or("");
    let origem = if !origem_nota.is_empty() {
        origem_nota.to_string()
    } else if assunto.contains(" publica ") {
        "Loja".to_string()
    } else if assunto.contains(" atualiza ") {
        "Atualização".to_string()
    } else if autor == git_user_name {
        "Painel".to_string()
    } else {
        "Git".to_string()
    };
    let por_nota = notas["by"].as_str().unwrap_or("");
    let por = if por_nota.is_empty() { autor.to_string() } else { por_nota.to_string() };
    // A ordem é a do arquivo (como o dict do Python): o mapa do YAML preserva a ordem das chaves.
    let ordem = ordem_dos_servicos(compose);
    let mut servicos: Vec<(usize, String, Value)> = version_notes::imagens(compose)
        .into_iter()
        .map(|(servico, referencia)| {
            let posicao = ordem.iter().position(|o| o == &servico).unwrap_or(usize::MAX);
            (posicao, servico, referencia)
        })
        .collect();
    servicos.sort_by(|a, b| (a.0, &a.1).cmp(&(b.0, &b.1)));
    let imagens: Vec<Value> = servicos
        .into_iter()
        .map(|(_, servico, referencia)| {
            let ref_texto = referencia.as_str().unwrap_or("").to_string();
            let usada = registrados.get(&servico).and_then(Value::as_str).unwrap_or(&ref_texto).to_string();
            let digest = usada.split_once('@').map(|(_, d)| d.to_string()).unwrap_or_default();
            json!({"service": servico, "image": ref_texto, "digest": digest})
        })
        .collect();
    let mudancas = match compose_antiga {
        Some(antiga) => version_notes::mudancas(antiga, compose),
        None => Vec::new(),
    };
    json!({
        "by": por,
        "origin": origem,
        "images": imagens,
        "installed": notas["installed"],
        "changes": mudancas,
    })
}

/// Nomes dos serviços na ordem em que aparecem no compose (serde_yaml_ng preserva a ordem do mapa).
pub fn ordem_dos_servicos(compose: &str) -> Vec<String> {
    let Ok(raiz) = serde_yaml_ng::from_str::<serde_yaml_ng::Value>(compose) else { return Vec::new() };
    let Some(mapa) = raiz.get("services").and_then(serde_yaml_ng::Value::as_mapping) else { return Vec::new() };
    mapa.keys().filter_map(|k| k.as_str().map(String::from)).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn detalhe_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/versao_detalhe_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let antiga = caso["compose_antiga"].as_str();
            let git_user = caso["git_user_name"].as_str().unwrap_or("VerticeLab");
            let resultado = detalhe(&caso["version"], caso["compose"].as_str().unwrap(), antiga, git_user);
            assert_eq!(resultado, caso["resultado"], "caso: {}", caso["nome"]);
        }
    }
}
