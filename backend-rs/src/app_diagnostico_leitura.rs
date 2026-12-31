//! Fatos do app lidos do Docker (app/app_diagnosis.py::gather), sem E/S.
//! A rota lê o inspect, o stats, o log e os vizinhos pelo socket e monta a `entrada`;
//! esta função só transforma essa leitura nos fatos que o diagnóstico usa.
//! A porta (probe_port) entra como `porta_aberta`: quem testa a conexão é a rota.

use regex::Regex;
use serde_json::{json, Value};
use std::sync::OnceLock;

use crate::app_problemas;

const PORTA_TAMANHO_MAX: usize = 300;

fn texto<'a>(v: &'a Value, chave: &str) -> &'a str {
    v.get(chave).and_then(Value::as_str).unwrap_or("")
}

fn flag(v: &Value, chave: &str) -> bool {
    v.get(chave).and_then(Value::as_bool).unwrap_or(false)
}

fn inteiro(v: &Value, chave: &str) -> i64 {
    v.get(chave).and_then(Value::as_i64).unwrap_or(0)
}

fn sub<'a>(v: &'a Value, chave: &str) -> &'a Value {
    v.get(chave).unwrap_or(&Value::Null)
}

fn erro_de_log() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)(error|fatal|exception|traceback|panic|failed|denied|refused)").unwrap())
}

fn ansi() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"\x1b\[[0-9;]*m").unwrap())
}

/// Última linha do log que parece erro, sem códigos de cor e com teto de tamanho. Vazia se nenhuma.
pub fn ultima_linha_de_erro(logs: &str) -> String {
    let mut achada = String::new();
    for linha in logs.lines() {
        let limpa = ansi().replace_all(linha, "").trim().to_string();
        if !limpa.is_empty() && erro_de_log().is_match(&limpa) {
            achada = limpa;
        }
    }
    achada.chars().take(PORTA_TAMANHO_MAX).collect()
}

/// Há rota com domínio nos rótulos. Rótulo sem domínio (Host(`komodo.`)) não conta.
pub fn regra_com_dominio(rotulos: &Value) -> bool {
    let Some(mapa) = rotulos.as_object() else { return false };
    mapa.iter().any(|(chave, valor)| {
        let Some(regra) = valor.as_str() else { return false };
        chave.starts_with("traefik.http.routers.")
            && chave.ends_with(".rule")
            && regra.contains("Host(`")
            && !regra.split("Host(`").nth(1).unwrap_or("").split('`').next().unwrap_or("").ends_with('.')
    })
}

fn r1(x: f64) -> f64 {
    (x * 10.0).round() / 10.0
}

fn r2(x: f64) -> f64 {
    (x * 100.0).round() / 100.0
}

/// CPU e memória numa leitura do Docker, com os limites configurados.
fn recursos(stats: &Value, attrs: &Value) -> Value {
    let cpu = sub(stats, "cpu_stats");
    let antes = sub(stats, "precpu_stats");
    let uso_cpu = |v: &Value| sub(v, "cpu_usage").get("total_usage").and_then(Value::as_i64).unwrap_or(0);
    let usado = uso_cpu(cpu) - uso_cpu(antes);
    let total = inteiro(cpu, "system_cpu_usage") - inteiro(antes, "system_cpu_usage");
    let cpu_percent = if total > 0 && usado > 0 { r1(100.0 * usado as f64 / total as f64) } else { 0.0 };

    let memoria = sub(stats, "memory_stats");
    let detalhe = sub(memoria, "stats");
    let cache = detalhe
        .get("inactive_file")
        .or(detalhe.get("total_inactive_file"))
        .and_then(Value::as_i64)
        .unwrap_or(0);
    let memoria_usada = (inteiro(memoria, "usage") - cache).max(0);
    let host = sub(attrs, "HostConfig");
    let limite = match inteiro(host, "Memory") {
        0 => {
            let bruto = inteiro(memoria, "limit");
            if bruto > 0 && bruto < (1i64 << 62) { Some(bruto) } else { None }
        }
        m => Some(m),
    };
    let nanos = inteiro(host, "NanoCpus");
    let cpu_limit = if nanos == 0 { Value::Null } else { json!(r2(nanos as f64 / 1e9)) };
    json!({
        "cpu_percent": cpu_percent,
        "memory_bytes": memoria_usada,
        "memory_limit_bytes": limite,
        "memory_percent": limite.map(|l| r1(100.0 * memoria_usada as f64 / l as f64)),
        "cpu_limit": cpu_limit,
    })
}

/// Outros containers do mesmo projeto Compose, pelo nome do serviço.
fn vizinhos(projeto: &[Value], nome: &str, rotulos: &Value) -> Vec<Value> {
    let Some(projeto_do_app) = rotulos.get("com.docker.compose.project").and_then(Value::as_str) else {
        return Vec::new();
    };
    let mut saida: Vec<Value> = projeto
        .iter()
        .filter(|c| texto(c, "name") != nome)
        .filter(|c| sub(c, "labels").get("com.docker.compose.project").and_then(Value::as_str) == Some(projeto_do_app))
        .map(|c| {
            let servico = sub(c, "labels").get("com.docker.compose.service").and_then(Value::as_str).filter(|s| !s.is_empty());
            json!({"name": texto(c, "name"), "service": servico.unwrap_or(texto(c, "name")), "status": texto(c, "status")})
        })
        .collect();
    saida.sort_by(|a, b| texto(a, "service").cmp(texto(b, "service")));
    saida
}

/// Fatos do app. `entrada` traz a leitura do Docker e das rotas; o resultado é o gather do Python.
pub fn fatos(entrada: &Value) -> Value {
    let nome = texto(entrada, "nome");
    let rotas = entrada.get("rotas").and_then(Value::as_array).cloned().unwrap_or_default();
    let mut f = json!({
        "name": nome, "exists": false, "update_available": flag(entrada, "atualizacao"), "expects_route": false,
        "route": null, "status": "", "health": null, "exit_code": null, "restart_count": 0, "finished": false,
        "port_open": null, "image": null, "image_version": null, "oom_killed": false, "mounts": [],
        "networks": null, "ports": [], "resources": null, "dependencies": [], "log_problems": [], "last_error": "",
    });

    if !flag(entrada, "ausente") {
        let attrs = sub(entrada, "inspect");
        let estado = sub(attrs, "State");
        let config = sub(attrs, "Config");
        let host = sub(attrs, "HostConfig");
        let politica = sub(host, "RestartPolicy").get("Name").and_then(Value::as_str);
        let rotulos = sub(config, "Labels");
        let status = texto(estado, "Status").to_string();
        let codigo = estado.get("ExitCode").and_then(Value::as_i64);
        let rede = sub(attrs, "NetworkSettings").get("Networks").and_then(Value::as_object).cloned().unwrap_or_default();

        let mut redes: Vec<(String, Value)> = rede
            .iter()
            .map(|(n, v)| {
                let ip = v.get("IPAddress").and_then(Value::as_str).filter(|s| !s.is_empty());
                (n.clone(), json!({"name": n, "ip": ip}))
            })
            .collect();
        redes.sort_by(|a, b| a.0.cmp(&b.0));

        let mut portas: Vec<String> = sub(config, "ExposedPorts").as_object().map(|m| m.keys().cloned().collect()).unwrap_or_default();
        portas.sort();

        let montagens: Vec<Value> = attrs
            .get("Mounts")
            .and_then(Value::as_array)
            .map(|lista| {
                lista
                    .iter()
                    .map(|m| {
                        let origem = m.get("Name").and_then(Value::as_str).filter(|s| !s.is_empty())
                            .or(m.get("Source").and_then(Value::as_str).filter(|s| !s.is_empty()));
                        json!({"type": m.get("Type"), "source": origem, "destination": m.get("Destination"), "rw": flag(m, "RW")})
                    })
                    .collect()
            })
            .unwrap_or_default();

        let logs = texto(entrada, "logs");
        let problemas: Vec<Value> = app_problemas::diagnose(logs, &status)
            .into_iter()
            .filter(|p| texto(p, "id") != "desconhecido")
            .collect();

        let finalizado = status == "exited"
            && codigo == Some(0)
            && !matches!(politica, Some("always") | Some("unless-stopped"));
        let rodando = status == "running";
        let projeto = entrada.get("projeto").and_then(Value::as_array).cloned().unwrap_or_default();

        f["exists"] = json!(true);
        f["status"] = json!(status);
        f["health"] = sub(estado, "Health").get("Status").cloned().unwrap_or(Value::Null);
        f["exit_code"] = json!(codigo);
        f["restart_count"] = json!(inteiro(attrs, "RestartCount"));
        f["finished"] = json!(finalizado);
        f["expects_route"] = json!(regra_com_dominio(rotulos));
        f["image"] = config.get("Image").cloned().unwrap_or(Value::Null);
        f["image_version"] = rotulos.get("org.opencontainers.image.version").cloned().unwrap_or(Value::Null);
        f["oom_killed"] = json!(flag(estado, "OOMKilled"));
        f["mounts"] = json!(montagens);
        f["networks"] = json!(redes.into_iter().map(|(_, v)| v).collect::<Vec<_>>());
        f["ports"] = json!(portas);
        f["dependencies"] = json!(vizinhos(&projeto, nome, rotulos));
        f["last_error"] = json!(ultima_linha_de_erro(logs));
        f["log_problems"] = json!(problemas);
        if rodando {
            f["port_open"] = entrada.get("porta_aberta").cloned().unwrap_or(Value::Null);
            f["resources"] = match entrada.get("stats") {
                Some(s) if !s.is_null() => recursos(s, attrs),
                _ => Value::Null,
            };
        }
    }

    for r in &rotas {
        if texto(r, "name") == nome {
            f["route"] = json!({"found": true, "ok": flag(r, "ok"), "code": inteiro(r, "http_code")});
            break;
        }
    }
    f
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn leitura_do_docker_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_diagnostico_leitura_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in f["casos"].as_array().unwrap() {
            let obtido = fatos(&caso["entrada"]);
            if obtido != caso["resultado"] {
                falhas.push(format!("{}:\n  obtido {obtido}\n  esperado {}", caso["titulo"], caso["resultado"]));
            }
        }
        assert!(falhas.is_empty(), "leitura diferente do Python:\n{}", falhas.join("\n"));
    }
}
