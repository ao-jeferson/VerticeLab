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

const GIB: f64 = 1024.0 * 1024.0 * 1024.0;

/// Igual a host_disks._amounts: soma [total, usado, livre] e dá GB e percentual sobre o que dá para usar.
pub fn amounts(sizes: &[[i64; 3]]) -> Value {
    if sizes.is_empty() {
        return json!({"used_gb": null, "total_gb": null, "percent": null});
    }
    let total: i64 = sizes.iter().map(|s| s[0]).sum();
    let used: i64 = sizes.iter().map(|s| s[1]).sum();
    let avail: i64 = sizes.iter().map(|s| s[2]).sum();
    let usable = used + avail;
    let percent = if usable != 0 { json!(round1(100.0 * used as f64 / usable as f64)) } else { Value::Null };
    json!({
        "used_gb": round1(used as f64 / GIB),
        "total_gb": round1(total as f64 / GIB),
        "percent": percent,
    })
}

fn texto(v: &Value, k: &str) -> String {
    v[k].as_str().unwrap_or("").to_string()
}

fn usado(usage: &Value, mount: &str) -> Option<[i64; 3]> {
    let a = usage.get(mount)?.as_array()?;
    Some([a[0].as_i64()?, a[1].as_i64()?, a[2].as_i64()?])
}

/// Igual a host_disks.montar: discos com volumes, uniões mergerfs e pools ZFS, o disco do sistema primeiro.
pub fn montar(usage: &Value, volumes: &[Value], unions: &[Value], disks: &[Value], error: &str, loading: bool) -> Value {
    let mut branch_of: std::collections::HashMap<String, String> = Default::default();
    let mut union_units: Vec<Value> = Vec::new();
    for union in unions {
        let fonte = texto(union, "source");
        let partes: Vec<&str> = fonte.split(':').collect();
        let ramos: Vec<&Value> = volumes.iter().filter(|v| partes.contains(&texto(v, "mount").as_str())).collect();
        if ramos.is_empty() {
            continue;
        }
        let mount_uniao = texto(union, "mount");
        for v in &ramos {
            branch_of.insert(texto(v, "mount"), mount_uniao.clone());
        }
        let sizes: Vec<[i64; 3]> = ramos.iter().filter_map(|v| usado(usage, &texto(v, "mount"))).collect();
        let mut discos_da_uniao: Vec<String> = ramos
            .iter()
            .flat_map(|v| v["disks"].as_array().cloned().unwrap_or_default())
            .filter_map(|d| d.as_str().map(String::from))
            .collect();
        discos_da_uniao.sort();
        discos_da_uniao.dedup();
        let mut volume = json!({
            "mount": mount_uniao,
            "source": fonte,
            "fs": "mergerfs",
            "disks": discos_da_uniao,
            "read_only": union["read_only"].as_bool().unwrap_or(false),
        });
        merge(&mut volume, amounts(&sizes));
        let mut unidade = json!({
            "device": mount_uniao,
            "model": "",
            "type": "União mergerfs",
            "size_gb": volume["total_gb"],
            "mount": mount_uniao,
        });
        merge(&mut unidade, amounts(&sizes));
        unidade["volumes"] = json!([volume]);
        union_units.push(unidade);
    }

    let mut out: Vec<Value> = Vec::new();
    for disco in disks {
        let nome = texto(disco, "device");
        let mut own: Vec<&Value> = volumes.iter().filter(|v| v["disks"].as_array().map_or(false, |d| d.iter().any(|x| x.as_str() == Some(nome.as_str())))).collect();
        own.sort_by_key(|v| texto(v, "mount"));
        if !own.is_empty() && own.iter().all(|v| branch_of.contains_key(&texto(v, "mount"))) {
            continue;
        }
        let mut item = disco.clone();
        let montagem = own.first().map(|v| texto(v, "mount")).unwrap_or_else(|| nome.clone());
        item["mount"] = json!(montagem);
        let sizes: Vec<[i64; 3]> = own.iter().filter_map(|v| usado(usage, &texto(v, "mount"))).collect();
        merge(&mut item, amounts(&sizes));
        item["volumes"] = Value::Array(
            own.iter()
                .map(|v| {
                    let mut x = (*v).clone();
                    let sz: Vec<[i64; 3]> = usado(usage, &texto(v, "mount")).into_iter().collect();
                    merge(&mut x, amounts(&sz));
                    x
                })
                .collect(),
        );
        out.push(item);
    }

    // ZFS: cada pool entra como uma unidade, com a soma dos seus volumes.
    let mut pools: std::collections::BTreeMap<String, Vec<&Value>> = Default::default();
    for v in volumes {
        if v["fs"].as_str() == Some("zfs") {
            let pool = texto(v, "source").split('/').next().unwrap_or("").to_string();
            pools.entry(pool).or_default().push(v);
        }
    }
    for (pool, own) in pools {
        let sizes: Vec<[i64; 3]> = own.iter().filter_map(|v| usado(usage, &texto(v, "mount"))).collect();
        let used: i64 = sizes.iter().map(|s| s[1]).sum();
        let avail: i64 = sizes.iter().map(|s| s[2]).max().unwrap_or(0);
        let amt = if sizes.is_empty() { amounts(&[]) } else { amounts(&[[used + avail, used, avail]]) };
        let mut item = json!({"device": pool, "model": "", "type": "Pool ZFS", "size_gb": amt["total_gb"], "mount": pool, "volumes": []});
        merge(&mut item, amt);
        out.push(item);
    }
    out.extend(union_units);
    // Estável como o sort do Python: "/" primeiro, o resto na ordem em que apareceu.
    out.sort_by_key(|d| texto(d, "mount") != "/");
    json!({"disks": out, "error": error, "loading": loading})
}

fn merge(dst: &mut Value, src: Value) {
    if let (Some(d), Some(s)) = (dst.as_object_mut(), src.as_object()) {
        for (k, v) in s {
            d.insert(k.clone(), v.clone());
        }
    }
}

/// Igual a host_disks.writable_volumes_de: volumes com ocupação conhecida que não são somente leitura.
pub fn gravaveis(disks: &[Value]) -> Vec<Value> {
    let mut out = Vec::new();
    for disco in disks {
        let volumes: Vec<Value> = match disco["volumes"].as_array() {
            Some(v) if !v.is_empty() => v.clone(),
            _ => {
                let mut x = disco.clone();
                x["read_only"] = json!(false);
                vec![x]
            }
        };
        for v in volumes {
            if !v["read_only"].as_bool().unwrap_or(false) && !v["percent"].is_null() {
                out.push(json!({"device": disco["device"], "mount": v["mount"], "percent": v["percent"]}));
            }
        }
    }
    out
}

fn verdadeiro(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64().map_or(false, |x| x != 0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

/// Igual ao `d.get(k, default)` do Python: a chave ausente vale o default; presente vale o valor, mesmo nulo.
fn campo(v: &Value, k: &str, default: Value) -> Value {
    v.get(k).cloned().unwrap_or(default)
}

fn ou_vazio(v: &Value) -> Value {
    if verdadeiro(v) { v.clone() } else { json!({}) }
}

fn mensagens(data: &Value) -> String {
    data["smartctl"]["messages"]
        .as_array()
        .map(|a| a.iter().map(|m| m["string"].as_str().unwrap_or("").to_string()).collect::<Vec<_>>().join(" "))
        .unwrap_or_default()
}

fn self_test(data: &Value) -> Value {
    let ata = ou_vazio(&data["ata_smart_data"]);
    let status = ou_vazio(&ata["self_test"]["status"]);
    let ata_last = data["ata_smart_self_test_log"]["standard"]["table"].as_array().and_then(|a| a.first()).cloned();
    let nvme = data.get("nvme_self_test_log").cloned().filter(|v| !v.is_null());
    let nvme_last = nvme.as_ref().and_then(|n| n["table"].as_array()).and_then(|a| a.first()).cloned();
    let mut test = json!({"available": false, "running": false, "progress": null, "last": null});
    if verdadeiro(&ata) {
        test["available"] = json!(verdadeiro(&ata["capabilities"]["self_tests_supported"]));
        let valor = status["value"].as_i64().unwrap_or(0);
        let rodando = (valor >> 4) == 15;
        test["running"] = json!(rodando);
        if rodando {
            let restante = campo(&status, "remaining_percent", json!(100)).as_i64().unwrap_or(100);
            test["progress"] = json!(100 - restante);
        }
        if let Some(last) = ata_last.filter(verdadeiro) {
            let resultado = ou_vazio(&last["status"]);
            test["last"] = json!({
                "passed": resultado["passed"].clone(),
                "detail": campo(&resultado, "string", json!("")),
                "hours": last["lifetime_hours"].clone(),
            });
        }
    } else if nvme.is_some() || data.get("nvme_optional_admin_commands").is_some() {
        let comandos = ou_vazio(&data["nvme_optional_admin_commands"]);
        test["available"] = json!(verdadeiro(&campo(&comandos, "self_test", json!(nvme.is_some()))));
        let operacao = ou_vazio(&nvme.clone().unwrap_or(Value::Null)["current_self_test_operation"]);
        let rodando = verdadeiro(&operacao["value"]);
        test["running"] = json!(rodando);
        if rodando {
            test["progress"] = nvme.clone().unwrap_or(Value::Null)["current_self_test_completion_percent"].clone();
        }
        if let Some(last) = nvme_last.filter(verdadeiro) {
            let resultado = ou_vazio(&last["self_test_result"]);
            test["last"] = json!({
                "passed": resultado["value"].as_i64() == Some(0),
                "detail": campo(&resultado, "string", json!("")),
                "hours": last["power_on_hours"].clone(),
            });
        }
    }
    test
}

/// Igual a host_disks.parse_smart: estado, saúde, temperatura, contadores e o teste.
pub fn parse_smart(codigo: i64, data: &Value) -> Value {
    const STANDBY_CODE: i64 = 3;
    if codigo == STANDBY_CODE {
        return json!({"state": "standby"});
    }
    let health = ou_vazio(&data["nvme_smart_health_information_log"]);
    let sup = &data["smart_support"];
    let padrao = verdadeiro(&health) || verdadeiro(&data["smart_status"]);
    let disponivel = if sup.get("available").is_some() {
        verdadeiro(&sup["available"])
    } else {
        padrao
    };
    if !disponivel {
        let msgs = mensagens(data);
        let falhou = (codigo & 3) != 0 && !(msgs.contains("USB bridge") || msgs.contains("Unable to detect device type"));
        return json!({"state": if falhou { "error" } else { "unsupported" }});
    }
    let mut raw: std::collections::HashMap<i64, Value> = Default::default();
    if let Some(tabela) = data["ata_smart_attributes"]["table"].as_array() {
        for a in tabela {
            if let Some(id) = a["id"].as_i64() {
                raw.insert(id, a["raw"]["value"].clone());
            }
        }
    }
    let r = |id: i64| raw.get(&id).cloned().unwrap_or(Value::Null);
    let modelo = [&data["model_name"], &data["scsi_model_name"]]
        .iter()
        .find_map(|v| v.as_str().filter(|s| !s.is_empty()).map(String::from))
        .unwrap_or_default();
    json!({
        "state": "ok",
        "model": modelo,
        "serial": data["serial_number"].clone(),
        "firmware": data["firmware_version"].clone(),
        "healthy": data["smart_status"]["passed"].clone(),
        "temp_c": data["temperature"]["current"].clone(),
        "power_on_hours": data["power_on_time"]["hours"].clone(),
        "power_cycles": data["power_cycle_count"].clone(),
        "reallocated": r(5),
        "pending": r(197),
        "uncorrectable": r(198),
        "media_errors": health["media_errors"].clone(),
        "wear_percent": health["percentage_used"].clone(),
        "test": self_test(data),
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

#[cfg(test)]
mod smart_tests {
    use super::*;

    #[test]
    fn resumo_do_smart_bate_com_o_fixture_do_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/smart_host_casos.json")).unwrap();
        for caso in casos {
            let got = parse_smart(caso["codigo"].as_i64().unwrap(), &caso["dados"]);
            assert_eq!(got, caso["esperado"], "{}", caso["nome"]);
        }
    }
}

#[cfg(test)]
mod volumes_tests {
    use super::*;

    fn resumo(saida: &Value) -> Value {
        let discos: Vec<Value> = saida["disks"]
            .as_array()
            .unwrap()
            .iter()
            .map(|d| {
                let vols: Vec<Value> = d["volumes"]
                    .as_array()
                    .unwrap()
                    .iter()
                    .map(|v| json!({"mount": v["mount"], "percent": v["percent"], "read_only": v["read_only"]}))
                    .collect();
                json!({"device": d["device"], "mount": d["mount"], "percent": d["percent"],
                       "used_gb": d["used_gb"], "total_gb": d["total_gb"], "volumes": vols})
            })
            .collect();
        json!({"discos": discos, "graviaveis": gravaveis(saida["disks"].as_array().unwrap()),
               "erro": saida["error"], "carregando": saida["loading"]})
    }

    #[test]
    fn montagem_e_gravaveis_batem_com_o_fixture_do_python() {
        let casos: Vec<Value> =
            serde_json::from_str(include_str!("../../tests/fixtures/volumes_host_casos.json")).unwrap();
        for caso in casos {
            let saida = montar(
                &caso["usage"],
                caso["volumes"].as_array().unwrap(),
                caso["unions"].as_array().unwrap(),
                caso["discos"].as_array().unwrap(),
                caso["erro"].as_str().unwrap(),
                caso["carregando"].as_bool().unwrap(),
            );
            assert_eq!(resumo(&saida), caso["esperado"], "{}", caso["nome"]);
        }
    }
}

#[cfg(test)]
mod ao_vivo_tests {
    //! Lê /proc/meminfo e /sys desta máquina. No CI, roda com `--ignored` e escreve em COMPARA_HOST para o job
    //! comparar com tests/comparar_host_ao_vivo.py.
    use super::*;

    #[test]
    #[ignore]
    fn metricas_do_host_ao_vivo() {
        // Mesmo instantâneo que o Python: o CI copia /proc/meminfo uma vez e passa o caminho em MEMINFO.
        let caminho = std::env::var("MEMINFO").unwrap_or_else(|_| "/proc/meminfo".to_string());
        let meminfo = std::fs::read_to_string(caminho).unwrap();
        let m = metrics(&meminfo, Path::new("/sys"));
        if let Ok(caminho) = std::env::var("COMPARA_HOST") {
            std::fs::write(caminho, m.to_string()).unwrap();
        }
    }
}
