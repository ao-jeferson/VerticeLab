//! Trechos de texto do compose gerado para um app (env_lines, folder_lines, port_lines, extra_lines em app_options.py).
//! Saída igual ao Python byte a byte; os casos saem de tests/gerar_linhas_compose_casos.py.

use crate::app_options::{caminho, shlex_split, texto};
use serde_json::Value;

const SOCKET: &str = "/var/run/docker.sock";

/// json.dumps(texto.replace("$", "$$"), ensure_ascii=False): texto entre aspas duplas, sem o Compose trocar $.
pub fn aspas(t: &str) -> String {
    serde_json::to_string(&t.replace('$', "$$")).unwrap_or_default()
}

fn lista<'a>(v: &'a Value, chave: &str) -> &'a [Value] {
    v[chave].as_array().map(|a| a.as_slice()).unwrap_or(&[])
}

fn verdadeiro(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64().is_some_and(|x| x != 0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

/// Bloco environment: segredo vira ${NOME:?...} (o valor fica no Komodo).
pub fn env_lines(opts: &Value) -> String {
    let variaveis = lista(opts, "env");
    if variaveis.is_empty() {
        return String::new();
    }
    let mut saida = String::from("    environment:\n");
    for e in variaveis {
        let nome = texto(&e["name"]).trim().to_string();
        let valor = if e["secret"].as_bool().unwrap_or(false) {
            format!("\"${{{nome}:?defina {nome} no Komodo}}\"")
        } else {
            aspas(&texto(&e["value"]))
        };
        saida.push_str(&format!("      {nome}: {valor}\n"));
    }
    saida
}

/// Pastas do servidor e o socket do Docker, se o app pede (folder_lines).
pub fn folder_lines(opts: &Value) -> String {
    let mut saida = String::new();
    for f in lista(opts, "host_folders") {
        let ro = if f["read_only"].as_bool().unwrap_or(false) { ":ro" } else { "" };
        let linha = format!("{}:{}{ro}", caminho(&texto(&f["host"])), caminho(&texto(&f["container"])));
        saida.push_str(&format!("      - {}\n", aspas(&linha)));
    }
    if opts["docker_socket"].as_bool().unwrap_or(false) {
        saida.push_str(&format!("      - {}\n", aspas(&format!("{SOCKET}:{SOCKET}"))));
    }
    saida
}

/// Portas extras do servidor, com IP e /udp quando for o caso (port_lines).
pub fn port_lines(opts: &Value) -> String {
    let mut saida = String::new();
    for p in lista(opts, "ports") {
        let ip = texto(&p["ip"]);
        let prefixo = if ip.is_empty() { String::new() } else { format!("{ip}:") };
        let udp = if p["protocol"].as_str() == Some("udp") { "/udp" } else { "" };
        saida.push_str(&format!("      - \"{prefixo}{}:{}{udp}\"\n", texto(&p["host"]), texto(&p["container"])));
    }
    saida
}

/// Opções avançadas do serviço principal; as que estão no padrão não aparecem (extra_lines).
pub fn extra_lines(opts: &Value) -> String {
    let mut saida = String::new();
    let comando = if opts["command"].is_null() { String::new() } else { texto(&opts["command"]) };
    if !comando.trim().is_empty() {
        // Comando já validado por check(); se não fechar, o Python levantaria erro, e aqui fica vazio.
        let partes = shlex_split(&comando).unwrap_or_default();
        let itens: Vec<String> = partes.iter().map(|a| aspas(a)).collect();
        saida.push_str(&format!("    command: [{}]\n", itens.join(", ")));
    }
    if let Some(mb) = opts["memory_mb"].as_i64().filter(|m| *m != 0) {
        saida.push_str(&format!("    mem_limit: {mb}m\n"));
    }
    let cpu = opts["cpu"].as_str().unwrap_or("normal");
    if cpu != "normal" {
        let cotas = [("low", 256), ("high", 2048)];
        if let Some((_, c)) = cotas.iter().find(|(n, _)| *n == cpu) {
            saida.push_str(&format!("    cpu_shares: {c}\n"));
        }
    }
    if opts["privileged"].as_bool().unwrap_or(false) {
        saida.push_str("    privileged: true\n");
    }
    let capacidades: Vec<String> = lista(opts, "capabilities").iter().map(texto).collect();
    if verdadeiro(&opts["capabilities"]) {
        saida.push_str("    cap_add:\n");
        for c in capacidades {
            saida.push_str(&format!("      - {c}\n"));
        }
    }
    let dispositivos = lista(opts, "devices");
    if !dispositivos.is_empty() {
        saida.push_str("    devices:\n");
        for d in dispositivos {
            let host = texto(&d["host"]).trim().to_string();
            let contem = texto(&d["container"]).trim().to_string();
            let alvo = if contem.is_empty() { host.clone() } else { contem };
            saida.push_str(&format!("      - {}\n", aspas(&format!("{host}:{alvo}"))));
        }
    }
    saida
}

/// Labels do roteador: túnel usa a porta 80; modo direto usa HTTPS com Let's Encrypt (_router_labels).
/// `direto` vem da configuração "exposure" no banco, lida pelo chamador.
pub fn router_labels(app_id: &str, direto: bool) -> String {
    if !direto {
        return format!("      - \"traefik.http.routers.{app_id}.entrypoints=web\"");
    }
    [
        format!("      - \"traefik.http.routers.{app_id}.entrypoints=websecure\""),
        format!("      - \"traefik.http.routers.{app_id}.tls=true\""),
        format!("      - \"traefik.http.routers.{app_id}.tls.certresolver=le\""),
    ]
    .join("\n")
}

/// Labels do limite de requisições do serviço (rl_labels de _build_app_compose).
pub fn rl_labels(app_id: &str, limite: bool, direto: bool) -> String {
    if !limite {
        return String::new();
    }
    crate::protecao_app::rate_config(direto)
        .iter()
        .map(|(k, v)| format!("\n      - \"traefik.http.middlewares.{app_id}-ratelimit.{k}={v}\""))
        .collect::<String>()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn linhas_batem_com_o_python_byte_a_byte() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/linhas_compose_casos.json")).unwrap();
        for c in casos {
            let o = &c["opcoes"];
            assert_eq!(env_lines(o), c["env"], "env: {}", c["nome"]);
            assert_eq!(folder_lines(o), c["pastas"], "pastas: {}", c["nome"]);
            assert_eq!(port_lines(o), c["portas"], "portas: {}", c["nome"]);
            assert_eq!(extra_lines(o), c["extra"], "extra: {}", c["nome"]);
        }
    }

    #[test]
    fn rotas_e_limites_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/rotas_labels_casos.json")).unwrap();
        for c in casos {
            let app = c["app"].as_str().unwrap();
            let direto = c["direto"].as_bool().unwrap();
            assert_eq!(router_labels(app, direto), c["router"], "router {app} {direto}");
            assert_eq!(rl_labels(app, true, direto), c["limite"], "limite {app} {direto}");
            assert_eq!(rl_labels(app, false, direto), c["sem_limite"], "sem limite {app}");
        }
    }
}
