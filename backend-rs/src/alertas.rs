//! Regras de alerta, iguais a app/alerts.py (funções puras, sem disco nem banco).
//! Lê o mesmo tests/fixtures/alertas_regras_casos.json que o teste Python (tests/test_alertas_regras_parity.py).
//! Ainda não envia avisos: isso vem no PR 3. Quem avalia continua sendo o Python (ver avaliador.rs).

use chrono::{TimeZone, Utc};
use chrono_tz::Tz;
use serde_json::{json, Map, Value};

const HOUR: f64 = 3600.0;
const COUNTERS: [(&str, &str); 4] = [
    ("reallocated", "setores realocados"),
    ("pending", "setores pendentes"),
    ("uncorrectable", "setores sem correção"),
    ("media_errors", "erros de mídia"),
];
const STATUS: [(&str, &str); 6] = [
    ("exited", "parado"),
    ("created", "criado, mas não iniciado"),
    ("paused", "pausado"),
    ("restarting", "reiniciando sem parar"),
    ("dead", "com falha"),
    ("removing", "sendo removido"),
];

fn num(v: &Value) -> f64 {
    v.as_f64().unwrap_or(0.0)
}

fn text(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}

/// Como o `if` do Python: booleano como está, número diferente de zero é verdadeiro (o SQLite devolve 0 ou 1).
fn truthy(v: &Value) -> bool {
    match v {
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64().map_or(false, |x| x != 0.0),
        _ => false,
    }
}

/// Python: `:g` com vírgula decimal, como em "82,5".
fn fmt_num(x: f64) -> String {
    if x.fract() == 0.0 {
        format!("{}", x as i64)
    } else {
        format!("{x}")
    }
}

fn cond(key: String, kind: &str, app: &str, text: String) -> Value {
    json!({"key": key, "kind": kind, "app": app, "text": text})
}

pub fn host_conditions(metrics: &Value, volumes: &[Value], limits: &Value) -> Vec<Value> {
    let mut found: Vec<Value> = volumes
        .iter()
        .filter(|v| num(&v["percent"]) > num(&limits["disk"]))
        .map(|v| {
            let (device, mount) = (text(&v["device"]), text(&v["mount"]));
            cond(
                format!("disk:{device}:{mount}"),
                "disk",
                "",
                format!("Disco {device} em {}% de uso ({mount})", fmt_num(num(&v["percent"]))),
            )
        })
        .collect();
    let total = num(&metrics["mem_total_gb"]);
    if total != 0.0 {
        let memory = (100.0 * num(&metrics["mem_used_gb"]) / total).round_ties_even();
        if memory > num(&limits["memory"]) {
            found.push(cond("memory:".into(), "memory", "", format!("Memória em {}% de uso", memory as i64)));
        }
    }
    if let Some(temp) = metrics["temp_c"].as_f64() {
        if temp > num(&limits["temp"]) {
            found.push(cond(
                "temp:".into(),
                "temp",
                "",
                format!("Processador a {} °C", fmt_num(temp).replace('.', ",")),
            ));
        }
    }
    found
}

pub fn app_conditions(containers: &[Value]) -> Vec<Value> {
    let mut apps: std::collections::BTreeMap<String, Vec<String>> = Default::default();
    for c in containers {
        let status = text(&c["status"]);
        let problem = if status != "running" {
            if truthy(&c["finished"]) {
                continue;
            }
            STATUS
                .iter()
                .find(|(s, _)| *s == status)
                .map(|(_, label)| label.to_string())
                .unwrap_or_else(|| status.to_string())
        } else if text(&c["health"]) == "unhealthy" {
            "sem responder à verificação de saúde".to_string()
        } else {
            continue;
        };
        let name = text(&c["name"]);
        let project = text(&c["project"]);
        let app = if project == "avulso" || project.is_empty() { name } else { project };
        let entry = if name == app { problem } else { format!("{name} {problem}") };
        apps.entry(app.to_string()).or_default().push(entry);
    }
    apps.into_iter()
        .map(|(app, problems)| cond(format!("app:{app}"), "app", &app, format!("{app}: {}", problems.join(", "))))
        .collect()
}

pub fn service_conditions(routes: &[Value], broken_apps: &[String]) -> Vec<Value> {
    routes
        .iter()
        .filter(|r| !truthy(&r["ok"]) && !broken_apps.iter().any(|b| b == text(&r["name"])))
        .map(|r| {
            let (name, host) = (text(&r["name"]), text(&r["host"]));
            cond(format!("service:{name}"), "service", name, format!("{name} não responde em {host}"))
        })
        .collect()
}

pub fn disk_id(disk: &Value) -> String {
    match disk["serial"].as_str() {
        Some(s) if !s.is_empty() => s.to_string(),
        _ => text(&disk["name"]).to_string(),
    }
}

pub fn smart_reading(disk: &Value) -> Option<Value> {
    if text(&disk["state"]) != "ok" || disk["healthy"].is_null() {
        return None;
    }
    let mut out = Map::new();
    out.insert("healthy".into(), disk["healthy"].clone());
    for (key, _) in COUNTERS {
        if !disk[key].is_null() {
            out.insert(key.into(), disk[key].clone());
        }
    }
    Some(Value::Object(out))
}

/// (mudanças desde a última leitura em texto, se alguma é piora)
pub fn smart_changes(before: Option<&Value>, after: &Value) -> (Vec<String>, bool) {
    let mut changes = Vec::new();
    let mut worse = false;
    let after_healthy = truthy(&after["healthy"]);
    let before_healthy = before.map(|b| truthy(&b["healthy"]));
    if !after_healthy && before_healthy.map_or(true, |h| h) {
        changes.push(if before.is_some() { "o SMART passou a prever falha" } else { "o SMART prevê falha" }.to_string());
        worse = true;
    } else if after_healthy && before_healthy == Some(false) {
        changes.push("o SMART voltou a indicar disco saudável".to_string());
    }
    for (key, label) in COUNTERS {
        let old = before.and_then(|b| b[key].as_f64());
        let new = after[key].as_f64();
        if let (Some(old), Some(new)) = (old, new) {
            if new > old {
                changes.push(format!("{label} subiram de {} para {}", fmt_num(old), fmt_num(new)));
                worse = true;
            }
        }
    }
    (changes, worse)
}

/// Todos os discos deram leitura: nenhum em standby nem com erro. Lista vazia não conta.
pub fn smart_readable(disks: &[Value]) -> bool {
    !disks.is_empty() && !disks.iter().any(|d| matches!(d["state"].as_str(), Some("standby") | Some("error")))
}

/// log: mudanças, da mais nova para a mais antiga.
pub fn smart_conditions(disks: &[Value], log: &[Value], now: f64) -> Vec<Value> {
    let mut found = Vec::new();
    for disk in disks {
        let id = disk_id(disk);
        let worse = log.iter().find(|e| {
            text(&e["disk"]) == id && truthy(&e["worse"]) && now - num(&e["ts"]) < 24.0 * HOUR
        });
        let body = if disk["healthy"].as_bool() == Some(false) {
            format!("Disco {}: o SMART prevê falha. Faça backup e planeje a troca", text(&disk["name"]))
        } else if let Some(w) = worse {
            format!("Disco {}: {} nas últimas 24 horas", text(&disk["name"]), text(&w["text"]))
        } else {
            continue;
        };
        found.push(cond(format!("smart:{id}"), "smart", "", body));
    }
    found
}

pub fn is_quiet(quiet: &Value, now: f64) -> bool {
    if !truthy(&quiet["enabled"]) {
        return false;
    }
    let tz: Tz = text(&quiet["timezone"]).parse().unwrap_or(chrono_tz::UTC);
    let Some(instant) = Utc.timestamp_opt(now.floor() as i64, 0).single() else {
        return false;
    };
    let clock = instant.with_timezone(&tz).format("%H:%M").to_string();
    let (start, end) = (text(&quiet["start"]), text(&quiet["end"]));
    if start < end {
        start <= clock.as_str() && clock.as_str() < end
    } else {
        clock.as_str() >= start || clock.as_str() < end
    }
}

pub fn is_muted(muted: &Value, app: &str, now: f64) -> bool {
    if app.is_empty() {
        return false;
    }
    muted[app].as_f64().map_or(false, |until| until == 0.0 || until > now)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn strings(v: &Value) -> Vec<String> {
        v.as_array().unwrap().iter().map(|s| s.as_str().unwrap().to_string()).collect()
    }

    #[test]
    fn regras_batem_com_o_fixture_do_python() {
        let casos: Vec<Value> =
            serde_json::from_str(include_str!("../../tests/fixtures/alertas_regras_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            let e = &caso["entrada"];
            let got = match caso["funcao"].as_str().unwrap() {
                "host" => Value::Array(host_conditions(
                    &e["metrics"],
                    e["volumes"].as_array().unwrap(),
                    &e["limits"],
                )),
                "apps" => Value::Array(app_conditions(e["containers"].as_array().unwrap())),
                "servicos" => {
                    let broken = strings(&e["broken"]);
                    Value::Array(service_conditions(e["routes"].as_array().unwrap(), &broken))
                }
                "smart_conditions" => Value::Array(smart_conditions(
                    e["disks"].as_array().unwrap(),
                    e["log"].as_array().unwrap(),
                    e["now"].as_f64().unwrap(),
                )),
                "smart_reading" => smart_reading(&e["disk"]).unwrap_or(Value::Null),
                "smart_changes" => {
                    let before = if e["before"].is_null() { None } else { Some(&e["before"]) };
                    let (mudancas, piorou) = smart_changes(before, &e["after"]);
                    json!({"mudancas": mudancas, "piorou": piorou})
                }
                "is_quiet" => json!(is_quiet(&e["quiet"], e["now"].as_f64().unwrap())),
                "is_muted" => json!(is_muted(&e["muted"], e["app"].as_str().unwrap(), e["now"].as_f64().unwrap())),
                other => panic!("função desconhecida {other}"),
            };
            assert_eq!(got, caso["esperado"], "{nome}");
        }
    }
}
