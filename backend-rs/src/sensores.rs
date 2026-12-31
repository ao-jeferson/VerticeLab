//! Sensores do host e discos com uso, iguais a app/host_info.py e à parte de
//! app/host_disks.py que /api/system e /api/system/sensors leem. [R3]
//!
//! Uso e SMART rodam no container auxiliar e demoram: como no Python, ficam
//! guardados e renovam em segundo plano (Background), para a tela não esperar.

use crate::{alertas_host, alertas_laco, auxiliar_host, discos_host, metricas};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::sync::Mutex;

const USAGE_TTL: f64 = 300.0;
const SMART_TTL: f64 = 600.0;
const SMART_TESTING_TTL: f64 = 15.0;

fn text(path: &Path) -> String {
    std::fs::read_to_string(path).map(|s| s.trim().to_string()).unwrap_or_default()
}

/// Leitura em milésimos de grau. None para ausente, erro ou valor que sensor desligado devolve.
fn celsius(path: &Path) -> Option<f64> {
    let value: i64 = text(path).parse().ok()?;
    let value = value as f64 / 1000.0;
    if value > 0.0 && value < 150.0 {
        Some(alertas_host::round1(value))
    } else {
        None
    }
}

fn numero(nome: &str) -> i64 {
    nome.chars().filter(|c| c.is_ascii_digit()).collect::<String>().parse().unwrap_or(0)
}

fn entradas(dir: &Path, prefixo: &str) -> Vec<PathBuf> {
    let mut out: Vec<PathBuf> = std::fs::read_dir(dir)
        .map(|rd| {
            rd.filter_map(|e| e.ok())
                .map(|e| e.path())
                .filter(|p| p.file_name().and_then(|n| n.to_str()).map_or(false, |n| n.starts_with(prefixo)))
                .collect()
        })
        .unwrap_or_default();
    out.sort();
    out
}

fn kind_do_driver(driver: &str) -> &'static str {
    match driver {
        "coretemp" | "k10temp" | "zenpower" | "cpu_thermal" => "cpu",
        "drivetemp" | "nvme" => "disk",
        "jc42" | "spd5118" => "memory",
        "amdgpu" | "radeon" | "nouveau" | "i915" | "xe" => "gpu",
        _ => "other",
    }
}

/// (nome no sistema, modelo) do disco a que o sensor pertence.
fn device_name(hwmon: &Path, driver: &str) -> (String, String) {
    let device = hwmon.join("device");
    let name = if driver == "drivetemp" {
        entradas(&device.join("block"), "")
            .first()
            .and_then(|p| p.file_name().and_then(|n| n.to_str()).map(str::to_string))
            .unwrap_or_default()
    } else {
        std::fs::canonicalize(&device)
            .ok()
            .and_then(|p| p.file_name().and_then(|n| n.to_str()).map(str::to_string))
            .unwrap_or_default()
    };
    (name, text(&device.join("model")))
}

fn hwmon(sys: &Path) -> Vec<Value> {
    let mut sensors = Vec::new();
    for dir in entradas(&sys.join("class/hwmon"), "hwmon") {
        let driver = text(&dir.join("name"));
        let kind = kind_do_driver(&driver);
        let (device, model) = if kind == "disk" { device_name(&dir, &driver) } else { (String::new(), String::new()) };
        let mut inputs: Vec<PathBuf> = entradas(&dir, "temp")
            .into_iter()
            .filter(|p| p.to_string_lossy().ends_with("_input"))
            .collect();
        inputs.sort_by_key(|p| numero(p.file_name().and_then(|n| n.to_str()).unwrap_or("")));
        for path in inputs {
            let Some(temp) = celsius(&path) else { continue };
            let nome = path.file_name().and_then(|n| n.to_str()).unwrap_or("").trim_end_matches("_input").to_string();
            let label = text(&dir.join(format!("{nome}_label")));
            sensors.push(json!({
                "kind": kind,
                "source": if model.is_empty() { driver.clone() } else { model.clone() },
                "device": device,
                "label": if label.is_empty() { nome.clone() } else { label },
                "temp_c": temp,
                "max_c": celsius(&dir.join(format!("{nome}_max"))),
                "crit_c": celsius(&dir.join(format!("{nome}_crit"))),
            }));
        }
    }
    sensors
}

fn thermal_zones(sys: &Path) -> Vec<Value> {
    let mut sensors = Vec::new();
    for zone in entradas(&sys.join("class/thermal"), "thermal_zone") {
        // Zona que também aparece em hwmon já foi lida lá.
        if !entradas(&zone, "hwmon").is_empty() {
            continue;
        }
        let name = text(&zone.join("type"));
        if let Some(temp) = celsius(&zone.join("temp")) {
            let lower = name.to_lowercase();
            let kind = if ["x86_pkg_temp", "cpu", "soc", "package"].iter().any(|p| lower.contains(p)) {
                "cpu"
            } else {
                "other"
            };
            sensors.push(json!({
                "kind": kind, "source": name, "device": "", "label": name,
                "temp_c": temp, "max_c": null, "crit_c": null,
            }));
        }
    }
    sensors
}

/// Todos os sensores. Só sob demanda: ler o de um HD pode adiar o repouso do disco.
pub fn all_sensors(sys: &Path) -> Vec<Value> {
    let mut out = hwmon(sys);
    out.extend(thermal_zones(sys));
    out
}

/// Ventoinhas em RPM, lidas do hwmon. Lista vazia se o host não expõe nenhuma.
pub fn fans(sys: &Path) -> Vec<Value> {
    let mut out = Vec::new();
    for dir in entradas(&sys.join("class/hwmon"), "hwmon") {
        let driver = text(&dir.join("name"));
        let mut inputs: Vec<PathBuf> = entradas(&dir, "fan")
            .into_iter()
            .filter(|p| p.to_string_lossy().ends_with("_input"))
            .collect();
        inputs.sort_by_key(|p| numero(p.file_name().and_then(|n| n.to_str()).unwrap_or("")));
        for path in inputs {
            let Ok(rpm) = text(&path).parse::<i64>() else { continue };
            let nome = path.file_name().and_then(|n| n.to_str()).unwrap_or("").trim_end_matches("_input").to_string();
            let label = text(&dir.join(format!("{nome}_label")));
            out.push(json!({
                "label": if !label.is_empty() { label } else if !driver.is_empty() { driver.clone() } else { nome },
                "rpm": rpm,
            }));
        }
    }
    out
}

// ---------- leitura em segundo plano (host_disks.Background) ----------

struct Background {
    value: Option<Value>,
    error: String,
    read_at: f64,
    running: bool,
    expired: bool,
}

impl Background {
    const fn new() -> Self {
        Background { value: None, error: String::new(), read_at: 0.0, running: false, expired: false }
    }
}

static USAGE: Mutex<Background> = Mutex::new(Background::new());
static SMART: Mutex<Background> = Mutex::new(Background::new());

fn host_proc() -> PathBuf {
    PathBuf::from(std::env::var("HOST_PROC").unwrap_or_else(|_| "/proc".into()))
}

fn mountinfo() -> String {
    std::fs::read_to_string(host_proc().join("1/mountinfo")).unwrap_or_default()
}

/// Devolve (valor guardado, erro, carregando) e renova em segundo plano se venceu.
fn background_get(
    cache: &'static Mutex<Background>,
    ttl: fn(&Option<Value>) -> f64,
    refresh: fn() -> std::pin::Pin<Box<dyn std::future::Future<Output = Result<Value, String>> + Send>>,
) -> (Option<Value>, String, bool) {
    let mut guard = cache.lock().unwrap_or_else(|p| p.into_inner());
    let vencido = guard.expired || metricas::agora() - guard.read_at > ttl(&guard.value);
    if !guard.running && vencido {
        guard.expired = false;
        guard.running = true;
        tokio::spawn(async move {
            let resultado = refresh().await;
            let mut guard = cache.lock().unwrap_or_else(|p| p.into_inner());
            match resultado {
                Ok(value) => {
                    guard.value = Some(value);
                    guard.error = String::new();
                }
                Err(_) => {
                    guard.error = "O container auxiliar não conseguiu ler os discos.".into();
                }
            }
            guard.read_at = metricas::agora();
            guard.running = false;
        });
    }
    let loading = guard.value.is_none() && guard.error.is_empty();
    (guard.value.clone(), guard.error.clone(), loading)
}

fn usage_refresh() -> std::pin::Pin<Box<dyn std::future::Future<Output = Result<Value, String>> + Send>> {
    Box::pin(async {
        let volumes = discos_host::host_volumes(&mountinfo(), Path::new("/sys"));
        let montagens: Vec<String> = volumes
            .iter()
            .filter_map(|v| v["mount"].as_str().map(str::to_string))
            .collect();
        if montagens.is_empty() {
            return Ok(json!({}));
        }
        let docker = crate::docker::connect()?;
        auxiliar_host::le_uso(&docker, &montagens).await
    })
}

fn smart_refresh() -> std::pin::Pin<Box<dyn std::future::Future<Output = Result<Value, String>> + Send>> {
    Box::pin(async {
        let docker = crate::docker::connect()?;
        let discos = discos_host::physical_disks(Path::new("/sys"));
        let lidos = futures_util::future::join_all(
            discos.iter().map(|disco| auxiliar_host::le_disco_smart(&docker, disco)),
        )
        .await;
        Ok(Value::Array(lidos))
    })
}

fn smart_ttl(value: &Option<Value>) -> f64 {
    let testing = value
        .as_ref()
        .and_then(Value::as_array)
        .map_or(false, |discos| {
            discos.iter().any(|d| d["test"]["running"].as_bool().unwrap_or(false))
        });
    if testing {
        SMART_TESTING_TTL
    } else {
        SMART_TTL
    }
}

/// Discos com seus volumes. O disco do sistema vem primeiro.
pub fn storage() -> Value {
    let (usage, error, loading) = background_get(&USAGE, |_| USAGE_TTL, usage_refresh);
    let mountinfo = mountinfo();
    let sys = Path::new("/sys");
    alertas_host::montar(
        &usage.unwrap_or_else(|| json!({})),
        &discos_host::host_volumes(&mountinfo, sys),
        &alertas_laco::unioes_mergerfs(&mountinfo),
        &discos_host::physical_disks(sys),
        &error,
        loading,
    )
}

/// Temperatura do SMART para os discos que o kernel não expõe como sensor.
pub fn smart_sensors(known: &[Value]) -> Vec<Value> {
    let devices: Vec<&str> = known
        .iter()
        .filter(|s| s["kind"] == "disk")
        .filter_map(|s| s["device"].as_str())
        .filter(|d| !d.is_empty())
        .collect();
    let (smart, _, _) = background_get(&SMART, smart_ttl, smart_refresh);
    smart
        .as_ref()
        .and_then(Value::as_array)
        .map(|discos| {
            discos
                .iter()
                .filter(|d| {
                    d["temp_c"].as_f64().map_or(false, |t| t != 0.0)
                        && !devices.iter().any(|k| d["name"].as_str().unwrap_or("").starts_with(k))
                })
                .map(|d| {
                    json!({
                        "kind": "disk", "source": d["model"], "device": d["name"], "label": "SMART",
                        "temp_c": d["temp_c"], "max_c": null, "crit_c": null,
                    })
                })
                .collect()
        })
        .unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sensores_e_ventoinhas_de_um_sys_falso() {
        let sys = std::env::temp_dir().join(format!("vl-sensores-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&sys);
        let hw = sys.join("class/hwmon/hwmon0");
        std::fs::create_dir_all(&hw).unwrap();
        std::fs::write(hw.join("name"), "coretemp").unwrap();
        std::fs::write(hw.join("temp1_input"), "45000").unwrap();
        std::fs::write(hw.join("temp1_label"), "Package id 0").unwrap();
        std::fs::write(hw.join("temp1_max"), "80000").unwrap();
        std::fs::write(hw.join("fan1_input"), "1200").unwrap();
        let zone = sys.join("class/thermal/thermal_zone0");
        std::fs::create_dir_all(&zone).unwrap();
        std::fs::write(zone.join("type"), "acpitz").unwrap();
        std::fs::write(zone.join("temp"), "30000").unwrap();
        let sensores = all_sensors(&sys);
        assert_eq!(sensores.len(), 2);
        assert_eq!(sensores[0]["kind"], json!("cpu"));
        assert_eq!(sensores[0]["temp_c"], json!(45.0));
        assert_eq!(sensores[0]["max_c"], json!(80.0));
        assert_eq!(sensores[1]["kind"], json!("other"));
        assert_eq!(fans(&sys), vec![json!({"label": "coretemp", "rpm": 1200})]);
        let _ = std::fs::remove_dir_all(&sys);
    }
}
