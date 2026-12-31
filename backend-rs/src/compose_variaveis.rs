//! Variáveis que o compose espera de fora e sem valor padrão, como compose_check.variables no Python.
//! ${NOME}, ${NOME:-padrão}, ${NOME:?mensagem} ou $NOME. $$ é um cifrão comum.

use regex::Regex;
use serde_json::{json, Map, Value};
use std::sync::OnceLock;

fn padrao() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"\$(?:(\$)|\{([A-Za-z_]\w*)(:?[-?+])?|([A-Za-z_]\w*))").unwrap())
}

/// Mapa nome -> true quando o Compose não sobe sem a variável.
pub fn variaveis(texto: &str) -> Value {
    let mut achadas: Map<String, Value> = Map::new();
    for (nome, precisa) in variaveis_ordenadas(texto) {
        achadas.insert(nome, Value::Bool(precisa));
    }
    Value::Object(achadas)
}

/// As variáveis na ordem em que aparecem no arquivo, como o dict do Python:
/// a lista `variables` da prévia sai nessa ordem. Repetida fica na primeira posição,
/// e o "precisa" liga se alguma ocorrência for obrigatória.
pub fn variaveis_ordenadas(texto: &str) -> Vec<(String, bool)> {
    let Ok(raiz) = serde_yaml_ng::from_str::<serde_yaml_ng::Value>(texto) else {
        return Vec::new();
    };
    let mut achadas: Vec<(String, bool)> = Vec::new();
    percorre(&raiz, &mut achadas);
    achadas
}

fn percorre(no: &serde_yaml_ng::Value, achadas: &mut Vec<(String, bool)>) {
    match no {
        serde_yaml_ng::Value::Mapping(m) => m.values().for_each(|v| percorre(v, achadas)),
        serde_yaml_ng::Value::Sequence(s) => s.iter().for_each(|v| percorre(v, achadas)),
        serde_yaml_ng::Value::String(texto) => {
            for m in padrao().captures_iter(texto) {
                let nome = m.get(2).or(m.get(4)).map(|x| x.as_str()).unwrap_or("");
                let regra = m.get(3).map(|x| x.as_str()).unwrap_or("");
                if !nome.is_empty() && !(regra.ends_with('-') || regra.ends_with('+')) {
                    match achadas.iter_mut().find(|(n, _)| n == nome) {
                        Some((_, precisa)) => *precisa = *precisa || regra.ends_with('?'),
                        None => achadas.push((nome.to_string(), regra.ends_with('?'))),
                    }
                }
            }
        }
        _ => {}
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn variaveis_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/variaveis_compose_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let obtido = variaveis(caso["entrada"].as_str().unwrap());
            if obtido != caso["esperado"] {
                falhas.push(format!("{} => {}", caso["entrada"], obtido));
            }
        }
        assert!(falhas.is_empty(), "divergências: {falhas:#?}");
    }
}
