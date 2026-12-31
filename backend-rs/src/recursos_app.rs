//! Papel de cada container de um app e a lista de recursos, como app/recursos_app.py.
//! Recebe a lista de containers já lida do Docker; não fala com o Docker aqui.

use serde_json::{json, Value};

const ORDEM_PAPEIS: [&str; 4] = ["app", "banco", "auxiliar", "proxy"];
const DICAS_BANCO: [&str; 10] = ["postgres", "mysql", "mariadb", "redis", "valkey", "mongo", "mssql", "cockroach", "clickhouse", "influxdb"];
const DICAS_PROXY: [&str; 4] = ["traefik", "caddy", "nginx-proxy", "haproxy"];

/// Papel de um container dentro do app: o principal, um banco, um proxy ou um auxiliar.
pub fn papel(nome: &str, app: &str, servico: &str, imagem: &str) -> &'static str {
    if nome == app || (!servico.is_empty() && servico == app) {
        return "app";
    }
    // Como rsplit('/', 1)[-1] do Python: o trecho depois da última barra.
    let fim = imagem.rsplit('/').next().unwrap_or("");
    let referencia = format!("{servico} {fim}").to_lowercase();
    if DICAS_BANCO.iter().any(|d| referencia.contains(d)) {
        return "banco";
    }
    if DICAS_PROXY.iter().any(|d| referencia.contains(d)) {
        return "proxy";
    }
    "auxiliar"
}

/// Containers do app (o projeto dele, mais o de mesmo nome), com o papel, na ordem da tela.
pub fn recursos(containers: &[Value], app: &str) -> Vec<Value> {
    let texto = |c: &Value, k: &str| c.get(k).and_then(Value::as_str).unwrap_or("").to_string();
    let mut membros: Vec<&Value> = containers.iter().filter(|c| texto(c, "project") == app).collect();
    if let Some(principal) = containers.iter().find(|c| texto(c, "name") == app) {
        if !membros.iter().any(|m| std::ptr::eq(*m, principal)) {
            membros.push(principal);
        }
    }
    let mut itens: Vec<(usize, String, Value)> = membros
        .into_iter()
        .map(|c| {
            let nome = texto(c, "name");
            let imagem = texto(c, "image");
            let papel = papel(&nome, app, &texto(c, "service"), &imagem);
            let ordem = ORDEM_PAPEIS.iter().position(|p| *p == papel).unwrap_or(0);
            (ordem, nome.clone(), json!({"name": nome, "image": imagem, "status": texto(c, "status"), "role": papel}))
        })
        .collect();
    itens.sort_by(|a, b| (a.0, &a.1).cmp(&(b.0, &b.1)));
    itens.into_iter().map(|(_, _, v)| v).collect()
}

#[cfg(test)]
mod paridade_python {
    use super::*;

    // Casos gerados por tests/gerar_recursos_casos.py a partir de app/recursos_app.py.
    #[test]
    fn recursos_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/recursos_app_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let app = caso["app"].as_str().unwrap();
            let obtido = json!(recursos(caso["entrada"].as_array().unwrap(), app));
            if obtido != caso["saida"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["saida"]));
            }
        }
        assert!(falhas.is_empty(), "recursos diferentes do Python:\n{}", falhas.join("\n"));
    }
}

/// Volumes do app pelo catálogo: só para app curado; null quando não há o campo (volumes_do_app no Python).
pub fn volumes_do_app(entrada: &Value) -> Value {
    if entrada.is_null() || entrada.get("origin").and_then(Value::as_str) != Some("curado") {
        return Value::Null;
    }
    entrada.get("volumes").cloned().unwrap_or(Value::Null)
}

#[cfg(test)]
mod paridade_volumes {
    use super::*;

    // Casos gerados por tests/gerar_volumes_app_casos.py a partir de app/recursos_app.py.
    #[test]
    fn volumes_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/volumes_app_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let obtido = volumes_do_app(&caso["entrada"]);
            if obtido != caso["saida"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["saida"]));
            }
        }
        assert!(falhas.is_empty(), "volumes diferentes do Python:\n{}", falhas.join("\n"));
    }
}

/// Imagem de cada serviço do compose (como service_images no Python): serviço que não é mapa fica de fora.
pub fn service_images(compose: &str) -> Value {
    let doc: Value = serde_yaml_ng::from_str(compose).unwrap_or(Value::Null);
    let servicos = doc.get("services").and_then(Value::as_object).cloned().unwrap_or_default();
    let mut out = serde_json::Map::new();
    for (svc, cfg) in servicos {
        if let Some(m) = cfg.as_object() {
            let imagem = match m.get("image") {
                Some(Value::String(s)) => s.clone(),
                // str(None) no Python: chave com null vira "None"; chave ausente vira "".
                Some(Value::Null) => "None".to_string(),
                None => String::new(),
                Some(x) => x.to_string(),
            };
            out.insert(svc, Value::String(imagem));
        }
    }
    Value::Object(out)
}

#[cfg(test)]
mod paridade_imagens {
    use super::*;

    // Casos gerados por tests/gerar_imagens_casos.py a partir de app/recursos_app.py.
    #[test]
    fn imagens_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/imagens_servico_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let obtido = service_images(caso["entrada"].as_str().unwrap());
            if obtido != caso["saida"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["saida"]));
            }
        }
        assert!(falhas.is_empty(), "imagens diferentes do Python:\n{}", falhas.join("\n"));
    }
}
