//! Lista de commits de um app a partir da saída do git log, como parse_commits em app/git_log.py.
//! Só a leitura da saída; o git em si e o caminho do app ficam fora deste módulo.

use serde_json::{json, Value};

/// Linhas no formato %h|%cI|%an|%s viram commits; as que não têm 4 partes são ignoradas.
/// Normaliza datas ISO 8601: Z → +00:00 para paridade com Python (git %cI retorna em UTC com Z).
pub fn parse_commits(saida: &str) -> Vec<Value> {
    saida
        .lines()
        .filter_map(|linha| {
            let partes: Vec<&str> = linha.splitn(4, '|').collect();
            if partes.len() == 4 {
                // Git retorna ISO 8601 com Z quando UTC. Python espera +00:00.
                let mut data = partes[1].to_string();
                if data.ends_with('Z') {
                    data.pop();
                    data.push_str("+00:00");
                }
                Some(json!({"hash": partes[0], "date": data, "author": partes[2], "message": partes[3]}))
            } else {
                None
            }
        })
        .collect()
}

#[cfg(test)]
mod paridade_python {
    use super::*;

    // Casos gerados por tests/gerar_commits_casos.py a partir de app/git_log.py.
    #[test]
    fn commits_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/commits_app_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let obtido = json!(parse_commits(caso["entrada"].as_str().unwrap()));
            if obtido != caso["saida"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["saida"]));
            }
        }
        assert!(falhas.is_empty(), "commits diferentes do Python:\n{}", falhas.join("\n"));
    }

    #[test]
    fn normaliza_z_para_offset() {
        let entrada = "abc123|2027-01-02T11:06:34Z|Teste|commit com Z";
        let resultado = parse_commits(entrada);
        assert_eq!(resultado.len(), 1);
        assert_eq!(resultado[0]["date"], "2027-01-02T11:06:34+00:00");
    }
}
