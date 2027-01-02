//! Formulário de um app publicado, lido do compose dele (app_options.read no Python).
//! Módulo próprio: a rota GET .../options é da [R6], que reaproveita este arquivo.

use regex::Regex;
use serde_json::{json, Value};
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
pub(crate) fn texto(v: &Value) -> String {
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
pub(crate) fn caminho(p: &str) -> String {
    let t = p.trim().trim_end_matches('/');
    if t.is_empty() { "/".into() } else { t.into() }
}

/// Montagem (app_options.mount): origem, destino e somente leitura.
pub(crate) fn montagem(item: &Value) -> (String, String, bool) {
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
pub(crate) fn rotulos(servico: &Value) -> HashMap<String, String> {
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

fn env_re(s: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^[A-Za-z_][A-Za-z0-9_]{0,99}$").unwrap()).is_match(s)
}

fn caminho_servidor_re(s: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^/[^:\x00-\x1f]*$").unwrap()).is_match(s)
}

fn dispositivo_re(s: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^/dev/[A-Za-z0-9._/-]+$").unwrap()).is_match(s)
}

fn tem_controle(s: &str) -> bool {
    s.chars().any(|c| (c as u32) < 0x20)
}

/// shlex.split (posix, sem comentários): divide o comando como o Python. None se as aspas não fecham ou a barra fica no fim.
pub fn shlex_split(texto: &str) -> Option<Vec<String>> {
    #[derive(PartialEq)]
    enum Estado {
        Fora,
        Simples,
        Dupla,
    }
    let mut tokens: Vec<String> = Vec::new();
    let mut atual: Option<String> = None;
    let mut estado = Estado::Fora;
    let mut it = texto.chars().peekable();
    while let Some(c) = it.next() {
        match estado {
            Estado::Fora => match c {
                c if c.is_whitespace() => {
                    if let Some(t) = atual.take() {
                        tokens.push(t);
                    }
                }
                '\'' => {
                    estado = Estado::Simples;
                    atual.get_or_insert_with(String::new);
                }
                '"' => {
                    estado = Estado::Dupla;
                    atual.get_or_insert_with(String::new);
                }
                '\\' => {
                    let prox = it.next()?;
                    atual.get_or_insert_with(String::new).push(prox);
                }
                outro => atual.get_or_insert_with(String::new).push(outro),
            },
            Estado::Simples => match c {
                '\'' => estado = Estado::Fora,
                outro => atual.get_or_insert_with(String::new).push(outro),
            },
            Estado::Dupla => match c {
                '"' => estado = Estado::Fora,
                '\\' => match it.peek() {
                    Some('"') | Some('\\') => {
                        let prox = it.next()?;
                        atual.get_or_insert_with(String::new).push(prox);
                    }
                    _ => atual.get_or_insert_with(String::new).push('\\'),
                },
                outro => atual.get_or_insert_with(String::new).push(outro),
            },
        }
    }
    if estado != Estado::Fora {
        return None;
    }
    if let Some(t) = atual {
        tokens.push(t);
    }
    Some(tokens)
}

pub(crate) fn shlex_valido(texto: &str) -> bool {
    shlex_split(texto).is_some()
}

/// Primeira regra que a opção quebra (app_options.check), com a mesma mensagem do Python; None se estiver certa.
pub fn checar(opts: &Value) -> Option<String> {
    let texto_de = |v: &Value| v.as_str().unwrap_or("").to_string();
    let variaveis: Vec<Value> = opts["env"].as_array().cloned().unwrap_or_default();
    let nomes: Vec<String> = variaveis.iter().map(|e| texto_de(&e["name"]).trim().to_string()).collect();
    for (e, nome) in variaveis.iter().zip(&nomes) {
        if !env_re(nome) {
            return Some(format!("Nome de variável inválido: {}", if nome.is_empty() { "em branco" } else { nome }));
        }
        if nomes.iter().filter(|n| *n == nome).count() > 1 {
            return Some(format!("A variável {nome} aparece mais de uma vez"));
        }
        let valor = texto_de(&e["value"]);
        if tem_controle(&valor) {
            return Some(format!("A variável {nome} precisa caber em uma linha"));
        }
        let segredo = e["secret"].as_bool().unwrap_or(false);
        if segredo && (valor.contains('\'') || valor.contains(" #") || valor.contains("[[")) {
            return Some(format!("A senha em {nome} não pode ter aspas simples, espaço seguido de # nem [["));
        }
    }
    let mut portas: Vec<(i64, String)> = opts["ports"]
        .as_array()
        .cloned()
        .unwrap_or_default()
        .iter()
        .map(|p| (p["host"].as_i64().unwrap_or(0), { let t = texto_de(&p["protocol"]); if t.is_empty() { "tcp".into() } else { t } }))
        .collect();
    if let Some(h) = opts["host_port"].as_i64().filter(|h| *h != 0) {
        portas.push((h, "tcp".into()));
    }
    for (porta, proto) in &portas {
        if portas.iter().filter(|x| x.0 == *porta && x.1 == *proto).count() > 1 {
            return Some(format!("A porta {porta}/{proto} do servidor aparece mais de uma vez"));
        }
    }
    let pastas: Vec<Value> = opts["host_folders"].as_array().cloned().unwrap_or_default();
    for f in &pastas {
        let host = texto_de(&f["host"]);
        let host = host.trim();
        if !caminho_servidor_re(host) || host.split('/').any(|x| x == "..") {
            return Some(format!("Pasta do servidor inválida: {}. Use o caminho completo, começando com /", if host.is_empty() { "em branco" } else { host }));
        }
        let destino = texto_de(&f["container"]);
        let destino = destino.trim();
        if !caminho_servidor_re(destino) || destino.split('/').any(|x| x == "..") || caminho(destino) == "/" {
            return Some(format!("Pasta do container inválida: {}", if destino.is_empty() { "em branco" } else { destino }));
        }
    }
    let alvos: Vec<String> = pastas.iter().map(|f| caminho(&texto_de(&f["container"]))).collect();
    for (i, a) in alvos.iter().enumerate() {
        if alvos[..i].contains(a) {
            return Some("Duas pastas do servidor apontam para a mesma pasta do container".into());
        }
    }
    if opts["docker_socket"].as_bool().unwrap_or(false) && alvos.iter().any(|a| a == DOCKER_SOCKET) {
        return Some(format!("A pasta {DOCKER_SOCKET} já é o socket do Docker: use a opção de socket, não uma pasta"));
    }
    for d in opts["devices"].as_array().cloned().unwrap_or_default() {
        let host = texto_de(&d["host"]);
        let contem = texto_de(&d["container"]);
        for caminho_dev in [host.trim(), contem.trim()].into_iter().filter(|x| !x.is_empty()) {
            if !dispositivo_re(caminho_dev) || caminho_dev.split('/').any(|x| x == "..") {
                return Some(format!("Dispositivo inválido: {caminho_dev}. Use um caminho de /dev"));
            }
        }
        if host.trim().is_empty() {
            return Some("Dispositivo em branco".into());
        }
    }
    for c in opts["capabilities"].as_array().cloned().unwrap_or_default() {
        let c = texto_de(&c);
        if !CAPABILITIES.contains(&c.as_str()) {
            return Some(format!("Permissão desconhecida: {c}"));
        }
    }
    let comando = texto_de(&opts["command"]);
    if tem_controle(&comando) {
        return Some("O comando precisa caber em uma linha".into());
    }
    if !shlex_valido(&comando) {
        return Some("Comando com aspas sem fechar".into());
    }
    let rede = texto_de(&opts["network"]);
    if rede == "host" && !opts["ports"].as_array().is_none_or(|a| a.is_empty()) {
        return Some("Na rede do servidor o app já usa as portas direto: remova as portas adicionais".into());
    }
    if rede == "none" {
        return Some("Sem rede o Traefik não alcança o app: escolha outra rede, ou só a proxy".into());
    }
    None
}

/// Riscos de acesso ao servidor do compose (app_options.risks), na ordem do Python e sem repetir.
pub fn riscos(compose: &str, app_id: &str) -> Vec<String> {
    let Ok(raiz) = serde_yaml_ng::from_str::<Value>(compose) else { return Vec::new() };
    let mut achados: Vec<String> = Vec::new();
    let servicos = raiz.get("services").and_then(Value::as_object).cloned().unwrap_or_default();
    let prefixo = format!("{STACKS_DIR}/{app_id}/");
    // Ordem do arquivo, como o dict do Python (o JSON ordena as chaves).
    let ordem = crate::compose_conferencia::servicos_na_ordem(compose);
    let nomes: Vec<&String> = if ordem.len() == servicos.len() { ordem.iter().collect() } else { servicos.keys().collect() };
    for nome in nomes {
        let s = &servicos[nome];
        if !s.is_object() {
            continue;
        }
        if verdadeiro(s.get("privileged")) {
            achados.push("Modo privilegiado: o app controla o servidor inteiro, como se fosse o administrador.".into());
        }
        if s.get("network_mode").and_then(Value::as_str) == Some("host") {
            achados.push("Rede do servidor: o app alcança todos os serviços internos e abre portas sem passar pelo painel.".into());
        }
        let caps: Vec<String> = s.get("cap_add").and_then(Value::as_array).cloned().unwrap_or_default().iter().map(texto).collect();
        if !caps.is_empty() {
            achados.push(format!("Permissões do sistema ({}): o app faz ações que um container comum não faz.", caps.join(", ")));
        }
        let aparelhos: Vec<String> = s
            .get("devices")
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default()
            .iter()
            .map(|d| texto(d).split(':').next().unwrap_or("").to_string())
            .collect();
        if !aparelhos.is_empty() {
            achados.push(format!("Dispositivos do servidor ({}): o app acessa o aparelho direto.", aparelhos.join(", ")));
        }
        for item in s.get("volumes").and_then(Value::as_array).cloned().unwrap_or_default() {
            let (origem, _, ro) = montagem(&item);
            let trecho = if origem.starts_with('/') { caminho(&origem) } else { String::new() };
            if trecho.is_empty() || trecho.starts_with(&prefixo) {
                continue;
            }
            if trecho.ends_with("docker.sock") {
                achados.push("Controle do Docker (docker.sock): o app pode criar, alterar e apagar qualquer container, e assim controlar o servidor.".into());
            } else if trecho == "/" {
                achados.push(format!("Disco inteiro do servidor: o app pode {} todos os arquivos.", if ro { "ler" } else { "ler, alterar e apagar" }));
            } else {
                achados.push(format!("Pasta {trecho} do servidor: o app pode {} o que está nela.", if ro { "ler" } else { "ler, alterar e apagar" }));
            }
        }
    }
    let mut unicos: Vec<String> = Vec::new();
    for a in achados {
        if !unicos.contains(&a) {
            unicos.push(a);
        }
    }
    unicos
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shlex_bate_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/shlex_casos.json")).unwrap();
        for c in casos {
            let obtido = shlex_split(c["entrada"].as_str().unwrap());
            let esperado: Option<Vec<String>> = if c["esperado"].is_null() { None } else { Some(serde_json::from_value(c["esperado"].clone()).unwrap()) };
            assert_eq!(obtido, esperado, "{}", c["entrada"]);
        }
    }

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

    #[test]
    fn checagem_bate_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/app_options_check_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for c in casos {
            let obtido = checar(&c["opcoes"]);
            let esperado = c["erro"].as_str().map(String::from);
            if obtido != esperado {
                falhas.push(format!("{}: obtido {obtido:?}, esperado {esperado:?}", c["nome"]));
            }
        }
        assert!(falhas.is_empty(), "divergências:\n{}", falhas.join("\n"));
    }

    #[test]
    fn riscos_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/app_options_risks_casos.json")).unwrap();
        for c in casos {
            let obtido = riscos(c["compose"].as_str().unwrap(), c["app"].as_str().unwrap());
            let esperado: Vec<String> = serde_json::from_value(c["esperado"].clone()).unwrap();
            assert_eq!(obtido, esperado, "{}", c["nome"]);
        }
    }
}
