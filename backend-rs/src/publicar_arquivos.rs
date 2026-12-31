//! Arquivos que o POST /api/publish gravaria em apps/<app>/, sem gravar (app/main.py publish_app).
//! env_exemplo é app_options.env_example; a escolha entre opções e env_vars/env_example segue o Python.
//! Casos: tests/gerar_env_exemplo_casos.py.

use serde_json::Value;

/// Conteúdo do .env.example: NOME=valor por linha, senha em branco (app_options.env_example).
pub fn env_exemplo(opcoes: &Value) -> String {
    let mut texto = String::new();
    if let Some(itens) = opcoes["env"].as_array() {
        for item in itens {
            let nome = item["name"].as_str().unwrap_or("").trim();
            let segredo = item["secret"].as_bool().unwrap_or(false);
            let valor = if segredo { "" } else { item["value"].as_str().unwrap_or("") };
            texto.push_str(&format!("{nome}={valor}\n"));
        }
    }
    texto
}

/// Arquivos do publish, como (nome, conteúdo). `existe_exemplo`: se já há .env.example no app, um texto vazio
/// ainda é gravado (o Python sobrescreve). Sem .env.example e sem texto, o arquivo não é gerado.
pub fn arquivos_do_pedido(corpo: &Value, compose: &str, existe_exemplo: bool) -> Vec<(&'static str, String)> {
    let mut arquivos = vec![("docker-compose.yml", compose.to_string())];
    let env: Option<String> = if !corpo["options"].is_null() {
        Some(env_exemplo(&corpo["options"]))
    } else {
        corpo["env_vars"]
            .as_str()
            .filter(|s| !s.is_empty())
            .or(corpo["env_example"].as_str())
            .map(String::from)
    };
    if let Some(texto) = env {
        if !texto.is_empty() || existe_exemplo {
            arquivos.push((".env.example", texto));
        }
    }
    arquivos
}

#[cfg(test)]
mod testes {
    use super::*;
    use serde_json::json;

    #[test]
    fn env_exemplo_bate_com_o_python() {
        let casos: Value = serde_json::from_str(include_str!("../../tests/fixtures/env_exemplo_casos.json")).unwrap();
        for caso in casos.as_array().unwrap() {
            let obtido = env_exemplo(&caso["opcoes"]);
            assert_eq!(obtido, caso["texto"].as_str().unwrap(), "caso: {}", caso["nome"]);
        }
    }

    #[test]
    fn com_opcoes_usa_o_env_das_opcoes() {
        let corpo = json!({"options": {"env": [{"name": "A", "value": "1", "secret": false}]}, "env_vars": "X=9"});
        let arquivos = arquivos_do_pedido(&corpo, "c", false);
        assert_eq!(arquivos[1], (".env.example", "A=1\n".to_string()));
    }

    #[test]
    fn sem_opcoes_usa_env_vars_e_depois_env_example() {
        let so_exemplo = json!({"env_example": "B=2\n"});
        assert_eq!(arquivos_do_pedido(&so_exemplo, "c", false)[1].1, "B=2\n");
        let com_vars = json!({"env_vars": "A=1\n", "env_example": "B=2\n"});
        assert_eq!(arquivos_do_pedido(&com_vars, "c", false)[1].1, "A=1\n");
    }

    #[test]
    fn sem_texto_nao_grava_env() {
        // Sem env_vars nem env_example (None no Python): nada é gravado, mesmo se já existir arquivo.
        let corpo = json!({"env_vars": "", "env_example": null});
        assert_eq!(arquivos_do_pedido(&corpo, "c", false).len(), 1);
        assert_eq!(arquivos_do_pedido(&corpo, "c", true).len(), 1);
        let vazio = json!({"options": {"env": []}});
        assert_eq!(arquivos_do_pedido(&vazio, "c", false).len(), 1, "options vazias e sem arquivo antigo: nada a gravar");
        assert_eq!(arquivos_do_pedido(&vazio, "c", true).len(), 2, "options vazias com arquivo antigo: grava o vazio");
    }
}
