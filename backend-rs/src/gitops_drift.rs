//! Comparação do app com o Git (drift) como em app_gitops() de app/main.py: o que o compose pede contra o que roda.

use serde_json::{json, Value};
use std::collections::HashMap;

/// Referência de imagem sem o prefixo padrão do Docker Hub (_norm_image em app/main.py).
pub fn norm_imagem(referencia: &str) -> String {
    let mut r = referencia.trim();
    for prefixo in ["docker.io/library/", "docker.io/", "library/"] {
        if let Some(resto) = r.strip_prefix(prefixo) {
            r = resto;
        }
    }
    r.to_string()
}

/// O que a comparação precisa do estado do app.
pub struct Estado<'a> {
    pub nome: &'a str,
    pub repo_sincronizado: bool,
    pub pasta_existe: bool,
    pub implantando: bool,
    /// Container com o nome do app (o campo "runtime"), ou None.
    pub container: Option<&'a Value>,
    /// Imagens por serviço do compose; None quando o compose não pôde ser lido.
    pub imagens: Option<HashMap<String, String>>,
}

/// O bloco "drift" da resposta de /api/apps/{name}/gitops.
pub fn drift(estado: &Estado) -> Value {
    let mut state = "unknown";
    let mut reason = String::new();
    let mut items: Vec<Value> = Vec::new();
    if !estado.repo_sincronizado {
        reason = "Repositório GitOps ainda não sincronizado. Configure GIT_REPO_URL e GITHUB_TOKEN.".into();
    } else if !estado.pasta_existe {
        reason = "Este app não tem pasta no repositório.".into();
    } else if estado.implantando {
        state = "deploying";
        reason = "Deploy em andamento. A comparação volta quando ele terminar.".into();
    } else if let Some(c) = estado.container {
        match &estado.imagens {
            None => reason = "Não foi possível ler o docker-compose.yml do app.".into(),
            Some(imagens) if imagens.is_empty() => {}
            Some(imagens) => {
                let servico = imagens
                    .get(estado.nome)
                    .filter(|s| !s.is_empty())
                    .cloned()
                    .or_else(|| (imagens.len() == 1).then(|| imagens.values().next().cloned().unwrap_or_default()))
                    .unwrap_or_default();
                if servico.is_empty() {
                    reason = "Serviço principal não encontrado no compose.".into();
                } else {
                    let quer = norm_imagem(&servico);
                    let tem = norm_imagem(c.get("image").and_then(Value::as_str).unwrap_or(""));
                    if quer != tem {
                        items.push(json!({"field": "imagem", "git": quer, "running": tem}));
                    }
                    let estado_atual = c.get("status").and_then(Value::as_str).unwrap_or("");
                    if estado_atual != "running" {
                        items.push(json!({"field": "estado", "git": "running", "running": estado_atual}));
                    }
                    state = if items.is_empty() { "ok" } else { "drift" };
                }
            }
        }
    } else {
        reason = "Nenhum container com este nome foi encontrado no Docker.".into();
    }
    json!({"state": state, "reason": reason, "items": items})
}

#[cfg(test)]
mod paridade_python {
    use super::*;

    // Os casos saem de tests/gerar_gitops_casos.py, que roda app_gitops() com um repositório temporário.
    #[test]
    fn drift_bate_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/gitops_drift_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let containers = caso["containers"].as_array().cloned().unwrap_or_default();
            let container = containers.first();
            let imagens: Option<HashMap<String, String>> = caso["imagens"]
                .as_object()
                .map(|m| m.iter().map(|(k, v)| (k.clone(), v.as_str().unwrap_or("").to_string())).collect())
                .or_else(|| if caso["imagens"].is_null() && caso["compose"].is_null() { Some(HashMap::new()) } else { None });
            let estado = Estado {
                nome: "meuapp",
                repo_sincronizado: caso["sincronizado"].as_bool().unwrap_or(false),
                pasta_existe: caso["pasta"].as_bool().unwrap_or(false),
                implantando: caso["implantando"].as_bool().unwrap_or(false),
                container,
                imagens,
            };
            let obtido = drift(&estado);
            if obtido != caso["drift"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["drift"]));
            }
        }
        assert!(falhas.is_empty(), "drift diferente do Python:\n{}", falhas.join("\n"));
    }
}
