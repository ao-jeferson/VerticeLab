//! Sensores de CPU, temperatura e memória do host, iguais a app/host_info.py e app/main.py::_read_memory.
//! Lê o mesmo tests/fixtures/sensores_host_casos.json que tests/test_sensores_host_parity.py.
#![allow(dead_code)]

use serde_json::{json, Value};
use std::{fs, path::Path};

const CPU_DRIVERS: [&str; 4] = ["coretemp", "k10temp", "zenpower", "cpu_thermal"];

#[derive(Clone, Debug, PartialEq)]
pub struct Sensor {
    pub kind: String,
    pub label: String,
    pub temp_c: f64,
}

/// Python round(x, 1): o valor já formatado com uma casa, que trata empates como o Python.
pub fn round1(v: f64) -> f64 {
    format!("{v:.1}").parse().unwrap_or(v)
}

fn text(path: &Path) -> String {
    fs::read_to_string(path).map(|s| s.trim().to_string()).unwrap_or_default()
}

/// Milésimos de grau: None para ausente, erro ou valor fora de 0 a 150.
fn celsius(path: &Path) -> Option<f64> {
    let n: i64 = text(path).parse().ok()?;
    let v = n as f64 / 1000.0;
    if v > 0.0 && v < 150.0 {
        Some(round1(v))
    } else {
        None
    }
}

fn numero(s: &str) -> i64 {
    let digitos: String = s.chars().filter(|c| c.is_ascii_digit()).collect();
    digitos.parse().unwrap_or(0)
}

/// Entradas de uma pasta que começam com `prefixo` e terminam com `sufixo`, pela ordem do nome.
fn entradas(dir: &Path, prefixo: &str) -> Vec<std::path::PathBuf> {
    let mut out: Vec<_> = fs::read_dir(dir)
        .map(|rd| rd.filter_map(|e| e.ok()).map(|e| e.path()).filter(|p| {
            p.file_name().and_then(|n| n.to_str()).map_or(false, |n| n.starts_with(prefixo))
        }).collect())
        .unwrap_or_default();
    out.sort();
    out
}

fn cpu_hwmon(sys: &Path) -> Vec<Sensor> {
    let mut found = Vec::new();
    for hwmon in entradas(&sys.join("class/hwmon"), "hwmon") {
        let driver = text(&hwmon.join("name"));
        if !CPU_DRIVERS.contains(&driver.as_str()) {
            continue;
        }
        let mut inputs: Vec<_> = entradas(&hwmon, "temp")
            .into_iter()
            .filter(|p| p.to_string_lossy().ends_with("_input"))
            .collect();
        inputs.sort_by_key(|p| numero(p.file_name().and_then(|n| n.to_str()).unwrap_or("")));
        for path in inputs {
            let Some(temp) = celsius(&path) else { continue };
            let nome = path.file_name().and_then(|n| n.to_str()).unwrap_or("").trim_end_matches("_input").to_string();
            let rotulo = text(&hwmon.join(format!("{nome}_label")));
            found.push(Sensor {
                kind: "cpu".into(),
                label: if rotulo.is_empty() { nome } else { rotulo },
                temp_c: temp,
            });
        }
    }
    found
}

fn cpu_zone_re(name: &str) -> bool {
    let n = name.to_lowercase();
    ["x86_pkg_temp", "cpu", "soc", "package"].iter().any(|p| n.contains(p))
}

fn thermal(sys: &Path) -> Vec<Sensor> {
    let mut found = Vec::new();
    for zone in entradas(&sys.join("class/thermal"), "thermal_zone") {
        if entradas(&zone, "hwmon").iter().next().is_some() {
            continue;
        }
        let name = text(&zone.join("type"));
        if let Some(temp) = celsius(&zone.join("temp")) {
            let kind = if cpu_zone_re(&name) { "cpu" } else { "other" };
            found.push(Sensor { kind: kind.into(), label: name, temp_c: temp });
        }
    }
    found
}

/// Sensores de CPU: os do hwmon; sem eles, as zonas térmicas da CPU.
pub fn cpu_sensors(sys: &Path) -> Vec<Sensor> {
    let hw = cpu_hwmon(sys);
    if !hw.is_empty() {
        return hw;
    }
    thermal(sys).into_iter().filter(|s| s.kind == "cpu").collect()
}

/// Temperatura do pacote; sem ela, o núcleo mais quente. None sem sensor de CPU.
pub fn cpu_temperature(sensors: &[Sensor]) -> Option<f64> {
    let pacote: Vec<f64> = sensors
        .iter()
        .filter(|s| {
            let l = s.label.to_lowercase();
            l.contains("package") || l.contains("tctl") || l.contains("tdie")
        })
        .map(|s| s.temp_c)
        .collect();
    let pool = if pacote.is_empty() { sensors.iter().map(|s| s.temp_c).collect() } else { pacote };
    pool.into_iter().fold(None, |m, t| Some(m.map_or(t, |x: f64| x.max(t))))
}

/// (em uso, total) em KB, do conteúdo de /proc/meminfo.
pub fn memory_kb(meminfo: &str) -> (i64, i64) {
    let (mut total, mut available) = (0i64, 0i64);
    for line in meminfo.lines() {
        if line.starts_with("MemTotal:") {
            total = line.split_whitespace().nth(1).and_then(|v| v.parse().ok()).unwrap_or(0);
        } else if line.starts_with("MemAvailable:") {
            available = line.split_whitespace().nth(1).and_then(|v| v.parse().ok()).unwrap_or(0);
        }
    }
    (total - available, total)
}

/// Métricas do alerta de host: memória em GB (uma casa), temperatura de CPU.
pub fn metrics(meminfo: &str, sys: &Path) -> Value {
    let (used, total) = memory_kb(meminfo);
    let temp = cpu_temperature(&cpu_sensors(sys));
    json!({
        "mem_used_gb": round1(used as f64 / 1024.0 / 1024.0),
        "mem_total_gb": round1(total as f64 / 1024.0 / 1024.0),
        "temp_c": temp.map(round1),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn monta(raiz: &Path, caso: &Value) {
        let sys = raiz.join("sys/class");
        for h in caso["hwmon"].as_array().unwrap() {
            let d = sys.join("hwmon").join(h["nome"].as_str().unwrap());
            fs::create_dir_all(&d).unwrap();
            fs::write(d.join("name"), format!("{}\n", h["driver"].as_str().unwrap())).unwrap();
            for (arq, v) in h["entradas"].as_object().unwrap() {
                fs::write(d.join(arq), format!("{}\n", v.as_str().unwrap())).unwrap();
            }
        }
        for z in caso["thermal"].as_array().unwrap() {
            let d = sys.join("thermal").join(z["nome"].as_str().unwrap());
            fs::create_dir_all(&d).unwrap();
            fs::write(d.join("type"), format!("{}\n", z["tipo"].as_str().unwrap())).unwrap();
            fs::write(d.join("temp"), format!("{}\n", z["temp"].as_str().unwrap())).unwrap();
            if z.get("com_hwmon").and_then(|v| v.as_bool()).unwrap_or(false) {
                fs::create_dir_all(d.join("hwmon0")).unwrap();
            }
        }
    }

    #[test]
    fn sensores_temperatura_e_memoria_batem_com_o_fixture_do_python() {
        let casos: Vec<Value> =
            serde_json::from_str(include_str!("../../tests/fixtures/sensores_host_casos.json")).unwrap();
        for (i, caso) in casos.iter().enumerate() {
            let nome = caso["nome"].as_str().unwrap();
            let raiz = std::env::temp_dir().join(format!("verticelab-sensores-{}-{i}", std::process::id()));
            fs::create_dir_all(&raiz).unwrap();
            monta(&raiz, caso);
            let sys = raiz.join("sys");
            let sensores = cpu_sensors(&sys);
            let esperado = &caso["esperado"];
            let got: Vec<Value> = sensores
                .iter()
                .map(|s| json!({"label": s.label, "temp_c": s.temp_c, "kind": s.kind}))
                .collect();
            assert_eq!(Value::Array(got), esperado["sensores"], "{nome}: sensores");
            assert_eq!(json!(cpu_temperature(&sensores).map(round1)), esperado["temp_c"], "{nome}: temperatura");
            let m = metrics(caso["meminfo"].as_str().unwrap(), &sys);
            assert_eq!(m["mem_used_gb"], esperado["mem_used_gb"], "{nome}: memória em uso");
            assert_eq!(m["mem_total_gb"], esperado["mem_total_gb"], "{nome}: memória total");
            fs::remove_dir_all(&raiz).ok();
        }
    }
}
