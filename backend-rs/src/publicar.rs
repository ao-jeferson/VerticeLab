//! Validação do PublishRequest (app/main.py: PublishRequest e _validate_publish_request).
//! Tipos e campos obrigatórios seguem o Pydantic (422 pelo validacao.rs); as regras de negócio
//! seguem a ordem do Python e devolvem 400 com o mesmo `detail`.

use crate::{app_options, validacao};
use axum::http::StatusCode;
use regex::Regex;
use serde_json::{json, Value};
use std::sync::OnceLock;

/// Mesmo padrão do PUBLISH_ID_RE do Python (fullmatch).
fn id_valido(s: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^[a-z0-9][a-z0-9._-]{0,80}$").unwrap()).is_match(s)
}

fn ruim(detalhe: &str) -> (StatusCode, Value) {
    (StatusCode::BAD_REQUEST, json!({"detail": detalhe}))
}

/// Valida o corpo de POST /api/publish. Campos de tipo errado viram 422; regras viram 400.
pub fn valida(corpo: &Value) -> Result<(), (StatusCode, Value)> {
    let obj = validacao::objeto(corpo).map_err(validacao::resposta)?;
    let mut erros = Vec::new();
    let app_id = validacao::texto(obj, &[], "app_id", None, None, &mut erros);
    let image = validacao::texto(obj, &[], "image", None, None, &mut erros);
    let port = validacao::inteiro(obj, &[], "port", None, None, &mut erros);
    let subdomain = obj.get("subdomain").filter(|v| !v.is_null()).and_then(|v| v.as_str().map(String::from));
    let auth_mode = validacao::texto(obj, &[], "auth_mode", None, Some("auth"), &mut erros).unwrap_or_default();
    let with_postgres = validacao::booleano(obj, &[], "with_postgres", false, &mut erros).unwrap_or(false);
    if !erros.is_empty() {
        return Err(validacao::resposta(erros));
    }
    let (Some(app_id), Some(image), Some(port)) = (app_id, image, port) else {
        return Err(validacao::resposta(vec![]));
    };

    // Ordem do _validate_publish_request.
    if !id_valido(&app_id) {
        return Err(ruim("Identificador de app inválido"));
    }
    let sub = subdomain.unwrap_or_else(|| app_id.clone()).trim().to_lowercase();
    if !id_valido(&sub) {
        return Err(ruim("Subdomínio inválido: use letras minúsculas, números, ponto, traço ou sublinhado"));
    }
    if auth_mode != "auth" && auth_mode != "public" {
        return Err(ruim("Acesso inválido: use auth ou public"));
    }
    if !(1..=65535).contains(&port) {
        return Err(ruim("Porta interna inválida"));
    }
    if image.trim().is_empty() {
        return Err(ruim("Imagem Docker obrigatória"));
    }
    let opcoes = obj.get("options").filter(|v| !v.is_null()).cloned().unwrap_or_else(|| json!({}));
    if let Some(erro) = app_options::checar(&opcoes) {
        return Err(ruim(&erro));
    }
    let rede_host = opcoes["network"].as_str() == Some("host");
    if rede_host && with_postgres {
        return Err(ruim("Na rede do servidor o app não alcança o Postgres incluído: use só um dos dois"));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn regras_batem_com_o_python_nos_casos_basicos() {
        assert!(valida(&json!({"app_id": "meuapp", "image": "nginx:1", "port": 80})).is_ok());
        let (s, c) = valida(&json!({"app_id": "Meu App", "image": "x", "port": 80})).unwrap_err();
        assert_eq!(s, StatusCode::BAD_REQUEST);
        assert_eq!(c["detail"], "Identificador de app inválido");
        let (_, c) = valida(&json!({"app_id": "a", "image": "x", "port": 0})).unwrap_err();
        assert_eq!(c["detail"], "Porta interna inválida");
        let (_, c) = valida(&json!({"app_id": "a", "image": "x", "port": 80, "auth_mode": "x"})).unwrap_err();
        assert_eq!(c["detail"], "Acesso inválido: use auth ou public");
        let (s, _) = valida(&json!({"app_id": "a", "port": 80})).unwrap_err();
        assert_eq!(s, StatusCode::UNPROCESSABLE_ENTITY);
    }
}

/// Pastas de dados do pedido (_data_folders): `volumes` do pedido, ou as do catálogo, ou ["/data"];
/// as pastas do servidor escolhidas em options.host_folders ocupam o lugar delas.
pub fn pastas_do_pedido(corpo: &Value, do_catalogo: Option<&[String]>) -> Option<Vec<String>> {
    let volumes: Option<Vec<String>> = corpo["volumes"].as_array().map(|a| a.iter().filter_map(|v| v.as_str().map(String::from)).collect());
    let escolhidas: Vec<String> = corpo["options"]["host_folders"]
        .as_array()
        .map(|a| a.iter().filter_map(|f| f["container"].as_str().map(String::from)).collect())
        .unwrap_or_default();
    crate::app_dados_pastas::pastas_de_dados(volumes.as_deref(), do_catalogo, &escolhidas)
}

#[cfg(test)]
mod pastas_tests {
    use super::*;

    #[test]
    fn pastas_seguem_o_pedido_o_catalogo_e_as_escolhidas() {
        let cat = vec!["/var/lib/app".to_string()];
        assert_eq!(pastas_do_pedido(&json!({}), Some(&cat)).unwrap(), vec!["/var/lib/app"]);
        assert_eq!(pastas_do_pedido(&json!({}), None).unwrap(), vec!["/data"]);
        let c = json!({"volumes": ["/a", "/b"], "options": {"host_folders": [{"container": "/a/"}]}});
        assert_eq!(pastas_do_pedido(&c, None).unwrap(), vec!["/b"]);
    }
}

/// Compose do preview (_build_app_compose) a partir do pedido já validado: pastas de dados, montagens e
/// a porta do host, com o domínio, o roteador e a rede vindos do chamador (a configuração do banco).
pub fn compose_do_pedido(corpo: &Value, do_catalogo: Option<&[String]>, dominio: &str, direta: bool, porta_host: Option<i64>, raiz: &str) -> Option<String> {
    let app = corpo["app_id"].as_str()?;
    let pastas = pastas_do_pedido(corpo, do_catalogo)?;
    let montadas = crate::app_dados_pastas::montagens(app, &pastas, &[], raiz);
    let ctx = crate::compose_gerado::Contexto { dominio, direto: direta, pastas: montadas, porta_host };
    Some(crate::compose_gerado::gera(corpo, &ctx))
}

#[cfg(test)]
mod compose_pedido_tests {
    use super::*;

    #[test]
    fn compose_do_pedido_bate_com_o_caso_do_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/compose_gerado_casos.json")).unwrap();
        let c = &casos[0];
        let cat = vec!["/var/lib/app".to_string()];
        let obtido = compose_do_pedido(&c["requisicao"], Some(&cat), c["dominio"].as_str().unwrap(), false, None, crate::app_dados_pastas::RAIZ_STACKS).unwrap();
        assert_eq!(obtido, c["esperado"].as_str().unwrap());
    }
}
