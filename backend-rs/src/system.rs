//! Métricas do host lidas de /proc (montado em HOST_PROC) e sysfs.

use serde::Serialize;
use std::{collections::HashMap, fs, path::PathBuf};

#[derive(Serialize, Clone, Default)]
pub struct NetIface {
    pub name: String,
    pub rx_bytes: u64,
    pub tx_bytes: u64,
    pub rx_bps: f64,
    pub tx_bps: f64,
}

#[derive(Serialize, Clone, Default)]
pub struct SystemSnapshot {
    pub cpu_percent: f64,
    pub cpu_cores: usize,
    pub cpu_temp_c: Option<f64>,
    pub mem_total_gb: f64,
    pub mem_used_gb: f64,
    pub mem_percent: f64,
    pub uptime_s: f64,
    pub net: Vec<NetIface>,
}

/// Guarda a amostra anterior para calcular CPU e taxas de rede entre duas leituras.
#[derive(Default)]
pub struct Sampler {
    proc_dir: PathBuf,
    prev_cpu: Option<(u64, u64)>,
    prev_net: Option<(std::time::Instant, HashMap<String, (u64, u64)>)>,
}

impl Sampler {
    pub fn new() -> Self {
        Self {
            proc_dir: PathBuf::from(std::env::var("HOST_PROC").unwrap_or_else(|_| "/proc".into())),
            ..Default::default()
        }
    }

    pub fn sample(&mut self) -> SystemSnapshot {
        let (cpu_percent, cores) = self.cpu();
        let (mem_total_gb, mem_used_gb, mem_percent) = self.memory();
        SystemSnapshot {
            cpu_percent,
            cpu_cores: cores,
            cpu_temp_c: cpu_temp(),
            mem_total_gb,
            mem_used_gb,
            mem_percent,
            uptime_s: self.uptime(),
            net: self.net(),
        }
    }

    /// Percentual de uso desde a leitura anterior (primeira leitura retorna 0).
    fn cpu(&mut self) -> (f64, usize) {
        let cores = fs::read_to_string(self.proc_dir.join("cpuinfo"))
            .map(|s| s.lines().filter(|l| l.starts_with("processor")).count())
            .unwrap_or(1)
            .max(1);
        let Ok(raw) = fs::read_to_string(self.proc_dir.join("stat")) else {
            return (0.0, cores);
        };
        let Some(line) = raw.lines().find(|l| l.starts_with("cpu ")) else {
            return (0.0, cores);
        };
        let vals: Vec<u64> = line.split_whitespace().skip(1).filter_map(|v| v.parse().ok()).collect();
        if vals.len() < 5 {
            return (0.0, cores);
        }
        let total: u64 = vals.iter().sum();
        let idle = vals[3] + vals[4];
        let percent = match self.prev_cpu {
            Some((pt, pi)) if total > pt => {
                let dt = (total - pt) as f64;
                let di = idle.saturating_sub(pi) as f64;
                ((dt - di) / dt * 100.0).clamp(0.0, 100.0)
            }
            _ => 0.0,
        };
        self.prev_cpu = Some((total, idle));
        (round1(percent), cores)
    }

    fn memory(&self) -> (f64, f64, f64) {
        let raw = fs::read_to_string(self.proc_dir.join("meminfo")).unwrap_or_default();
        let field = |key: &str| -> u64 {
            raw.lines()
                .find(|l| l.starts_with(key))
                .and_then(|l| l.split_whitespace().nth(1))
                .and_then(|v| v.parse().ok())
                .unwrap_or(0)
        };
        let total = field("MemTotal:");
        let avail = field("MemAvailable:");
        let used = total.saturating_sub(avail);
        let gb = |kb: u64| round2(kb as f64 / 1024.0 / 1024.0);
        let pct = if total > 0 { round1(used as f64 / total as f64 * 100.0) } else { 0.0 };
        (gb(total), gb(used), pct)
    }

    fn uptime(&self) -> f64 {
        fs::read_to_string(self.proc_dir.join("uptime"))
            .ok()
            .and_then(|s| s.split_whitespace().next().and_then(|v| v.parse().ok()))
            .unwrap_or(0.0)
    }

    /// Interfaces de rede (sem loopback), com taxas desde a leitura anterior.
    fn net(&mut self) -> Vec<NetIface> {
        let Ok(raw) = fs::read_to_string(self.proc_dir.join("net/dev")) else {
            return vec![];
        };
        let mut now: HashMap<String, (u64, u64)> = HashMap::new();
        for line in raw.lines().skip(2) {
            let Some((name, rest)) = line.split_once(':') else { continue };
            let name = name.trim().to_string();
            if name == "lo" {
                continue;
            }
            let f: Vec<u64> = rest.split_whitespace().filter_map(|v| v.parse().ok()).collect();
            if f.len() >= 9 {
                now.insert(name, (f[0], f[8]));
            }
        }
        let instant = std::time::Instant::now();
        let elapsed = self
            .prev_net
            .as_ref()
            .map(|(t, _)| instant.duration_since(*t).as_secs_f64())
            .unwrap_or(0.0);
        let mut out: Vec<NetIface> = now
            .iter()
            .map(|(name, &(rx, tx))| {
                let (rx_bps, tx_bps) = match (&self.prev_net, elapsed > 0.0) {
                    (Some((_, prev)), true) => match prev.get(name) {
                        Some(&(prx, ptx)) => (
                            round1(rx.saturating_sub(prx) as f64 / elapsed),
                            round1(tx.saturating_sub(ptx) as f64 / elapsed),
                        ),
                        None => (0.0, 0.0),
                    },
                    _ => (0.0, 0.0),
                };
                NetIface { name: name.clone(), rx_bytes: rx, tx_bytes: tx, rx_bps, tx_bps }
            })
            .collect();
        out.sort_by(|a, b| a.name.cmp(&b.name));
        self.prev_net = Some((instant, now));
        out
    }
}

/// Temperatura da CPU: prefere sensores conhecidos; senão, o maior valor disponível.
fn cpu_temp() -> Option<f64> {
    let mut preferred: Vec<f64> = vec![];
    let mut any: Vec<f64> = vec![];
    let Ok(entries) = fs::read_dir("/sys/class/hwmon") else { return None };
    for entry in entries.flatten() {
        let dir = entry.path();
        let name = fs::read_to_string(dir.join("name")).unwrap_or_default().trim().to_lowercase();
        let is_cpu = ["coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"].iter().any(|k| name.contains(k));
        let Ok(files) = fs::read_dir(&dir) else { continue };
        for f in files.flatten() {
            let fname = f.file_name().to_string_lossy().to_string();
            if fname.starts_with("temp") && fname.ends_with("_input") {
                if let Ok(raw) = fs::read_to_string(f.path()) {
                    if let Ok(milli) = raw.trim().parse::<f64>() {
                        let c = milli / 1000.0;
                        any.push(c);
                        if is_cpu {
                            preferred.push(c);
                        }
                    }
                }
            }
        }
    }
    let pool = if preferred.is_empty() { any } else { preferred };
    pool.into_iter().reduce(f64::max).map(round1)
}

fn round1(v: f64) -> f64 {
    (v * 10.0).round() / 10.0
}

fn round2(v: f64) -> f64 {
    (v * 100.0).round() / 100.0
}

#[derive(Serialize, Clone)]
pub struct Volume {
    pub mount: String,
    pub device: String,
    pub fs_type: String,
    pub total_gb: f64,
    pub used_gb: f64,
    pub avail_gb: f64,
    pub used_percent: f64,
}

/// Volumes reais montados (sem pseudo-sistemas), via `df -kPT`.
pub fn storage() -> Result<Vec<Volume>, String> {
    // -T (tipo do sistema de arquivos) só existe no df do Linux.
    let args: &[&str] = if cfg!(target_os = "linux") { &["-kPT"] } else { &["-kP"] };
    let out = std::process::Command::new("df")
        .args(args)
        .output()
        .map_err(|e| format!("df indisponível: {e}"))?;
    if !out.status.success() {
        return Err(String::from_utf8_lossy(&out.stderr).trim().to_string());
    }
    const PSEUDO: &[&str] = &["tmpfs", "devtmpfs", "overlay", "squashfs", "proc", "sysfs", "cgroup", "cgroup2", "devpts", "mqueue", "autofs", "fuse.lxcfs", "nsfs", "tracefs", "debugfs", "securityfs", "pstore", "bpf", "configfs", "fusectl", "hugetlbfs", "efivarfs", "ramfs"];
    let text = String::from_utf8_lossy(&out.stdout).to_string();
    Ok(text
        .lines()
        .skip(1)
        .filter_map(|line| {
            let f: Vec<&str> = line.split_whitespace().collect();
            // Com -T: device, tipo, total, usado, livre, %, montagem. Sem -T: device, total, usado, livre, %, montagem.
            let (fs_type, nums) = if cfg!(target_os = "linux") {
                (f.get(1).copied().unwrap_or(""), 2)
            } else {
                ("", 1)
            };
            if f.len() < nums + 5 || PSEUDO.contains(&fs_type) {
                return None;
            }
            let (total_i, used_i, avail_i, mount_i) = (nums, nums + 1, nums + 2, nums + 4);
            let kb = |v: &str| v.parse::<f64>().unwrap_or(0.0);
            let (total, used, avail) = (kb(f[total_i]), kb(f[used_i]), kb(f[avail_i]));
            let gb = |v: f64| round2(v / 1024.0 / 1024.0);
            let mount = f[mount_i..].join(" ");
            if mount.starts_with("/var/lib/docker") || mount.starts_with("/run") || mount.starts_with("/sys") || mount.starts_with("/proc") || mount.starts_with("/dev") {
                return None;
            }
            Some(Volume {
                mount,
                device: f[0].to_string(),
                fs_type: fs_type.to_string(),
                total_gb: gb(total),
                used_gb: gb(used),
                avail_gb: gb(avail),
                used_percent: if total > 0.0 { round1(used / total * 100.0) } else { 0.0 },
            })
        })
        .collect())
}
