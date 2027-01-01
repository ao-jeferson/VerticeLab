//! GET /api/apps/{id}/protection e GET /api/apps/{id}/route, como app/main.py (app_protection_state e
//! app_route_state) com app/app_protection.py, app/app_route.py e app/app_address.py. Só lê o clone que já
//! existe: o _ensure_apps_repo do Python (que baixa o repositório) fica no Python, e as rotas seguem
//! pendentes por isso. Paridade da parte pura pelo fixture `app_protecao_rota_casos.json`.

use std::path::Path;
use std::sync::OnceLock;

use regex::Regex;
use serde_json::{json, Map, Value};

use crate::catalog::Catalog;
use crate::{apps_diff, apps_versoes, clone_apps, recursos_app, versao_do_app};

/// Valor falso do Python (None, "", 0, [], {}, False): `x or {}` vira dicionário vazio.
fn falso(v: &Value) -> bool {
    match v {
        Value::Null => true,
        Value::Bool(b) => !b,
        Value::Number(n) => n.as_f64() == Some(0.0),
        Value::String(s) => s.is_empty(),
        Value::Array(a) => a.is_empty(),
        Value::Object(o) => o.is_empty(),
    }
}

/// str(x) do Python para um item de label lido do YAML.
fn texto(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Bool(true) => "True".into(),
        Value::Bool(false) => "False".into(),
        Value::Null => "None".into(),
        outro => outro.to_string(),
    }
}

fn le_yaml(compose: &str) -> Result<Value, ()> {
    serde_yaml_ng::from_str::<Value>(compose).map_err(|_| ())
}

/// Labels (em texto) do serviço que tem a rota do app (routed_service). Ok(None) sem rota.
/// Err onde o Python levantaria exceção (raiz ou services que não são dicionário).
fn servico_roteado(doc: &Value, app_id: &str) -> Result<Option<Vec<String>>, ()> {
    let vazio = Map::new();
    let raiz = if falso(doc) { &vazio } else { doc.as_object().ok_or(())? };
    let servicos = match raiz.get("services") {
        Some(s) if !falso(s) => s.as_object().ok_or(())?,
        _ => &vazio,
    };
    let regra = format!("traefik.http.routers.{app_id}.rule=");
    for servico in servicos.values() {
        if let Some(Value::Array(labels)) = servico.as_object().and_then(|s| s.get("labels")) {
            let labels: Vec<String> = labels.iter().map(texto).collect();
            if labels.iter().any(|x| x.starts_with(&regra)) {
                return Ok(Some(labels));
            }
        }
    }
    Ok(None)
}

/// dict(str(x).partition("=")[::2] for x in labels): a última ocorrência vale.
fn pares(labels: &[String], limpa: bool) -> Vec<(String, String)> {
    let mut saida: Vec<(String, String)> = Vec::new();
    for x in labels {
        if limpa && !x.contains('=') {
            continue;
        }
        let (k, v) = x.split_once('=').unwrap_or((x.as_str(), ""));
        let (k, v) = if limpa { (k.trim(), v.trim()) } else { (k, v) };
        match saida.iter_mut().find(|(pk, _)| pk == k) {
            Some(par) => par.1 = v.to_string(),
            None => saida.push((k.to_string(), v.to_string())),
        }
    }
    saida
}

fn valor<'a>(pares: &'a [(String, String)], chave: &str) -> Option<&'a str> {
    pares.iter().find(|(k, _)| k == chave).map(|(_, v)| v.as_str())
}

/// app_protection.read: limite de pedidos, bloqueio por país e acesso direto. Err = exceção no Python (500).
pub fn protecao(compose: &str, app_id: &str) -> Result<Value, ()> {
    let labels = match le_yaml(compose) {
        Ok(doc) => servico_roteado(&doc, app_id)?,
        Err(()) => None, // yaml.YAMLError: o Python trata como sem rota
    };
    let Some(labels) = labels else {
        return Ok(json!({"available": false, "ratelimit": false, "geoblock": false, "countries": "", "direct": false}));
    };
    let p = pares(&labels, false);
    let cadeia: Vec<&str> = valor(&p, &format!("traefik.http.routers.{app_id}.middlewares"))
        .unwrap_or("")
        .split(',')
        .map(|c| c.trim().split('@').next().unwrap_or(""))
        .collect();
    let direto = format!("traefik.http.routers.{app_id}.entrypoints=websecure");
    Ok(json!({
        "available": true,
        "ratelimit": cadeia.contains(&format!("{app_id}-ratelimit").as_str()),
        "geoblock": cadeia.contains(&format!("{app_id}-geoblock").as_str()),
        "countries": valor(&p, &format!("traefik.http.middlewares.{app_id}-geoblock.plugin.geoblock.countries")).unwrap_or(""),
        "direct": labels.iter().any(|x| *x == direto),
    }))
}

fn host_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"Host\(`([^`]+)`\)").expect("regex de Host"))
}

/// app_route.parse_routes: rotas atuais pelas labels (principal = router com o nome do app).
fn rotas_atuais(labels: &[String], app_id: &str, dominio: &str) -> Vec<Value> {
    let p = pares(labels, true);
    let re = Regex::new(&format!(r"^traefik\.http\.routers\.({}(?:-[0-9]+)?)\.rule$", regex::escape(app_id))).expect("regex de router");
    let mut nomes: Vec<String> = p.iter().filter_map(|(k, _)| re.captures(k).map(|c| c[1].to_string())).collect();
    nomes.sort_by(|a, b| (a != app_id, a).cmp(&(b != app_id, b)));
    nomes.dedup();
    let mut rotas: Vec<Value> = Vec::new();
    for nome in &nomes {
        let porta = valor(&p, &format!("traefik.http.services.{nome}.loadbalancer.server.port")).unwrap_or("");
        let porta = if !porta.is_empty() && porta.bytes().all(|b| b.is_ascii_digit()) {
            porta.parse::<u64>().map(Value::from).unwrap_or(Value::Null)
        } else {
            Value::Null
        };
        let https = valor(&p, &format!("traefik.http.routers.{nome}.tls")) == Some("true")
            || valor(&p, &format!("traefik.http.services.{nome}.loadbalancer.server.scheme")) == Some("https");
        let regra = valor(&p, &format!("traefik.http.routers.{nome}.rule")).unwrap_or("");
        for c in host_re().captures_iter(regra) {
            let host = &c[1];
            let sub = if dominio.is_empty() { host } else { host.strip_suffix(&format!(".{dominio}")).unwrap_or(host) };
            let principal = nome == app_id && !rotas.iter().any(|r| r["primary"] == true);
            rotas.push(json!({"subdomain": sub, "host": host, "primary": principal, "port": porta, "https": https}));
        }
    }
    rotas
}

/// Corpo de app_route_state sem o data_risk. Err = exceção no Python (YAML quebrado, raiz fora do formato): 500.
pub fn rota(compose: &str, app_id: &str, dominio: &str) -> Result<Value, ()> {
    let labels = servico_roteado(&le_yaml(compose)?, app_id)?;
    let host = match &labels {
        Some(l) if !dominio.is_empty() => crate::app_endereco::host_de(l),
        _ => String::new(),
    };
    if host.is_empty() {
        return Ok(json!({"available": false, "domain": dominio, "host": "", "subdomain": "", "routes": []}));
    }
    let rotas = rotas_atuais(labels.as_deref().unwrap_or(&[]), app_id, dominio);
    let sub = host.strip_suffix(&format!(".{dominio}")).unwrap_or(&host).to_string();
    Ok(json!({"available": true, "domain": dominio, "host": host, "subdomain": sub, "routes": rotas}))
}

/// Erro: (status HTTP, detalhe); None no detalhe = 500 de texto puro do FastAPI (exceção não tratada).
pub type Erro = (u16, Option<String>);

/// _app_repo_ready (sem baixar) e leitura do compose do app no clone.
fn compose_do_app(repo: &Path, app_id: &str) -> Result<String, Erro> {
    if !apps_versoes::nome_valido(app_id) {
        return Err((400, Some("Nome de app inválido.".into())));
    }
    if !clone_apps::pronto(repo) {
        return Err((409, Some("Repositório de apps ainda não configurado.".into())));
    }
    let caminho = repo.join(versao_do_app::APPS_DIR).join(app_id).join("docker-compose.yml");
    if !caminho.exists() {
        return Err((404, Some("Este app não está no repositório de apps.".into())));
    }
    std::fs::read_to_string(&caminho).map_err(|_| (500, None))
}

/// _version_risk(app, "HEAD", em_uso). Erro do Git sai como no _run_git: 500, sem credencial da URL.
fn risco(repo: &Path, app_id: &str, catalogo: &Catalog, em_uso: bool) -> Result<Value, Erro> {
    let volumes: Vec<String> = recursos_app::volumes_do_app(&catalogo.entrada(app_id))
        .as_array()
        .map(|v| v.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    apps_versoes::risco_da_versao(repo, app_id, "HEAD", &volumes, em_uso)
        .map_err(|e| (500, Some(format!("Erro Git: {}", apps_diff::redige(&e)))))
}

/// GET /api/apps/{id}/protection.
pub async fn estado_protecao(repo: &Path, app_id: &str, catalogo: &Catalog, docker: Option<&bollard::Docker>) -> Result<Value, Erro> {
    let compose = compose_do_app(repo, app_id)?;
    let mut corpo = protecao(&compose, app_id).map_err(|_| (500, None))?;
    let em_uso = apps_versoes::contenier_existe(docker, app_id).await;
    corpo["data_risk"] = risco(repo, app_id, catalogo, em_uso)?;
    Ok(corpo)
}

/// GET /api/apps/{id}/route (o administrador é conferido por quem chama, antes de tudo, como no Python).
pub async fn estado_rota(repo: &Path, app_id: &str, dominio: &str, catalogo: &Catalog, docker: Option<&bollard::Docker>) -> Result<Value, Erro> {
    let compose = compose_do_app(repo, app_id)?;
    // O Python lê o YAML antes de calcular o risco: YAML quebrado dá 500 sem chamar o Git.
    let doc = le_yaml(&compose).map_err(|_| (500, None))?;
    servico_roteado(&doc, app_id).map_err(|_| (500, None))?;
    let em_uso = apps_versoes::contenier_existe(docker, app_id).await;
    let risco = risco(repo, app_id, catalogo, em_uso)?;
    let mut corpo = rota(&compose, app_id, dominio).map_err(|_| (500, None))?;
    corpo["data_risk"] = risco;
    Ok(corpo)
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn protecao_e_rota_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_protecao_rota_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let (compose, app, dominio) = (caso["compose"].as_str().unwrap(), caso["app"].as_str().unwrap(), caso["dominio"].as_str().unwrap());
            let p = protecao(compose, app).unwrap_or_else(|_| json!("erro"));
            assert_eq!(p, caso["protecao"], "proteção, caso: {}", caso["nome"]);
            let r = rota(compose, app, dominio).unwrap_or_else(|_| json!("erro"));
            assert_eq!(r, caso["rota"], "rota, caso: {}", caso["nome"]);
        }
    }

    #[test]
    fn nome_ruim_e_clone_ausente() {
        let tmp = std::env::temp_dir().join(format!("vl-protecao-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&tmp);
        std::fs::create_dir_all(&tmp).unwrap();
        assert_eq!(compose_do_app(&tmp, "../etc").unwrap_err().0, 400);
        assert_eq!(compose_do_app(&tmp, "wiki").unwrap_err().0, 409);
        std::fs::create_dir_all(tmp.join(".git")).unwrap();
        assert_eq!(compose_do_app(&tmp, "wiki").unwrap_err().0, 404);
    }
}
