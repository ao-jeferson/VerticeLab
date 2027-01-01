//! Parte pura do plano da Cloudflare (app/cloudflare.py): ids do túnel, regra de entrada, plano e
//! código de confirmação. Sem rede: as chamadas à API ficam de fora deste módulo.
//! Paridade: tests/fixtures/cloudflare_plano_casos.json, gerada por tests/gerar_cloudflare_plano.py
//! a partir do Python. O código de confirmação é o SHA-256 do mesmo JSON que o Python monta
//! (chaves ordenadas, separadores ", " e ": ", ASCII com \u), por isso `json_py` replica essa forma.

use serde_json::{json, Value};
use sha2::{Digest, Sha256};

/// Igual a cloudflare.SERVICE.
pub const SERVICO: &str = "http://verticelab-traefik:80";
/// Igual a cloudflare.CATCH_ALL.
fn curinga_final() -> Value {
    json!({"service": "http_status:404"})
}

pub const ERRO_TUNEL: &str = "Este servidor não tem um túnel da Cloudflare configurado.";

/// (conta, túnel) dentro do token do túnel. Erro com a mesma frase do Python.
pub fn ids_do_tunel(token: &str) -> Result<(String, String), String> {
    use base64::Engine;
    let bruto = base64::engine::general_purpose::STANDARD
        .decode(format!("{}{}", token, "=".repeat((4 - token.len() % 4) % 4)))
        .map_err(|_| ERRO_TUNEL.to_string())?;
    let dados: Value = serde_json::from_slice(&bruto).map_err(|_| ERRO_TUNEL.to_string())?;
    match (dados.get("a").and_then(Value::as_str), dados.get("t").and_then(Value::as_str)) {
        (Some(a), Some(t)) => Ok((a.to_string(), t.to_string())),
        _ => Err(ERRO_TUNEL.to_string()),
    }
}

/// Texto como o f-string do Python mostra um valor: None para nulo, o texto puro para cadeias.
fn texto(v: &Value) -> String {
    match v {
        Value::Null => "None".into(),
        Value::String(s) => s.clone(),
        outro => outro.to_string(),
    }
}

/// Regra do endereço sem caminho (a primeira que combina).
fn regra<'a>(estado: &'a Value, host: &str) -> Option<&'a Value> {
    estado["config"]["ingress"].as_array()?.iter().find(|r| {
        r.get("hostname").and_then(Value::as_str) == Some(host) && r.get("path").map_or(true, |p| p.is_null() || p.as_str() == Some(""))
    })
}

/// O DNS já aponta para o túnel deste servidor, proxy ligado, e é o único registro.
fn dns_ok(estado: &Value) -> bool {
    let registros = estado["records"].as_array().map(Vec::as_slice).unwrap_or(&[]);
    registros.len() == 1
        && registros[0]["type"].as_str() == Some("CNAME")
        && registros[0]["content"].as_str() == estado["target"].as_str()
        && registros[0]["proxied"].as_bool().unwrap_or(false)
}

/// Igual a cloudflare._plan: {host, steps, replaces, code}. Só lê o estado.
pub fn plano(estado: &Value, host: &str) -> Value {
    let mut passos: Vec<String> = Vec::new();
    let mut trocas: Vec<String> = Vec::new();
    let regra_atual = regra(estado, host);
    match regra_atual {
        None => passos.push(format!("Incluir {host} no túnel deste servidor, com o serviço {SERVICO}.")),
        Some(r) if r.get("service").and_then(Value::as_str) != Some(SERVICO) => {
            passos.push(format!("Trocar o serviço de {host} no túnel deste servidor para {SERVICO}."));
            let atual = r.get("service").map(texto).unwrap_or_else(|| "None".into());
            trocas.push(format!("No túnel, {host} hoje leva a {atual}."));
        }
        Some(_) => {}
    }
    if !dns_ok(estado) {
        let registros = estado["records"].as_array().cloned().unwrap_or_default();
        let verbo = if registros.is_empty() { "Criar" } else { "Trocar" };
        passos.push(format!("{verbo} o registro de DNS {host}, do tipo CNAME, apontando para o túnel deste servidor."));
        for r in &registros {
            let conteudo = &r["content"];
            let c = texto(conteudo);
            let onde = if c.ends_with(".cfargotunnel.com") && conteudo.as_str() != estado["target"].as_str() {
                "outro túnel da Cloudflare".to_string()
            } else {
                c.clone()
            };
            trocas.push(format!("No DNS, {host} hoje aponta para {onde} ({}).", texto(&r["type"])));
        }
    }
    // Mesmo conteúdo que o Python hashea: [host, túnel, regra atual ou null, registros].
    let semente = json!([host, estado["tunnel"], regra_atual.cloned().unwrap_or(Value::Null), estado["records"]]);
    let digest = Sha256::digest(json_py(&semente).as_bytes());
    let codigo: String = digest.iter().map(|b| format!("{:02x}", b)).collect::<String>()[..16].to_string();
    json!({"host": host, "steps": passos, "replaces": trocas, "code": codigo})
}

/// Configuração do túnel com o endereço. Igual a cloudflare.with_rule.
pub fn com_regra(config: &Value, host: &str) -> Value {
    let mut regras: Vec<Value> = config["ingress"]
        .as_array()
        .map(|a| a.iter().filter(|r| {
            r.get("hostname").and_then(Value::as_str) != Some(host)
                || r.get("path").map_or(false, |p| !p.is_null() && p.as_str() != Some(""))
        }).cloned().collect())
        .unwrap_or_default();
    let em = regras.iter().position(|r| {
        let nome = r.get("hostname").and_then(Value::as_str).unwrap_or("");
        nome.is_empty() || nome.contains('*')
    }).unwrap_or(regras.len());
    regras.insert(em, json!({"hostname": host, "service": SERVICO}));
    let ultimo_tem_nome = regras.last().and_then(|r| r.get("hostname")).and_then(Value::as_str).map_or(false, |s| !s.is_empty());
    if ultimo_tem_nome {
        regras.push(curinga_final());
    }
    let mut saida = config.as_object().cloned().unwrap_or_default();
    saida.insert("ingress".into(), Value::Array(regras));
    Value::Object(saida)
}

/// JSON como o json.dumps(sort_keys=True) do Python: chaves ordenadas, ", " e ": ", ASCII com \uXXXX.
pub fn json_py(v: &Value) -> String {
    match v {
        Value::Null => "null".into(),
        Value::Bool(b) => if *b { "true" } else { "false" }.into(),
        Value::Number(n) => n.to_string(),
        Value::String(s) => cadeia_py(s),
        Value::Array(a) => format!("[{}]", a.iter().map(json_py).collect::<Vec<_>>().join(", ")),
        Value::Object(o) => {
            let mut chaves: Vec<&String> = o.keys().collect();
            chaves.sort();
            format!("{{{}}}", chaves.iter().map(|k| format!("{}: {}", cadeia_py(k), json_py(&o[*k]))).collect::<Vec<_>>().join(", "))
        }
    }
}

fn cadeia_py(s: &str) -> String {
    let mut out = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            ' '..='~' => out.push(c),
            _ => {
                let mut unidades = [0u16; 2];
                for u in c.encode_utf16(&mut unidades) {
                    out.push_str(&format!("\\u{:04x}", u));
                }
            }
        }
    }
    out.push('"');
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Value {
        serde_json::from_str(include_str!("../../tests/fixtures/cloudflare_plano_casos.json")).unwrap()
    }

    #[test]
    fn plano_e_regra_batem_com_o_python() {
        let f = fixture();
        for caso in f["casos"].as_array().unwrap() {
            let host = caso["host"].as_str().unwrap();
            let estado = &caso["estado"];
            assert_eq!(plano(estado, host), caso["plano"], "caso: {}", caso["nome"]);
            assert_eq!(com_regra(&estado["config"], host), caso["com_regra"], "caso: {}", caso["nome"]);
        }
    }

    #[test]
    fn ids_do_token_batem_com_o_python() {
        let f = fixture();
        for caso in f["tokens"].as_array().unwrap() {
            let token = caso["token"].as_str().unwrap();
            match ids_do_tunel(token) {
                Ok((a, t)) => assert_eq!(json!([a, t]), caso["ok"], "token {token}"),
                Err(e) => assert_eq!(e, caso["erro"].as_str().unwrap(), "token {token}"),
            }
        }
    }

    #[test]
    fn json_py_segue_o_dumps_do_python() {
        assert_eq!(json_py(&json!({"b": [1, null], "a": "é\"\n"})), "{\"a\": \"\\u00e9\\\"\\n\", \"b\": [1, null]}");
    }
}
