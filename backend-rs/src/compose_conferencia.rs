//! compose_check.check: regras estruturais e, sem erro estrutural, o erro do Docker Compose.
//! Os casos estruturais saem de tests/gerar_compose_check_casos.py, que roda o Python sem o Docker.

use regex::Regex;
use serde_json::{json, Value};

fn problema(mensagem: String, linha: Option<usize>) -> Value {
    json!({"line": linha, "message": mensagem})
}

/// Número da primeira linha com a chave (como _line no Python), ou None.
fn linha_de(texto: &str, chave: &str) -> Option<usize> {
    let re = Regex::new(&format!(r#"^\s*["']?{}["']?\s*:"#, regex::escape(chave))).ok()?;
    texto.lines().position(|l| re.is_match(l)).map(|i| i + 1)
}

/// Verdadeiro para o que o Python considera verdadeiro (not not x).
fn verdadeiro(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|x| x != 0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

/// Origem e destino de uma montagem, como app_options.mount.
fn montagem(item: &Value) -> (String, String) {
    if let Value::Object(o) = item {
        let texto = |k: &str| match o.get(k) {
            None | Some(Value::Null) => String::new(),
            Some(Value::String(s)) => s.clone(),
            Some(outro) => outro.to_string(),
        };
        return (texto("source"), texto("target"));
    }
    let texto = match item {
        Value::String(s) => s.clone(),
        outro => outro.to_string(),
    };
    let partes: Vec<&str> = texto.split(':').collect();
    if partes.len() > 1 {
        (partes[0].to_string(), partes[1].to_string())
    } else {
        (String::new(), partes[0].to_string())
    }
}

/// {errors, warnings} do compose. `erro_compose` é o que o Docker Compose disse ("" se aceitou ou não rodou).
/// None quando o YAML é inválido: a mensagem de erro é do PyYAML, então quem responde é o Python.
pub fn conferir(texto: &str, app_id: &str, erro_compose: &str) -> Option<Value> {
    let mut erros: Vec<Value> = Vec::new();
    let mut avisos: Vec<Value> = Vec::new();
    let raiz: Value = match serde_yaml_ng::from_str(texto) {
        Ok(v) => v,
        Err(_) => return None,
    };
    let servicos = raiz.get("services").and_then(Value::as_object).filter(|m| !m.is_empty());
    let Some(servicos) = servicos else {
        erros.push(problema("Falta a seção services, com pelo menos um serviço.".into(), linha_de(texto, "services")));
        return Some(json!({"errors": erros, "warnings": avisos}));
    };
    for (nome, servico) in servicos {
        match servico.as_object() {
            None => erros.push(problema(format!("O serviço {nome} está vazio ou com o recuo errado."), linha_de(texto, nome))),
            Some(o) if !verdadeiro(o.get("image")) => erros.push(problema(
                format!("O serviço {nome} não tem image. O painel instala só imagens prontas."),
                linha_de(texto, nome),
            )),
            _ => {}
        }
    }
    match servicos.get(app_id) {
        None => erros.push(problema(
            format!("Um dos serviços precisa se chamar {app_id}: é por esse nome que o painel controla o app."),
            linha_de(texto, "services"),
        )),
        Some(s) => {
            if let Some(o) = s.as_object() {
                if o.get("container_name").and_then(Value::as_str) != Some(app_id) {
                    erros.push(problema(format!("O serviço {app_id} precisa de container_name: {app_id}."), linha_de(texto, app_id)));
                }
            }
        }
    }
    if !erros.is_empty() {
        return Some(json!({"errors": erros, "warnings": avisos}));
    }
    if !erro_compose.is_empty() {
        erros.push(problema(format!("O Docker Compose recusou o arquivo: {erro_compose}"), None));
        return Some(json!({"errors": erros, "warnings": avisos}));
    }
    for (nome, servico) in servicos {
        let volumes = servico.get("volumes").and_then(Value::as_array).cloned().unwrap_or_default();
        for item in &volumes {
            let (origem, destino) = montagem(item);
            if !origem.starts_with('/') {
                avisos.push(problema(
                    format!("{nome}: {destino} não usa uma pasta do servidor em /srv/stacks/{app_id}, e fica fora do backup."),
                    None,
                ));
            }
        }
    }
    Some(json!({"errors": erros, "warnings": avisos}))
}

/// O que o Docker Compose diz do arquivo (_compose_error): roda `docker compose config` no auxiliar, pela entrada padrão.
/// "" se aceitou, se o comando não existe no painel ou se não rodou (como no Python).
pub async fn erro_do_compose(docker: &bollard::Docker, texto: &str) -> String {
    let Ok(imagem) = crate::auxiliar_host::imagem_do_painel(docker).await else { return String::new() };
    let cfg = json!({
        "network_mode": "none",
        "read_only": true,
        "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges"],
        "entrypoint": ["sh", "-c"],
        "command": ["docker compose -p conferencia -f - config --quiet --no-interpolate"],
    });
    let Ok(saida) = crate::auxiliar_host::roda_com_entrada(docker, &imagem, &cfg, texto, std::time::Duration::from_secs(15)).await else {
        return String::new();
    };
    if saida.codigo == 0 || saida.stderr.contains("not a docker command") || saida.stderr.contains("unknown shorthand flag") {
        return String::new();
    }
    let ultima = saida.stderr.trim().lines().last().unwrap_or("");
    ultima.chars().take(300).collect()
}

/// compose_check.check inteiro: o Docker Compose só é chamado sem erro estrutural, como no
/// Python (que devolve os erros estruturais antes de rodar `_compose_error`). Sem cliente
/// Docker o erro é "" e ficam só as regras estruturais, também como no Python.
/// None quando o YAML é inválido (a mensagem de sintaxe ainda é do Python).
pub async fn conferir_com_docker(docker: Option<&bollard::Docker>, texto: &str, app_id: &str) -> Option<Value> {
    let estrutural = conferir(texto, app_id, "")?;
    if !estrutural["errors"].as_array().is_some_and(|e| e.is_empty()) {
        return Some(estrutural);
    }
    let erro = match docker {
        Some(d) => erro_do_compose(d, texto).await,
        None => String::new(),
    };
    conferir(texto, app_id, &erro)
}

/// Imagens distintas dos serviços, na ordem do arquivo (images no Python).
pub fn imagens(texto: &str) -> Vec<String> {
    let Ok(raiz) = serde_yaml_ng::from_str::<Value>(texto) else { return Vec::new() };
    let mut vistas: Vec<String> = Vec::new();
    let servicos = raiz.get("services").and_then(Value::as_object).cloned().unwrap_or_default();
    for servico in servicos.values().filter(|s| s.is_object()) {
        let imagem = servico.get("image");
        if !verdadeiro(imagem) {
            continue;
        }
        let texto = match imagem.unwrap() {
            Value::String(s) => s.clone(),
            outro => outro.to_string(),
        };
        if !vistas.contains(&texto) {
            vistas.push(texto);
        }
    }
    vistas
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn regras_estruturais_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/compose_check_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let obtido = conferir(caso["entrada"].as_str().unwrap(), caso["app"].as_str().unwrap(), "").unwrap();
            if obtido != caso["esperado"] {
                falhas.push(format!("{}\n  obtido:   {obtido}\n  esperado: {}", caso["entrada"], caso["esperado"]));
            }
        }
        assert!(falhas.is_empty(), "divergências:\n{}", falhas.join("\n"));
    }

    #[tokio::test]
    async fn docker_so_sem_erro_estrutural_e_sem_cliente_fica_o_estrutural() {
        // Erro estrutural (sem image): devolve o estrutural, sem precisar do Docker.
        let ruim = "services:\n  meuapp:\n    container_name: meuapp\n";
        let obtido = conferir_com_docker(None, ruim, "meuapp").await.unwrap();
        assert_eq!(obtido, conferir(ruim, "meuapp", "").unwrap());
        assert!(!obtido["errors"].as_array().unwrap().is_empty());
        // Sem erro estrutural e sem cliente: erro do Compose é "", avisos estruturais ficam.
        let bom = "services:\n  meuapp:\n    image: nginx:1\n    container_name: meuapp\n    volumes:\n      - dados:/data\n";
        let obtido = conferir_com_docker(None, bom, "meuapp").await.unwrap();
        assert_eq!(obtido, conferir(bom, "meuapp", "").unwrap());
        assert!(obtido["errors"].as_array().unwrap().is_empty());
        assert_eq!(obtido["warnings"].as_array().unwrap().len(), 1);
        // YAML inválido: None, como conferir.
        assert!(conferir_com_docker(None, "services: [", "meuapp").await.is_none());
    }

    #[test]
    fn imagens_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/imagens_compose_casos.json")).unwrap();
        for caso in casos {
            let obtido: Vec<String> = imagens(caso["entrada"].as_str().unwrap());
            let esperado: Vec<String> = serde_json::from_value(caso["esperado"].clone()).unwrap();
            assert_eq!(obtido, esperado, "{}", caso["entrada"]);
        }
    }
}
