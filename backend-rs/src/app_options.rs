//! Formulário de um app publicado, lido do compose dele (app_options.read no Python).
//! Módulo próprio: a rota GET .../options é da [R6], que reaproveita este arquivo.

use regex::Regex;
use serde_json::{json, Map, Value};
use std::collections::HashMap;
use std::sync::OnceLock;

const STACKS_DIR: &str = "/srv/stacks";
const DOCKER_SOCKET: &str = "/var/run/docker.sock";
const RESTART: [&str; 4] = ["unless-stopped", "always", "on-failure", "no"];
const CAPABILITIES: &[&str] = &[
    "AUDIT_CONTROL", "AUDIT_READ", "BLOCK_SUSPEND", "BPF", "CHECKPOINT_RESTORE", "DAC_READ_SEARCH", "IPC_LOCK",
    "IPC_OWNER", "LEASE", "LINUX_IMMUTABLE", "MAC_ADMIN", "MAC_OVERRIDE", "NET_ADMIN", "NET_BROADCAST", "PERFMON",
    "SYS_ADMIN", "SYS_BOOT", "SYS_MODULE", "SYS_NICE", "SYS_PACCT", "SYS_PTRACE", "SYS_RAWIO", "SYS_RESOURCE",
    "SYS_TIME", "SYS_TTY_CONFIG", "SYSLOG", "WAKE_ALARM",
];

/// str(x) do Python para um valor do YAML.
fn texto(v: &Value) -> String {
    match v {
        Value::Null => "None".into(),
        Value::Bool(b) => if *b { "True" } else { "False" }.into(),
        Value::String(s) => s.clone(),
        outro => outro.to_string(),
    }
}

/// Valor de exibição (_plain): $$ vira $; booleanos em minúsculas.
fn plano(v: &Value) -> String {
    match v {
        Value::Null => String::new(),
        Value::Bool(b) => if *b { "true" } else { "false" }.into(),
        outro => texto(outro).replace("$$", "$"),
    }
}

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

/// _path: sem espaços nas pontas e sem barra final; "/" se vazio.
fn caminho(p: &str) -> String {
    let t = p.trim().trim_end_matches('/');
    if t.is_empty() { "/".into() } else { t.into() }
}

/// Montagem (app_options.mount): origem, destino e somente leitura.
fn montagem(item: &Value) -> (String, String, bool) {
    if let Value::Object(o) = item {
        let s = |k: &str| o.get(k).filter(|v| verdadeiro(Some(v))).map(texto).unwrap_or_default();
        let ro = o.get("read_only").is_some_and(|v| verdadeiro(Some(v)));
        return (s("source"), s("target"), ro);
    }
    let t = texto(item);
    let partes: Vec<&str> = t.split(':').collect();
    if partes.len() > 1 {
        (partes[0].into(), partes[1].into(), partes[2..].contains(&"ro"))
    } else {
        (String::new(), partes[0].into(), false)
    }
}

/// Rótulos do serviço como dict: a última ocorrência da chave vale.
fn rotulos(servico: &Value) -> HashMap<String, String> {
    let mut m = HashMap::new();
    match servico.get("labels") {
        Some(Value::Object(o)) => {
            for (k, v) in o {
                m.insert(k.clone(), texto(v));
            }
        }
        Some(Value::Array(a)) => {
            for item in a {
                let t = texto(item);
                let (k, v) = t.split_once('=').unwrap_or((t.as_str(), ""));
                m.insert(k.to_string(), v.to_string());
            }
        }
        _ => {}
    }
    m
}

/// Quoting do shlex.join: palavra segura fica como está; o resto vai entre aspas simples.
fn shlex_quote(s: &str) -> String {
    if s.is_empty() {
        return "''".into();
    }
    if s.chars().all(|c| c.is_ascii_alphanumeric() || "@%+=:,./-_".contains(c)) {
        return s.into();
    }
    format!("'{}'", s.replace('\'', "'\"'\"'"))
}

fn memoria(servico: &Value) -> Option<i64> {
    let limite = servico.get("mem_limit").filter(|v| verdadeiro(Some(v))).cloned().or_else(|| {
        servico.get("deploy").and_then(|d| d.get("resources")).and_then(|r| r.get("limits")).and_then(|l| l.get("memory")).cloned()
    })?;
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"^(\d+(?:\.\d+)?)\s*([bkmg]?)b?$").unwrap());
    let t = texto(&limite).trim().to_lowercase();
    let c = re.captures(&t)?;
    let n: f64 = c[1].parse().ok()?;
    let fator = match &c[2] {
        "" | "b" => 1.0 / 1048576.0,
        "k" => 1.0 / 1024.0,
        "m" => 1.0,
        _ => 1024.0,
    };
    let v = (n * fator) as i64;
    if v == 0 { None } else { Some(v) }
}

fn rede_extra(servico: &Value) -> String {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re = RE.get_or_init(|| Regex::new(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$").unwrap());
    let nomes: Vec<String> = match servico.get("networks") {
        Some(Value::Object(o)) => o.keys().cloned().collect(),
        Some(Value::Array(a)) => a.iter().map(texto).collect(),
        _ => Vec::new(),
    };
    nomes
        .into_iter()
        .find(|n| n != "proxy" && n != "internal" && re.is_match(n))
        .unwrap_or_else(|| "proxy".into())
}

/// Formulário do app; None se o serviço principal não existir. `conhecidas`: pastas de dados do catálogo.
pub fn ler(compose: &str, app_id: &str, conhecidas: &[String], dominio: &str) -> Option<Value> {
    let raiz: Value = serde_yaml_ng::from_str(compose).ok()?;
    let servicos = raiz.get("services").and_then(Value::as_object)?;
    let servico = servicos.get(app_id).filter(|s| s.is_object())?;
    let rot = rotulos(servico);
    let regra = rot.get(&format!("traefik.http.routers.{app_id}.rule")).cloned().unwrap_or_default();
    static HOST: OnceLock<Regex> = OnceLock::new();
    let host = HOST.get_or_init(|| Regex::new(r"Host\(`([^`]+)`\)").unwrap()).captures(&regra).map(|c| c[1].to_string());
    let roteada = rot.get(&format!("traefik.http.services.{app_id}.loadbalancer.server.port")).cloned().unwrap_or_default();
    let middlewares = rot.get(&format!("traefik.http.routers.{app_id}.middlewares")).cloned().unwrap_or_default();

    let mut portas: Vec<Value> = Vec::new();
    for item in servico.get("ports").and_then(Value::as_array).cloned().unwrap_or_default() {
        let (host_p, cont, proto, ip) = if let Value::Object(o) = &item {
            let s = |k: &str| o.get(k).filter(|v| verdadeiro(Some(v))).map(texto).unwrap_or_default();
            let proto = o.get("protocol").filter(|v| verdadeiro(Some(v))).map(texto).unwrap_or_else(|| "tcp".into());
            (s("published"), s("target"), proto, s("host_ip"))
        } else {
            let t = texto(&item);
            let (resto, proto) = match t.split_once('/') {
                Some((a, b)) => (a.to_string(), b.to_string()),
                None => (t.clone(), "tcp".to_string()),
            };
            let mut partes: Vec<String> = vec!["".into(), "".into(), "".into()];
            partes.extend(resto.split(':').map(String::from));
            let n = partes.len();
            (partes[n - 2].clone(), partes[n - 1].clone(), proto, partes[n - 3].clone())
        };
        if host_p.chars().all(|c| c.is_ascii_digit()) && !host_p.is_empty() && cont.chars().all(|c| c.is_ascii_digit()) && !cont.is_empty() {
            portas.push(json!({
                "host": host_p.parse::<i64>().unwrap_or(0),
                "container": cont.parse::<i64>().unwrap_or(0),
                "protocol": if proto == "udp" { "udp" } else { "tcp" },
                "ip": ip,
            }));
        }
    }
    let principal = if !roteada.is_empty() || portas.is_empty() { None } else { Some(portas.remove(0)) };

    let mut dados: Vec<String> = conhecidas.to_vec();
    let mut pastas: Vec<Value> = Vec::new();
    let mut socket = false;
    let prefixo = format!("{STACKS_DIR}/{app_id}/");
    for item in servico.get("volumes").and_then(Value::as_array).cloned().unwrap_or_default() {
        let (origem, alvo, ro) = montagem(&item);
        let alvo = caminho(&alvo);
        if origem.starts_with(&prefixo) {
            if !dados.contains(&alvo) {
                dados.push(alvo);
            }
        } else if origem.starts_with('/') && caminho(&origem) == DOCKER_SOCKET && alvo == DOCKER_SOCKET {
            socket = true;
        } else if origem.starts_with('/') {
            pastas.push(json!({"host": plano(&Value::String(caminho(&origem))), "container": plano(&Value::String(alvo)), "read_only": ro}));
        }
    }
    let montados: Vec<String> = pastas.iter().filter_map(|f| f["container"].as_str().map(String::from)).collect();

    let comando = match servico.get("command") {
        Some(Value::Array(a)) => a.iter().map(|c| shlex_quote(&texto(c))).collect::<Vec<_>>().join(" "),
        Some(v) if verdadeiro(Some(v)) => plano(v),
        _ => String::new(),
    };
    let cota = servico.get("cpu_shares").filter(|v| verdadeiro(Some(v))).and_then(Value::as_i64).unwrap_or(1024);
    let reinicio = match servico.get("restart") {
        Some(Value::Bool(false)) => "no".to_string(),
        v => texto(v.filter(|x| verdadeiro(Some(x))).unwrap_or(&Value::String("unless-stopped".into()))).split(':').next().unwrap_or("").to_string(),
    };
    let reinicio = if RESTART.contains(&reinicio.as_str()) { reinicio } else { "unless-stopped".to_string() };
    let ambiente: Vec<Value> = match servico.get("environment") {
        Some(Value::Object(o)) => o.iter().map(|(k, v)| (k.clone(), v.clone())).collect::<Vec<_>>(),
        Some(Value::Array(a)) => a
            .iter()
            .map(|i| {
                let t = texto(i);
                let (k, v) = t.split_once('=').unwrap_or((t.as_str(), ""));
                (k.to_string(), Value::String(v.to_string()))
            })
            .collect(),
        _ => Vec::new(),
    }
    .into_iter()
    .map(|(k, v)| {
        let segredo = texto(&v).starts_with("${");
        json!({"name": k, "value": if segredo { String::new() } else { plano(&v) }, "secret": segredo})
    })
    .collect();
    let dispositivos: Vec<Value> = servico
        .get("devices")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default()
        .iter()
        .map(|d| {
            let t = texto(d);
            let p: Vec<&str> = t.split(':').collect();
            json!({"host": p[0], "container": p.get(1).copied().unwrap_or("")})
        })
        .collect();
    let capacidades: Vec<Value> = servico
        .get("cap_add")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default()
        .iter()
        .map(texto)
        .filter(|c| CAPABILITIES.contains(&c.as_str()))
        .map(Value::String)
        .collect();
    let rede_valor = if servico.get("network_mode").and_then(Value::as_str) == Some("host") { "host".to_string() } else { rede_extra(servico) };
    let modo_auth = if roteada.is_empty() || middlewares.contains("authelia") { "auth" } else { "public" };

    Some(json!({
        "image": servico.get("image").filter(|v| verdadeiro(Some(v))).map(texto).unwrap_or_default(),
        "port": if roteada.chars().all(|c| c.is_ascii_digit()) && !roteada.is_empty() {
            roteada.parse::<i64>().ok().map(Value::from).unwrap_or(Value::Null)
        } else {
            principal.as_ref().map(|p| p["container"].clone()).unwrap_or(Value::Null)
        },
        "subdomain": host.map(|h| h.strip_suffix(&format!(".{dominio}")).unwrap_or(&h).to_string()).unwrap_or_else(|| app_id.to_string()),
        "auth_mode": modo_auth,
        "rate_limit": middlewares.contains("ratelimit"),
        "with_postgres": servicos.contains_key(&format!("{app_id}-db")),
        "volumes": dados.into_iter().filter(|p| !montados.contains(p)).collect::<Vec<_>>(),
        "options": {
            "env": ambiente,
            "host_port": principal.as_ref().map(|p| p["host"].clone()).unwrap_or(Value::Null),
            "ports": portas,
            "host_folders": pastas,
            "network": rede_valor,
            "restart": reinicio,
            "memory_mb": memoria(servico),
            "cpu": if cota < 1024 { "low" } else if cota > 1024 { "high" } else { "normal" },
            "command": plano(&Value::String(comando)),
            "devices": dispositivos,
            "capabilities": capacidades,
            "privileged": verdadeiro(servico.get("privileged")),
            "docker_socket": socket,
        },
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn formulario_bate_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/app_options_read_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let conhecidas: Vec<String> = serde_json::from_value(caso["known"].clone()).unwrap();
            let obtido = ler(caso["compose"].as_str().unwrap(), "meuapp", &conhecidas, caso["dominio"].as_str().unwrap());
            let esperado = if caso["esperado"].is_null() { None } else { Some(caso["esperado"].clone()) };
            if obtido != esperado {
                falhas.push(format!("obtido {obtido:?}\n  esperado {esperado:?}"));
            }
        }
        assert!(falhas.is_empty(), "divergências:\n{}", falhas.join("\n"));
    }
}
