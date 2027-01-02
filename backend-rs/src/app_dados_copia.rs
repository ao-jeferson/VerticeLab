//! Dados do app que ficam só dentro do container (app_data.py: service_mounts, unsaved, copy_commands).
//! Casos: tests/fixtures/copia_dados_casos.json (tests/gerar_copia_dados_casos.py, funções reais do Python).

use crate::dados_risco::montagens;
use crate::stacks_ro::RAIZ_STACKS;
use serde_json::Value;

/// Texto de um valor solto do YAML, como str() do Python. Nulo vira vazio (o Python pula com `if source`).
fn texto(v: Option<&Value>) -> String {
    match v {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(outro) => outro.to_string(),
    }
}

/// {pasta no container: pasta no servidor} do serviço no compose (service_mounts). YAML inválido ou sem
/// o serviço vira lista vazia. Pasta repetida fica com o último valor, na posição da primeira (dict do Python).
pub fn montadas_do_servico(compose: &str, servico: &str) -> Vec<(String, String)> {
    let Ok(doc) = serde_yaml_ng::from_str::<Value>(compose) else { return Vec::new() };
    let Some(cfg) = doc.get("services").and_then(|s| s.get(servico)) else { return Vec::new() };
    let Some(itens) = cfg.get("volumes").and_then(Value::as_array) else { return Vec::new() };
    let mut saida: Vec<(String, String)> = Vec::new();
    for item in itens {
        let (origem, alvo) = match item.as_object() {
            Some(m) => (texto(m.get("source")), texto(m.get("target"))),
            None => {
                let s = texto(Some(item));
                match s.split_once(':') {
                    Some((o, resto)) => (o.to_string(), resto.split(':').next().unwrap_or("").to_string()),
                    None => (s.clone(), String::new()),
                }
            }
        };
        if origem.is_empty() || alvo.is_empty() {
            continue;
        }
        let alvo = alvo.trim_end_matches('/').to_string();
        match saida.iter_mut().find(|(c, _)| *c == alvo) {
            Some(par) => par.1 = origem,
            None => saida.push((alvo, origem)),
        }
    }
    saida
}

/// Pastas que não estão dentro de nenhuma montagem atual (unsaved): somem quando o container é recriado.
pub fn nao_salvas(pastas: &[String], montadas: &[(String, String)]) -> Vec<String> {
    pastas
        .iter()
        .filter(|p| !montadas.iter().any(|(t, _)| *p == t || p.starts_with(&format!("{t}/"))))
        .cloned()
        .collect()
}

/// Passos para copiar os dados antes de publicar de novo (copy_commands). Não são executados pelo painel.
pub fn comandos_de_copia(app: &str, faltam: &[String], montadas: &[(String, String)]) -> Vec<String> {
    let destino = montagens(app, faltam, montadas, RAIZ_STACKS);
    let mut cmds = vec![format!("sudo docker stop {app}")];
    for caminho in faltam {
        if let Some((_, host)) = destino.iter().find(|(c, _)| c == caminho) {
            cmds.push(format!("sudo mkdir -p {host}"));
            cmds.push(format!("sudo docker cp -a {app}:{caminho}/. {host}/"));
        }
    }
    cmds
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn copia_de_dados_bate_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/copia_dados_casos.json")).unwrap();
        for c in casos {
            let nome = c["nome"].as_str().unwrap();
            let montadas: Vec<(String, String)> = c["montadas"]
                .as_array()
                .unwrap()
                .iter()
                .map(|p| (p[0].as_str().unwrap().to_string(), p[1].as_str().unwrap().to_string()))
                .collect();
            let obtido = montadas_do_servico(c["compose"].as_str().unwrap(), c["servico"].as_str().unwrap());
            assert_eq!(obtido, montadas, "montadas: {nome}");
            let pastas: Vec<String> = c["pastas"].as_array().unwrap().iter().map(|p| p.as_str().unwrap().to_string()).collect();
            let faltam: Vec<String> = c["faltam"].as_array().unwrap().iter().map(|p| p.as_str().unwrap().to_string()).collect();
            assert_eq!(nao_salvas(&pastas, &montadas), faltam, "faltam: {nome}");
            if !faltam.is_empty() {
                let cmds: Vec<String> = c["comandos"].as_array().unwrap().iter().map(|p| p.as_str().unwrap().to_string()).collect();
                assert_eq!(comandos_de_copia(c["app"].as_str().unwrap(), &faltam, &montadas), cmds, "comandos: {nome}");
            }
        }
    }
}

/// Aviso de dados do preview (_data_warning): None se o app não tem compose gravado ou se todos os dados
/// estão no servidor. `pastas` são as do pedido (_data_folders). `existe`: o container do app está no Docker.
pub fn aviso_de_dados(existe: bool, compose_gravado: Option<&str>, app: &str, pastas: &[String]) -> Option<Value> {
    if !existe {
        return None;
    }
    let montadas = montadas_do_servico(compose_gravado?, app);
    let faltam = nao_salvas(pastas, &montadas);
    if faltam.is_empty() {
        return None;
    }
    let comandos = comandos_de_copia(app, &faltam, &montadas);
    Some(serde_json::json!({"folders": faltam, "commands": comandos}))
}

#[cfg(test)]
mod aviso_tests {
    use super::*;

    #[test]
    fn aviso_bate_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/aviso_preview_casos.json")).unwrap();
        for c in casos {
            let nome = c["nome"].as_str().unwrap();
            let pastas: Vec<String> = c["pastas"].as_array().unwrap().iter().map(|p| p.as_str().unwrap().to_string()).collect();
            let compose = c["compose"].as_str();
            let obtido = aviso_de_dados(true, compose, c["app"].as_str().unwrap(), &pastas);
            assert_eq!(obtido, if c["aviso"].is_null() { None } else { Some(c["aviso"].clone()) }, "aviso: {nome}");
        }
        // Sem container no Docker, nada é avisado, mesmo com dados fora.
        assert_eq!(aviso_de_dados(false, Some("services:\n  meuapp:\n    image: x\n"), "meuapp", &["/data".to_string()]), None);
    }
}
