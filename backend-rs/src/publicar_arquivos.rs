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

/// Senhas digitadas agora (app_options.secrets): segredo com valor, nome sem espaços, nome repetido fica
/// na primeira posição com o último valor, como um dict do Python.
pub fn segredos(opcoes: &Value) -> Vec<(String, String)> {
    let mut pares: Vec<(String, String)> = Vec::new();
    let Some(itens) = opcoes["env"].as_array() else { return pares };
    for item in itens {
        if !item["secret"].as_bool().unwrap_or(false) {
            continue;
        }
        let valor = item["value"].as_str().unwrap_or("");
        if valor.is_empty() {
            continue;
        }
        let nome = item["name"].as_str().unwrap_or("").trim().to_string();
        match pares.iter_mut().find(|(n, _)| *n == nome) {
            Some(par) => par.1 = valor.to_string(),
            None => pares.push((nome, valor.to_string())),
        }
    }
    pares
}

/// O que a porta de entrada do publish sabe antes de gravar (app/main.py publish_app, depois do compose).
/// Os valores vêm de quem já fez a conta: aviso de dados, erros do compose, imagem que falta no registro,
/// riscos e segredos. `tem_opcoes`: o pedido veio com opções (o Python checa riscos e segredos só então).
pub struct Gate<'a> {
    pub app: &'a str,
    pub tem_opcoes: bool,
    pub aviso_dados: Option<&'a [String]>,
    pub aceita_dados: bool,
    pub erro_compose: Option<&'a str>,
    pub imagem_ausente: Option<&'a str>,
    pub riscos: &'a [String],
    pub aceita_riscos: bool,
    pub segredos: &'a [String],
    pub sync_komodo: bool,
}

/// Primeira recusa do publish, na ordem do Python, com o status e a mensagem dele. None: pode gravar.
/// Autorização de admin (_require_admin) fica fora: é auth, que esta família não mexe.
pub fn recusa(g: &Gate) -> Option<(u16, String)> {
    if let Some(pastas) = g.aviso_dados {
        if !g.aceita_dados {
            return Some((409, format!(
                "Os dados de {} em {} estão só dentro do container e seriam apagados. Copie os dados antes e confirme na tela de instalação.",
                g.app,
                pastas.join(", ")
            )));
        }
    }
    if let Some(erro) = g.erro_compose {
        return Some((400, format!("Nada foi publicado. {erro}")));
    }
    if let Some(imagem) = g.imagem_ausente {
        return Some((409, format!(
            "Nada foi publicado. A imagem {imagem} não foi encontrada no registro. Confira o nome na documentação do app."
        )));
    }
    if g.tem_opcoes && !g.aceita_riscos && !g.riscos.is_empty() {
        return Some((409, format!("Confirme o acesso ao servidor antes de publicar. {}", g.riscos.join(" "))));
    }
    if !g.segredos.is_empty() && g.sync_komodo {
        return Some((409, format!(
            "Este painel usa um Resource Sync do Komodo, que apagaria a senha. Cadastre {} no Komodo e deixe o valor em branco aqui.",
            g.segredos.join(", ")
        )));
    }
    None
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
    fn segredos_batem_com_o_python() {
        let casos: Value = serde_json::from_str(include_str!("../../tests/fixtures/segredos_casos.json")).unwrap();
        for caso in casos.as_array().unwrap() {
            let obtido: Vec<Value> = segredos(&caso["opcoes"]).into_iter().map(|(n, v)| json!([n, v])).collect();
            assert_eq!(obtido, caso["segredos"].as_array().unwrap().clone(), "caso: {}", caso["nome"]);
        }
    }

    fn gate_vazio<'a>() -> Gate<'a> {
        Gate { app: "meuapp", tem_opcoes: false, aviso_dados: None, aceita_dados: false, erro_compose: None,
               imagem_ausente: None, riscos: &[], aceita_riscos: false, segredos: &[], sync_komodo: false }
    }

    #[test]
    fn recusa_respeita_a_ordem_e_as_mensagens_do_python() {
        let pastas = vec!["/dados".to_string()];
        let riscos = vec!["Acesso ao host.".to_string()];
        let segs = vec!["SENHA".to_string(), "TOKEN".to_string()];
        let mut g = gate_vazio();
        assert_eq!(recusa(&g), None);
        g.aviso_dados = Some(&pastas);
        assert_eq!(recusa(&g).unwrap().0, 409);
        assert!(recusa(&g).unwrap().1.starts_with("Os dados de meuapp em /dados estão só dentro do container"));
        g.aceita_dados = true;
        g.erro_compose = Some("YAML inválido.");
        assert_eq!(recusa(&g), Some((400, "Nada foi publicado. YAML inválido.".to_string())));
        g.erro_compose = None;
        g.imagem_ausente = Some("nginx:x");
        assert!(recusa(&g).unwrap().1.contains("A imagem nginx:x não foi encontrada no registro"));
        g.imagem_ausente = None;
        g.tem_opcoes = true;
        g.riscos = &riscos;
        assert_eq!(recusa(&g), Some((409, "Confirme o acesso ao servidor antes de publicar. Acesso ao host.".to_string())));
        g.aceita_riscos = true;
        g.segredos = &segs;
        assert_eq!(recusa(&g), None, "sem Resource Sync, segredo não recusa");
        g.sync_komodo = true;
        assert_eq!(recusa(&g), Some((409, "Este painel usa um Resource Sync do Komodo, que apagaria a senha. Cadastre SENHA, TOKEN no Komodo e deixe o valor em branco aqui.".to_string())));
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
