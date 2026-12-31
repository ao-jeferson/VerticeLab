//! Proteções de um app publicado com domínio (limite de pedidos e bloqueio por país), como app/app_protection.py.
//! Só as funções sobre as labels do Traefik. O YAML do compose e a resposta da rota continuam no Python.

use serde_json::{json, Value};

/// Pares chave=valor na ordem em que o Python os grava.
pub type Config = Vec<(String, String)>;

const RATE_AVERAGE: &str = "100";
const RATE_BURST: &str = "50";
const GEO_API: &str = "https://get.geojs.io/v1/ip/country/{ip}";

/// Lista de países de um texto como "BR, pt". Erro se algum código não tiver 2 letras (ValueError no Python).
pub fn countries_of(texto: &str) -> Result<Vec<String>, ()> {
    let mut codes: Vec<String> = Vec::new();
    for parte in texto.split(',') {
        let c = parte.trim().to_uppercase();
        if !c.is_empty() && !codes.contains(&c) {
            codes.push(c);
        }
    }
    let valido = |c: &String| c.chars().count() == 2 && c.chars().all(|ch| ch.is_ascii_uppercase());
    if codes.is_empty() || !codes.iter().all(valido) {
        return Err(());
    }
    Ok(codes)
}

pub fn rate_config(direto: bool) -> Config {
    let mut config = vec![
        ("ratelimit.average".to_string(), RATE_AVERAGE.to_string()),
        ("ratelimit.burst".to_string(), RATE_BURST.to_string()),
    ];
    if !direto {
        // Pelo túnel, todo pedido chega do cloudflared: sem isto, o limite seria um só para todos os visitantes.
        config.push(("ratelimit.sourceCriterion.requestHeaderName".to_string(), "Cf-Connecting-Ip".to_string()));
    }
    config
}

pub fn geo_config(codes: &[String], direto: bool) -> Config {
    // Sem api o plugin não carrega, e o Traefik tira a rota do ar (404).
    let mut config: Vec<(&str, String)> = vec![
        ("api", GEO_API.to_string()),
        ("apiTimeoutMs", "2000".to_string()),
        ("cacheSize", "1024".to_string()),
        ("forceMonthlyUpdate", "true".to_string()),
        ("countries", codes.join(",")),
        ("allowLocalRequests", "true".to_string()),
        ("silentStartUp", "true".to_string()),
    ];
    if !direto {
        // A Cloudflare já informa o país. No acesso direto, o visitante poderia forjar este cabeçalho.
        config.push(("ipGeolocationHttpHeaderField", "CF-IPCountry".to_string()));
    }
    config.into_iter().map(|(k, v)| (format!("plugin.geoblock.{k}"), v)).collect()
}

/// Liga (Some) ou desliga (None) o middleware <app>-<sufixo> no roteador, sem mexer nos outros.
pub fn set_middleware(labels: &[String], app_id: &str, sufixo: &str, config: Option<&Config>) -> Vec<String> {
    let nome = format!("{app_id}-{sufixo}");
    let prefixo = format!("traefik.http.middlewares.{nome}.");
    let prefixo_cadeia = format!("traefik.http.routers.{app_id}.middlewares=");
    let mut out: Vec<String> = Vec::new();
    let mut cadeia: Vec<String> = Vec::new();
    for label in labels {
        if let Some(resto) = label.strip_prefix(&prefixo_cadeia) {
            // Como no Python, a última label da cadeia vale.
            cadeia = resto.split(',').map(|c| c.trim().to_string()).filter(|c| !c.is_empty()).collect();
        } else if !label.starts_with(&prefixo) {
            out.push(label.clone());
        }
    }
    let alvo = format!("{nome}@docker");
    cadeia.retain(|c| c != &alvo && c != &nome);
    if let Some(config) = config {
        cadeia.push(alvo);
        out.extend(config.iter().map(|(k, v)| format!("{prefixo}{k}={v}")));
    }
    if !cadeia.is_empty() {
        out.push(format!("{prefixo_cadeia}{}", cadeia.join(",")));
    }
    out
}

/// Labels do serviço que tem a rota do app. None sem YAML válido, sem services, sem rota
/// ou com labels fora do formato de lista (como routed_service no Python).
pub fn routed_service(compose: &str, app_id: &str) -> Option<Vec<String>> {
    let doc: Value = serde_yaml_ng::from_str(compose).ok()?;
    let rota = format!("traefik.http.routers.{app_id}.rule=");
    let servicos = doc.get("services")?.as_object()?;
    for servico in servicos.values() {
        let Some(labels) = servico.get("labels").and_then(Value::as_array) else { continue };
        let textos: Vec<String> = labels.iter().map(texto_yaml).collect();
        if textos.iter().any(|x| x.starts_with(&rota)) {
            return Some(textos);
        }
    }
    None
}

/// Como str(x) do Python para um item de lista do YAML.
fn texto_yaml(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Bool(b) => if *b { "True" } else { "False" }.to_string(),
        Value::Null => "None".to_string(),
        outro => outro.to_string(),
    }
}

/// Acesso direto: o roteador do app escuta em websecure.
pub fn is_direct(labels: &[String], app_id: &str) -> bool {
    let alvo = format!("traefik.http.routers.{app_id}.entrypoints=websecure");
    labels.iter().any(|l| l == &alvo)
}

/// Estado das proteções a partir das labels do serviço do app (como read_labels no Python).
pub fn read_labels(labels: &[String], app_id: &str) -> Value {
    let mut pares: Vec<(String, String)> = Vec::new();
    for x in labels {
        let (k, v) = x.split_once('=').unwrap_or((x.as_str(), ""));
        // Igual ao dict do Python: a última ocorrência da chave vale.
        pares.retain(|(pk, _)| pk != k);
        pares.push((k.to_string(), v.to_string()));
    }
    let valor = |k: &str| pares.iter().find(|(pk, _)| pk == k).map(|(_, v)| v.clone()).unwrap_or_default();
    let cadeia: Vec<String> = valor(&format!("traefik.http.routers.{app_id}.middlewares"))
        .split(',')
        .map(|c| c.trim().split('@').next().unwrap_or("").to_string())
        .collect();
    json!({
        "available": true,
        "ratelimit": cadeia.contains(&format!("{app_id}-ratelimit")),
        "geoblock": cadeia.contains(&format!("{app_id}-geoblock")),
        "countries": valor(&format!("traefik.http.middlewares.{app_id}-geoblock.plugin.geoblock.countries")),
        "direct": is_direct(labels, app_id),
    })
}

/// Resposta de GET /api/apps/{nome}/protection (app_protection_state no Python).
/// `trabalho` é o compose da árvore de trabalho (o que read() lê e o que é "publicado" no data_risk);
/// `head` é o compose do commit HEAD (o destino do data_risk). None no trabalho é 404.
pub fn resposta(trabalho: Option<&str>, head: Option<&str>, app_id: &str, volumes: &Value, em_uso: bool) -> Result<Value, &'static str> {
    let trabalho = trabalho.ok_or("Este app não está no repositório de apps.")?;
    let mut base = match routed_service(trabalho, app_id) {
        Some(labels) => read_labels(&labels, app_id),
        None => json!({"available": false, "ratelimit": false, "geoblock": false, "countries": "", "direct": false}),
    };
    let destino = head.unwrap_or(trabalho);
    base["data_risk"] = data_risk(trabalho, destino, app_id, volumes, em_uso);
    Ok(base)
}

/// _version_risk do Python, para quem já tem o compose do trabalho e do HEAD.
pub fn risco_de_dados(trabalho: Option<&str>, head: Option<&str>, app_id: &str, volumes: &Value, em_uso: bool) -> Value {
    let Some(trabalho) = trabalho else { return Value::Null };
    data_risk(trabalho, head.unwrap_or(trabalho), app_id, volumes, em_uso)
}

/// _version_risk do Python: sem volumes do catálogo não há risco; senão compara as montagens do trabalho com as do HEAD.
fn data_risk(trabalho: &str, head: &str, app_id: &str, volumes: &Value, em_uso: bool) -> Value {
    let caminhos: Vec<String> = volumes.as_array().map(|v| v.iter().filter_map(|x| x.as_str().map(str::to_string)).collect()).unwrap_or_default();
    if caminhos.is_empty() {
        return Value::Null;
    }
    let publicadas = crate::dados_risco::montagens(trabalho, app_id);
    let do_head = crate::dados_risco::montagens(head, app_id);
    crate::dados_risco::version_risk(&caminhos, &publicadas, &do_head, em_uso).unwrap_or(Value::Null)
}

/// Volumes do app pelo catálogo (volumes_do_app), lidos da entrada normalizada.
pub fn volumes_do_app_catalogo(catalogo: &crate::catalog::Catalog, app_id: &str) -> Value {
    crate::recursos_app::volumes_do_app(&catalogo.entrada(app_id))
}

#[cfg(test)]
mod paridade_python {
    use super::*;

    fn lista(v: &Value) -> Vec<String> {
        v.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect()
    }

    // Config como objeto: a comparação ignora a ordem das chaves, que não vale para o Traefik.
    fn como_objeto(c: Config) -> Value {
        Value::Object(c.into_iter().map(|(k, v)| (k, Value::String(v))).collect())
    }

    fn config(v: &Value) -> Config {
        v.as_array()
            .unwrap()
            .iter()
            .map(|p| (p[0].as_str().unwrap().to_string(), p[1].as_str().unwrap().to_string()))
            .collect()
    }

    // Casos gerados por tests/gerar_protecao_casos.py a partir de app/app_protection.py.
    #[test]
    fn protecoes_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/protecao_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let e = &caso["entrada"];
            if caso["operacao"] == "routed" {
                let obtido = match routed_service(e["compose"].as_str().unwrap(), "meuapp") {
                    Some(labels) => json!(labels),
                    None => Value::Null,
                };
                if obtido != caso["saida"] {
                    falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["saida"]));
                }
                continue;
            }
            let obtido: Value = match caso["operacao"].as_str().unwrap() {
                "countries" => match countries_of(e["texto"].as_str().unwrap()) {
                    Ok(c) => json!(c),
                    Err(()) => json!({"erro": true}),
                },
                "taxa" => como_objeto(rate_config(e["direct"].as_bool().unwrap())),
                "geo" => {
                    let codigos: Vec<String> = lista(&e["codes"]);
                    como_objeto(geo_config(&codigos, e["direct"].as_bool().unwrap()))
                }
                "set_middleware" => {
                    let labels = lista(&e["labels"]);
                    let cfg = if e["config"].is_null() { None } else { Some(config(&e["config"])) };
                    json!(set_middleware(&labels, "meuapp", e["sufixo"].as_str().unwrap(), cfg.as_ref()))
                }
                "read" => read_labels(&lista(&e["labels"]), "meuapp"),
                outra => panic!("operação desconhecida {outra}"),
            };
            if obtido != caso["saida"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["saida"]));
            }
        }
        assert!(falhas.is_empty(), "proteções diferentes do Python:\n{}", falhas.join("\n"));
    }
}
