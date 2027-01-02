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

/// Apps que aceitam a senha do VerticeLab no login (app_login.LOGIN_VARS e REGISTER_APPS).
const LOGIN_PAINEL: [&str; 4] = ["grafana", "code-server", "pgadmin", "vikunja"];

/// Valida o corpo do pedido de publicação. Campos de tipo errado viram 422; regras viram 400.
/// `do_catalogo`: pastas de dados do app no catálogo, para conferir as pastas do pedido.
pub fn valida(corpo: &Value, do_catalogo: Option<&[String]>) -> Result<(), (StatusCode, Value)> {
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
    if corpo["options"]["login_mode"].as_str() == Some("panel") && !LOGIN_PAINEL.contains(&app_id.as_str()) {
        return Err(ruim("Este app não tem login que aceite a senha do VerticeLab. Escolha o login próprio."));
    }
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
    if crate::previa_publicacao::custom(corpo).is_none() && image.trim().is_empty() {
        return Err(ruim("Imagem Docker obrigatória"));
    }
    if pastas_do_pedido(corpo, do_catalogo).is_none() {
        // _data_folders levanta na primeira pasta que não serve, com o texto dela.
        let brutas: Vec<String> = corpo["volumes"]
            .as_array()
            .map(|a| a.iter().filter_map(|v| v.as_str().map(String::from)).collect())
            .unwrap_or_else(|| do_catalogo.map(|c| c.to_vec()).unwrap_or_else(|| vec!["/data".into()]));
        let ruim_pasta = brutas.iter().find(|p| crate::app_dados_pastas::limpa(&[(*p).clone()]).is_none());
        let nome = ruim_pasta.map(|p| p.trim()).filter(|p| !p.is_empty()).unwrap_or("/");
        return Err(ruim(&format!("Pasta de dados inválida: {nome}")));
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
        assert!(valida(&json!({"app_id": "meuapp", "image": "nginx:1", "port": 80}), None).is_ok());
        let (s, c) = valida(&json!({"app_id": "Meu App", "image": "x", "port": 80}), None).unwrap_err();
        assert_eq!(s, StatusCode::BAD_REQUEST);
        assert_eq!(c["detail"], "Identificador de app inválido");
        let (_, c) = valida(&json!({"app_id": "a", "image": "x", "port": 0}), None).unwrap_err();
        assert_eq!(c["detail"], "Porta interna inválida");
        let (_, c) = valida(&json!({"app_id": "a", "image": "x", "port": 80, "auth_mode": "x"}), None).unwrap_err();
        assert_eq!(c["detail"], "Acesso inválido: use auth ou public");
        let (s, _) = valida(&json!({"app_id": "a", "port": 80}), None).unwrap_err();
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
    let ctx = crate::compose_gerado::Contexto { dominio, direto: direta, pastas: montadas, porta_host, porta_https: None };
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

/// Raiz dos dados do pedido (_data_root): o volume escolhido precisa existir e aceitar escrita.
/// `volumes`: (montagem, somente leitura) dos volumes instaláveis do servidor.
/// Erro 400 com o mesmo `detail` do Python; sem volume escolhido é o /srv/stacks de sempre.
pub fn raiz_do_pedido(corpo: &Value, volumes: &[(String, bool)]) -> Result<String, (StatusCode, Value)> {
    let instalacao = corpo["install_volume"].as_str().unwrap_or("");
    let dados = corpo["data_volume"].as_str().unwrap_or(instalacao);
    for volume in [instalacao, dados] {
        if volume.is_empty() || volume == "/" {
            continue;
        }
        match volumes.iter().find(|(m, _)| m == volume) {
            None => return Err(ruim(&format!("O volume {volume} não está disponível neste servidor."))),
            Some((_, true)) => return Err(ruim(&format!("O volume {volume} está só para leitura."))),
            _ => {}
        }
    }
    Ok(crate::app_dados_pastas::raiz_de(dados))
}

/// Montagens do compose publicado que continuam (_kept_mounts), na ordem do arquivo:
/// sem opções tudo fica; com opções, só as pastas do próprio app que a pessoa não trocou.
pub fn mantidas_do_pedido(corpo: &Value, gravado: Option<&str>, app: &str) -> Vec<(String, String)> {
    let atuais = gravado.map(|t| crate::app_dados_copia::montadas_do_servico(t, app)).unwrap_or_default();
    if corpo["options"].is_null() {
        return atuais;
    }
    let escolhidas: Vec<String> = corpo["options"]["host_folders"]
        .as_array()
        .map(|a| a.iter().filter_map(|f| f["container"].as_str().map(|c| c.trim().trim_end_matches('/').to_string())).collect())
        .unwrap_or_default();
    atuais
        .into_iter()
        .filter(|(alvo, host)| crate::app_dados_pastas::e_do_app(host, app) && !escolhidas.contains(alvo))
        .collect()
}

/// Entradas do compose que vêm de fora do pedido (catálogo, clone e configuração).
pub struct ContextoCompose<'a> {
    pub dominio: &'a str,
    pub direta: bool,
    pub porta_host: Option<i64>,
    /// Raiz dos dados já conferida (raiz_do_pedido).
    pub raiz: &'a str,
    /// Montagens mantidas do compose publicado (mantidas_do_pedido).
    pub mantidas: Vec<(String, String)>,
    /// Porta HTTPS do catálogo do app curado, se houver (_app_details).
    pub https_catalogo: Option<i64>,
    /// Porta que o catálogo anuncia para o app; a HTTPS só vale nela.
    pub porta_catalogo: Option<i64>,
    /// IP do servidor na rede local (LAN_IP), para {endereco} e {host}.
    pub lan: &'a str,
}

/// O compose da prévia (_build_app_compose + _fill_address): gerado do formulário ou o editado
/// à mão com as quebras reparadas, com {endereco}/{host} trocados. Erro 400 quando o painel
/// não sabe o endereço do servidor, como no Python.
pub fn monta_compose(corpo: &Value, do_catalogo: Option<&[String]>, ctx: &ContextoCompose) -> Result<String, (StatusCode, Value)> {
    let app = corpo["app_id"].as_str().unwrap_or("");
    let texto = match crate::previa_publicacao::custom(corpo) {
        Some(custom) => crate::app_endereco_compose::repara_yaml(custom).0,
        None => {
            let pastas = pastas_do_pedido(corpo, do_catalogo).unwrap_or_default();
            let montadas = crate::app_dados_pastas::montagens(app, &pastas, &ctx.mantidas, ctx.raiz);
            // A porta HTTPS só vale na porta que o catálogo anuncia (_https_container_port).
            let porta_https = ctx.https_catalogo.filter(|_| ctx.porta_catalogo.is_some() && ctx.porta_catalogo == corpo["port"].as_i64());
            let gerado = crate::compose_gerado::Contexto {
                dominio: ctx.dominio,
                direto: ctx.direta,
                pastas: montadas,
                porta_host: ctx.porta_host,
                porta_https,
            };
            crate::compose_gerado::gera(corpo, &gerado)
        }
    };
    let tem_marcador = corpo["options"]["env"]
        .as_array()
        .is_some_and(|a| a.iter().any(|e| e["value"].as_str().is_some_and(|v| v.contains("{endereco}") || v.contains("{host}"))));
    if !tem_marcador {
        return Ok(texto);
    }
    let sub = corpo["subdomain"].as_str().filter(|s| !s.trim().is_empty()).unwrap_or(app).trim().to_lowercase();
    let url = crate::app_endereco_compose::url_do_app(&texto, app, &sub, ctx.dominio, ctx.lan, ctx.https_catalogo, corpo["port"].as_i64().unwrap_or(0));
    crate::app_endereco_compose::preenche_endereco(&texto, true, &url).ok_or_else(|| {
        ruim("O painel não sabe o endereço do servidor. Troque {endereco} ou {host}, nas variáveis, pelo endereço em que o app vai abrir.")
    })
}

#[cfg(test)]
mod monta_tests {
    use super::*;

    fn ctx<'a>(raiz: &'a str) -> ContextoCompose<'a> {
        ContextoCompose { dominio: "exemplo.test", direta: false, porta_host: None, raiz, mantidas: Vec::new(), https_catalogo: None, porta_catalogo: None, lan: "" }
    }

    #[test]
    fn volume_escolhido_muda_a_raiz_e_invalido_e_400() {
        let volumes = vec![("/mnt/dados".to_string(), false), ("/mnt/so".to_string(), true)];
        let c = json!({"app_id": "meuapp", "image": "x", "port": 80, "install_volume": "/mnt/dados"});
        assert_eq!(raiz_do_pedido(&c, &volumes).unwrap(), "/mnt/dados/verticelab-stacks");
        let compose = monta_compose(&c, None, &ctx("/mnt/dados/verticelab-stacks")).unwrap();
        assert!(compose.contains("/mnt/dados/verticelab-stacks/meuapp/data:/data"), "{compose}");
        // Volume de dados separado do de instalação.
        let c = json!({"app_id": "meuapp", "image": "x", "port": 80, "install_volume": "/mnt/dados", "data_volume": "/"});
        assert_eq!(raiz_do_pedido(&c, &volumes).unwrap(), "/srv/stacks");
        let c = json!({"app_id": "meuapp", "image": "x", "port": 80, "install_volume": "/mnt/nao-existe"});
        let (s, d) = raiz_do_pedido(&c, &volumes).unwrap_err();
        assert_eq!(s, StatusCode::BAD_REQUEST);
        assert_eq!(d["detail"], "O volume /mnt/nao-existe não está disponível neste servidor.");
        let c = json!({"app_id": "meuapp", "image": "x", "port": 80, "data_volume": "/mnt/so"});
        assert_eq!(raiz_do_pedido(&c, &volumes).unwrap_err().1["detail"], "O volume /mnt/so está só para leitura.");
        assert_eq!(raiz_do_pedido(&json!({"app_id": "a", "image": "x", "port": 80}), &volumes).unwrap(), "/srv/stacks");
    }

    #[test]
    fn custom_e_endereco_seguem_o_python() {
        let c = json!({"app_id": "meuapp", "image": "", "port": 80,
            "custom_compose": "services:\n  meuapp:\n    image: x\n    container_name: meuapp\n"});
        let compose = monta_compose(&c, None, &ctx("/srv/stacks")).unwrap();
        assert_eq!(compose, "services:\n  meuapp:\n    image: x\n    container_name: meuapp\n");
        // {endereco} com domínio vira o endereço do app.
        let c = json!({"app_id": "meuapp", "image": "x", "port": 80,
            "options": {"env": [{"name": "APP_URL", "value": "{endereco}"}]}});
        let compose = monta_compose(&c, None, &ctx("/srv/stacks")).unwrap();
        assert!(compose.contains("APP_URL: \"https://meuapp.exemplo.test\""), "{compose}");
    }

    #[test]
    fn validacao_nova_segue_o_python() {
        // Imagem vazia só é erro sem compose editado à mão.
        assert!(valida(&json!({"app_id": "a", "image": "", "port": 80, "custom_compose": "services: {}"}), None).is_ok());
        assert_eq!(valida(&json!({"app_id": "a", "image": "", "port": 80}), None).unwrap_err().1["detail"], "Imagem Docker obrigatória");
        // Pasta de dados inválida, com o nome dela.
        let c = json!({"app_id": "a", "image": "x", "port": 80, "volumes": ["/proc/x"]});
        assert_eq!(valida(&c, None).unwrap_err().1["detail"], "Pasta de dados inválida: /proc/x");
        // Login do painel só nos apps que aceitam.
        let c = json!({"app_id": "meuapp", "image": "x", "port": 80, "options": {"login_mode": "panel"}});
        assert!(valida(&c, None).unwrap_err().1["detail"].as_str().unwrap().contains("não tem login"));
        let c = json!({"app_id": "grafana", "image": "x", "port": 3000, "options": {"login_mode": "panel"}});
        assert!(valida(&c, None).is_ok());
    }
}
