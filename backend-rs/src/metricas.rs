//! Métricas ao longo do tempo e o laço de amostragem, iguais a app/metrics.py
//! e ao _metrics_loop de app/main.py. [R3]
//!
//! Um só amostrador grava no history.db por vez: o padrão continua o Python;
//! com VERTICELAB_AMOSTRADOR_METRICAS=rust nos dois serviços, o Rust grava e
//! o Python só mantém as leituras instantâneas dele. Sem a troca, a leitura
//! do Rust enxerga o que o Python gravou (o laço dele segue rodando atrás).
//! O laço daqui sempre roda para /api/system e /api/network terem a leitura
//! instantânea (CPU, rede e histórico curto), gravando ou não.

use crate::alertas_host;
use bollard::container::{ListContainersOptions, StatsOptions};
use futures_util::StreamExt;
use rusqlite::{params, Connection};
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const VARIAVEL: &str = "VERTICELAB_AMOSTRADOR_METRICAS";
pub const HOST: &str = "";
const HOST_BUCKET: i64 = 300;
const APP_BUCKET: i64 = 900;
const FLUSH_EVERY: f64 = 300.0;
const APP_SAMPLE_EVERY: f64 = 60.0;
const PENDING_MAX: i64 = 86400;
const NET_HISTORY_MAX: usize = 60;
const NET_IGNORED_PREFIXES: [&str; 5] = ["lo", "docker", "veth", "br-", "virbr"];
const VIRTUAL_PREFIXES: [&str; 13] = [
    "tailscale", "wg", "tun", "tap", "zt", "bond", "team", "vmbr", "dummy", "ifb", "cni",
    "flannel", "cali",
];
const HELPER_LABEL: &str = "verticelab.helper";
const PROJECT_LABEL: &str = "com.docker.compose.project";
const PLATFORM_PROJECT: &str = "verticelab";

pub fn rust_amostra() -> bool {
    // No job de paridade (VERTICELAB_PARIDADE=1, só CI) o Rust é o
    // amostrador, igual ao lado Python: um gravador só. [R3]
    std::env::var(VARIAVEL).map(|v| v.trim().eq_ignore_ascii_case("rust")).unwrap_or(false)
        || std::env::var("VERTICELAB_PARIDADE").map(|v| v.trim() == "1").unwrap_or(false)
}

pub fn agora() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// Python round(x, casas): metade para o par, como a formatação do Rust.
pub fn round_casas(v: f64, casas: usize) -> f64 {
    format!("{v:.casas$}").parse().unwrap_or(v)
}

fn round_int(v: f64) -> i64 {
    format!("{v:.0}").parse().unwrap_or(0)
}

fn ranges(period: &str) -> (i64, i64, i64) {
    match period {
        "7d" => (7 * 86400, 3600, 3600),
        "30d" => (30 * 86400, 6 * 3600, 6 * 3600),
        _ => (86400, HOST_BUCKET, APP_BUCKET),
    }
}

/// Interfaces a somar no tráfego do servidor. Se todas parecem virtuais, valem todas.
pub fn physical(names: &HashSet<String>) -> HashSet<String> {
    let fisicas: HashSet<String> = names
        .iter()
        .filter(|n| !VIRTUAL_PREFIXES.iter().any(|p| n.starts_with(p)) && !n.contains('.'))
        .cloned()
        .collect();
    if fisicas.is_empty() {
        names.clone()
    } else {
        fisicas
    }
}

// ---------- banco (history.db, mesmo esquema de app/history.py) ----------

pub const SCHEMA: &str = "
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS series (id INTEGER PRIMARY KEY, scope TEXT NOT NULL, metric TEXT NOT NULL, UNIQUE (scope, metric));
CREATE TABLE IF NOT EXISTS samples (
    series INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    secs REAL NOT NULL,
    lo REAL NOT NULL,
    total REAL NOT NULL,
    hi REAL NOT NULL,
    PRIMARY KEY (series, ts)
) WITHOUT ROWID;
";

pub fn abre_banco(caminho: &Path) -> rusqlite::Result<Connection> {
    if let Some(dir) = caminho.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let conn = Connection::open(caminho)?;
    conn.execute_batch("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;")?;
    conn.execute_batch(SCHEMA)?;
    Ok(conn)
}

pub fn caminho_banco() -> PathBuf {
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    PathBuf::from(dir).join("history.db")
}

// ---------- gravador (Recorder de app/metrics.py) ----------

#[derive(Default)]
pub struct Recorder {
    pending: HashMap<(String, String, i64), [f64; 4]>,
}

impl Recorder {
    /// values valeu durante os últimos seconds. Taxas em bytes por segundo dão o total de bytes.
    pub fn add(&mut self, scope: &str, values: &[(&str, Option<f64>)], seconds: f64, now: f64) {
        let bucket = if scope == HOST { HOST_BUCKET } else { APP_BUCKET };
        let ts = (now as i64) / bucket * bucket;
        for (metric, value) in values {
            let Some(value) = value else { continue };
            match self.pending.entry((scope.to_string(), metric.to_string(), ts)) {
                std::collections::hash_map::Entry::Vacant(e) => {
                    e.insert([seconds, *value, value * seconds, *value]);
                }
                std::collections::hash_map::Entry::Occupied(mut e) => {
                    let item = e.get_mut();
                    item[0] += seconds;
                    item[1] = item[1].min(*value);
                    item[2] += value * seconds;
                    item[3] = item[3].max(*value);
                }
            }
        }
    }

    pub fn flush(&mut self, conn: &Connection) {
        if self.pending.is_empty() {
            return;
        }
        let rows: Vec<(String, String, i64, f64, f64, f64, f64)> = self
            .pending
            .iter()
            .map(|((s, m, ts), v)| (s.clone(), m.clone(), *ts, v[0], v[1], v[2], v[3]))
            .collect();
        match grava_amostras(conn, &rows) {
            Ok(()) => self.pending.clear(),
            Err(e) => {
                // Disco cheio, por exemplo: tenta de novo depois, guardando só o último dia.
                eprintln!("[historico] não gravou as métricas: {e}");
                let oldest = self.pending.keys().map(|k| k.2).max().unwrap_or(0) - PENDING_MAX;
                self.pending.retain(|k, _| k.2 >= oldest);
            }
        }
    }
}

fn grava_amostras(conn: &Connection, rows: &[(String, String, i64, f64, f64, f64, f64)]) -> rusqlite::Result<()> {
    let tx = conn.unchecked_transaction()?;
    for (scope, metric, ts, secs, lo, total, hi) in rows {
        tx.execute("INSERT OR IGNORE INTO series (scope, metric) VALUES (?1, ?2)", params![scope, metric])?;
        tx.execute(
            "INSERT INTO samples SELECT id, ?3, ?4, ?5, ?6, ?7 FROM series WHERE scope = ?1 AND metric = ?2 \
             ON CONFLICT (series, ts) DO UPDATE SET secs = secs + excluded.secs, lo = min(lo, excluded.lo), \
             total = total + excluded.total, hi = max(hi, excluded.hi)",
            params![scope, metric, ts, secs, lo, total, hi],
        )?;
    }
    tx.commit()
}

fn summary(secs: f64, lo: f64, total: f64, hi: f64) -> Value {
    json!({
        "min": round_casas(lo, 2),
        "avg": round_casas(total / secs, 2),
        "max": round_casas(hi, 2),
        "total": round_int(total),
    })
}

/// Pontos [instante, média, mínimo, pico] por métrica e o resumo do período.
pub fn series(conn: &Connection, scope: &str, period: &str, now: f64) -> rusqlite::Result<Value> {
    let (length, host_step, app_step) = ranges(period);
    let step = if scope == HOST { host_step } else { app_step };
    let start = ((now as i64) - length) / step * step;
    let mut series: Map<String, Value> = Map::new();
    {
        let mut q = conn.prepare(
            "SELECT metric, ts / ?3 * ?3 AS t, sum(secs) AS secs, min(lo) AS lo, sum(total) AS total, max(hi) AS hi \
             FROM samples JOIN series ON series.id = samples.series \
             WHERE scope = ?1 AND ts >= ?2 GROUP BY metric, t ORDER BY metric, t",
        )?;
        let rows = q.query_map(params![scope, start, step], |r| {
            Ok((
                r.get::<_, String>(0)?,
                r.get::<_, i64>(1)?,
                r.get::<_, f64>(2)?,
                r.get::<_, f64>(3)?,
                r.get::<_, f64>(4)?,
                r.get::<_, f64>(5)?,
            ))
        })?;
        for row in rows {
            let (metric, t, secs, lo, total, hi) = row?;
            let entry = series.entry(metric).or_insert_with(|| json!({"points": []}));
            entry["points"].as_array_mut().unwrap().push(json!([
                t,
                round_casas(total / secs, 2),
                round_casas(lo, 2),
                round_casas(hi, 2)
            ]));
        }
    }
    {
        let mut q = conn.prepare(
            "SELECT scope, metric, sum(secs) AS secs, min(lo) AS lo, sum(total) AS total, max(hi) AS hi \
             FROM samples JOIN series ON series.id = samples.series \
             WHERE ts >= ?1 AND (?2 IS NULL OR scope = ?2) GROUP BY series.id",
        )?;
        let rows = q.query_map(params![start, scope], |r| {
            Ok((
                r.get::<_, String>(1)?,
                r.get::<_, f64>(2)?,
                r.get::<_, f64>(3)?,
                r.get::<_, f64>(4)?,
                r.get::<_, f64>(5)?,
            ))
        })?;
        for row in rows {
            let (metric, secs, lo, total, hi) = row?;
            if let Some(entry) = series.get_mut(&metric) {
                let resumo = summary(secs, lo, total, hi);
                for (k, v) in resumo.as_object().unwrap() {
                    entry[k] = v.clone();
                }
            }
        }
    }
    Ok(json!({"start": start, "end": now as i64, "step": step, "series": series}))
}

/// Resumo do período para cada app, por nome (o Python devolve na mesma ordem).
pub fn apps(conn: &Connection, period: &str, now: f64) -> rusqlite::Result<Value> {
    let (length, _, step) = ranges(period);
    let start = ((now as i64) - length) / step * step;
    let mut result: BTreeMap<String, Map<String, Value>> = BTreeMap::new();
    let mut q = conn.prepare(
        "SELECT scope, metric, sum(secs) AS secs, min(lo) AS lo, sum(total) AS total, max(hi) AS hi \
         FROM samples JOIN series ON series.id = samples.series \
         WHERE ts >= ?1 AND (?2 IS NULL OR scope = ?2) GROUP BY series.id",
    )?;
    let rows = q.query_map(params![start, Option::<String>::None], |r| {
        Ok((
            r.get::<_, String>(0)?,
            r.get::<_, String>(1)?,
            r.get::<_, f64>(2)?,
            r.get::<_, f64>(3)?,
            r.get::<_, f64>(4)?,
            r.get::<_, f64>(5)?,
        ))
    })?;
    for row in rows {
        let (scope, metric, secs, lo, total, hi) = row?;
        if scope != HOST {
            result.entry(scope).or_default().insert(metric, summary(secs, lo, total, hi));
        }
    }
    let lista: Vec<Value> = result
        .into_iter()
        .map(|(app, valores)| {
            let mut obj = Map::new();
            obj.insert("app".into(), json!(app));
            obj.extend(valores);
            Value::Object(obj)
        })
        .collect();
    Ok(json!({"apps": lista}))
}

// ---------- uso de container (app_control.usage_from_stats) ----------

fn numero(v: &Value) -> f64 {
    v.as_f64().unwrap_or(0.0)
}

/// Uso em uma leitura do Docker. CPU é a parte do servidor inteiro, de 0 a 100%.
pub fn usage_from_stats(stats: &Value) -> Value {
    let cpu = &stats["cpu_stats"];
    let before = &stats["precpu_stats"];
    let used = numero(&cpu["cpu_usage"]["total_usage"]) - numero(&before["cpu_usage"]["total_usage"]);
    let total = numero(&cpu["system_cpu_usage"]) - numero(&before["system_cpu_usage"]);
    let memory = &stats["memory_stats"];
    let detail = &memory["stats"];
    // Cache de arquivo que o sistema devolve quando precisar não é memória do app.
    let cache = if detail.get("inactive_file").is_some() {
        numero(&detail["inactive_file"])
    } else {
        numero(&detail["total_inactive_file"])
    };
    let (mut rx, mut tx) = (0.0, 0.0);
    if let Some(networks) = stats["networks"].as_object() {
        for n in networks.values() {
            rx += numero(&n["rx_bytes"]);
            tx += numero(&n["tx_bytes"]);
        }
    }
    json!({
        "cpu_percent": if total > 0.0 && used > 0.0 { round_casas(100.0 * used / total, 1) } else { 0.0 },
        "memory_bytes": (numero(&memory["usage"]) - cache).max(0.0),
        "rx_bytes": rx,
        "tx_bytes": tx,
    })
}

// ---------- laço de amostragem ----------

#[derive(Clone, Default)]
pub struct Leitura {
    pub cpu_percent: f64,
    pub cpu_temp_c: Option<f64>,
    pub cpu_temps: Vec<Value>,
    pub net: Vec<Value>,
    pub net_history: Vec<Value>,
    pub sampled_at: Option<i64>,
}

pub struct Amostrador {
    host_proc: PathBuf,
    sys: PathBuf,
    pub leitura: Leitura,
    prev_net: Option<HashMap<String, (i64, i64)>>,
    prev_cpu: Option<(i64, i64)>,
    prev_time: Option<f64>,
    disk_last: Option<(i64, f64)>,
    pub recorder: Recorder,
}

impl Amostrador {
    pub fn new(host_proc: PathBuf, sys: PathBuf) -> Self {
        Amostrador {
            host_proc,
            sys,
            leitura: Leitura::default(),
            prev_net: None,
            prev_cpu: None,
            prev_time: None,
            disk_last: None,
            recorder: Recorder::default(),
        }
    }

    fn net_counters(&self) -> Option<Vec<(String, i64, i64)>> {
        let mut path = self.host_proc.join("1/net/dev");
        if !path.exists() {
            path = self.host_proc.join("net/dev");
        }
        let text = std::fs::read_to_string(path).ok()?;
        let mut out = Vec::new();
        for line in text.lines().skip(2) {
            let Some((name, data)) = line.split_once(':') else { continue };
            let name = name.trim();
            if NET_IGNORED_PREFIXES.iter().any(|p| name.starts_with(p)) {
                continue;
            }
            let fields: Vec<&str> = data.split_whitespace().collect();
            if fields.len() < 9 {
                continue;
            }
            let rx: i64 = fields[0].parse().ok()?;
            let tx: i64 = fields[8].parse().ok()?;
            out.push((name.to_string(), rx, tx));
        }
        Some(out)
    }

    fn cpu_times(&self) -> Option<(i64, i64)> {
        let text = std::fs::read_to_string(self.host_proc.join("stat")).ok()?;
        let values: Vec<i64> = text
            .lines()
            .next()?
            .split_whitespace()
            .skip(1)
            .take(8)
            .filter_map(|v| v.parse().ok())
            .collect();
        if values.len() < 8 {
            return None;
        }
        Some((values[3] + values[4], values.iter().sum()))
    }

    fn memory_kb(&self) -> (i64, i64) {
        let text = std::fs::read_to_string(self.host_proc.join("meminfo")).unwrap_or_default();
        alertas_host::memory_kb(&text)
    }

    fn swap_percent(&self) -> Option<f64> {
        let text = std::fs::read_to_string(self.host_proc.join("meminfo")).unwrap_or_default();
        let (mut total, mut free) = (0i64, 0i64);
        for line in text.lines() {
            if line.starts_with("SwapTotal:") {
                total = line.split_whitespace().nth(1).and_then(|v| v.parse().ok()).unwrap_or(0);
            } else if line.starts_with("SwapFree:") {
                free = line.split_whitespace().nth(1).and_then(|v| v.parse().ok()).unwrap_or(0);
            }
        }
        if total > 0 {
            Some(round_casas(100.0 * (total - free) as f64 / total as f64, 1))
        } else {
            None
        }
    }

    fn disk_bytes(&self) -> i64 {
        let text = std::fs::read_to_string(self.host_proc.join("diskstats")).unwrap_or_default();
        let mut total = 0i64;
        for line in text.lines() {
            let fields: Vec<&str> = line.split_whitespace().collect();
            if fields.len() >= 10 && disco_fisico(fields[2]) {
                let lidos: i64 = fields[5].parse().unwrap_or(0);
                let escritos: i64 = fields[9].parse().unwrap_or(0);
                total += (lidos + escritos) * 512;
            }
        }
        total
    }

    fn record_host(&mut self, seconds: f64, now: f64, ifaces: &[Value]) {
        let (used, total) = self.memory_kb();
        let nomes: HashSet<String> = ifaces.iter().filter_map(|i| i["name"].as_str().map(str::to_string)).collect();
        let counted = physical(&nomes);
        let disk = self.disk_bytes();
        // A taxa só vale entre duas leituras seguidas.
        let io = match self.disk_last {
            Some((bytes, t)) if now - t > 0.0 && now - t < 60.0 && disk >= bytes => {
                Some(round_int((disk - bytes) as f64 / (now - t)) as f64)
            }
            _ => None,
        };
        self.disk_last = Some((disk, now));
        let soma = |chave: &str| -> f64 {
            ifaces
                .iter()
                .filter(|i| i["name"].as_str().map_or(false, |n| counted.contains(n)))
                .map(|i| numero(&i[chave]))
                .sum()
        };
        let valores: Vec<(&str, Option<f64>)> = vec![
            ("cpu", Some(self.leitura.cpu_percent)),
            ("memory", if total > 0 { Some(100.0 * used as f64 / total as f64) } else { None }),
            ("swap", self.swap_percent()),
            ("io", io),
            ("temp", self.leitura.cpu_temp_c),
            ("rx", Some(soma("rx_bps"))),
            ("tx", Some(soma("tx_bps"))),
        ];
        self.recorder.add(HOST, &valores, seconds, now);
    }

    /// Uma volta do laço, como _metrics_loop. gravar: este lado é o amostrador.
    pub fn tick(&mut self, now: f64, gravar: bool) {
        let (Some(counters), Some(cpu)) = (self.net_counters(), self.cpu_times()) else {
            return;
        };
        let sensors = alertas_host::cpu_sensors(&self.sys);
        self.leitura.cpu_temp_c = alertas_host::cpu_temperature(&sensors);
        self.leitura.cpu_temps = sensors
            .iter()
            .map(|s| json!({"label": s.label, "temp_c": s.temp_c}))
            .collect();
        if let (Some(prev_net), Some(prev_time)) = (&self.prev_net, self.prev_time) {
            let dt = (now - prev_time).max(0.001);
            let mut ifaces = Vec::new();
            let (mut total_rx, mut total_tx) = (0.0, 0.0);
            for (name, rx, tx) in &counters {
                let (mut rx_rate, mut tx_rate) = (0.0, 0.0);
                if let Some((prx, ptx)) = prev_net.get(name) {
                    rx_rate = (*rx - prx).max(0) as f64 / dt;
                    tx_rate = (*tx - ptx).max(0) as f64 / dt;
                }
                ifaces.push(json!({
                    "name": name,
                    "rx_bps": round_int(rx_rate),
                    "tx_bps": round_int(tx_rate),
                    "rx_total_gb": round_casas(*rx as f64 / 1e9, 2),
                    "tx_total_gb": round_casas(*tx as f64 / 1e9, 2),
                }));
                total_rx += rx_rate;
                total_tx += tx_rate;
            }
            self.leitura.net = ifaces.clone();
            self.leitura.net_history.push(json!({
                "t": round_int(now), "rx": round_int(total_rx), "tx": round_int(total_tx)
            }));
            let excesso = self.leitura.net_history.len().saturating_sub(NET_HISTORY_MAX);
            self.leitura.net_history.drain(..excesso);
            if let Some(prev_cpu) = self.prev_cpu {
                let idle_d = cpu.0 - prev_cpu.0;
                let total_d = cpu.1 - prev_cpu.1;
                if total_d > 0 {
                    self.leitura.cpu_percent = round_casas(100.0 * (1.0 - idle_d as f64 / total_d as f64), 1);
                }
            }
            // Relógio acertado ou servidor suspenso: o intervalo não diz nada sobre o uso.
            if gravar && now - prev_time < 60.0 {
                self.record_host(dt, now, &ifaces);
            }
        }
        self.prev_net = Some(counters.into_iter().map(|(n, rx, tx)| (n, (rx, tx))).collect());
        self.prev_cpu = Some(cpu);
        self.prev_time = Some(now);
        self.leitura.sampled_at = Some(round_int(now));
    }
}

fn disco_fisico(nome: &str) -> bool {
    // ^(sd[a-z]+|vd[a-z]+|hd[a-z]+|xvd[a-z]+|nvme\d+n\d+|mmcblk\d+)$
    let letras = |s: &str| !s.is_empty() && s.chars().all(|c| c.is_ascii_lowercase());
    for prefixo in ["sd", "vd", "hd", "xvd"] {
        if let Some(resto) = nome.strip_prefix(prefixo) {
            if letras(resto) {
                return true;
            }
        }
    }
    if let Some(resto) = nome.strip_prefix("nvme") {
        if let Some((a, b)) = resto.split_once('n') {
            return !a.is_empty()
                && a.chars().all(|c| c.is_ascii_digit())
                && !b.is_empty()
                && b.chars().all(|c| c.is_ascii_digit());
        }
    }
    if let Some(resto) = nome.strip_prefix("mmcblk") {
        return !resto.is_empty() && resto.chars().all(|c| c.is_ascii_digit());
    }
    false
}

// ---------- amostragem dos apps (metrics.AppSampler) ----------

pub struct AppSampler {
    before: HashMap<String, (Instant, Value)>,
    last: f64,
}

impl Default for AppSampler {
    fn default() -> Self {
        AppSampler { before: HashMap::new(), last: 0.0 }
    }
}

fn app_id(labels: &HashMap<String, String>, names: &[String]) -> String {
    match labels.get(PROJECT_LABEL) {
        Some(project) if project != PLATFORM_PROJECT => project.clone(),
        _ => names.first().map(|n| n.trim_start_matches('/').to_string()).unwrap_or_default(),
    }
}

/// CPU em % do servidor, memória em bytes e rede em bytes por segundo.
pub fn rates(before: (Instant, &Value), after: (Instant, &Value)) -> Vec<(&'static str, f64)> {
    let mut stats = after.1.clone();
    stats["precpu_stats"] = before.1["cpu_stats"].clone();
    let usage = usage_from_stats(&stats);
    let mut values = vec![
        ("cpu", numero(&usage["cpu_percent"])),
        ("memory", numero(&usage["memory_bytes"])),
    ];
    // Na rede do host não há contador próprio: melhor não mostrar do que mostrar zero.
    if after.1["networks"].as_object().map_or(false, |n| !n.is_empty()) {
        let old = usage_from_stats(before.1);
        let seconds = after.0.duration_since(before.0).as_secs_f64().max(0.001);
        for (metric, key) in [("rx", "rx_bytes"), ("tx", "tx_bytes")] {
            values.push((metric, (numero(&usage[key]) - numero(&old[key])).max(0.0) / seconds));
        }
    }
    values
}

impl AppSampler {
    pub async fn sample(&mut self, recorder: &mut Recorder, now: f64) {
        let Ok(docker) = crate::docker::connect() else { return };
        let Ok(containers) = docker
            .list_containers(Some(ListContainersOptions::<String> { all: false, ..Default::default() }))
            .await
        else {
            return;
        };
        let containers: Vec<_> = containers
            .into_iter()
            .filter(|c| !c.labels.as_ref().map_or(false, |l| l.contains_key(HELPER_LABEL)))
            .collect();
        let leituras = futures_util::future::join_all(containers.iter().map(|c| {
            let id = c.id.clone().unwrap_or_default();
            let docker = docker.clone();
            async move {
                let opts = Some(StatsOptions { stream: false, one_shot: true });
                let mut stream = docker.stats(&id, opts);
                match stream.next().await {
                    Some(Ok(s)) => serde_json::to_value(&s).ok().map(|v| (Instant::now(), v)),
                    _ => None,
                }
            }
        }))
        .await;
        let mut apps: HashMap<String, HashMap<&'static str, f64>> = HashMap::new();
        let mut seen: HashMap<String, (Instant, Value)> = HashMap::new();
        for (container, reading) in containers.iter().zip(leituras) {
            let Some(reading) = reading else { continue };
            let id = container.id.clone().unwrap_or_default();
            if let Some(before) = self.before.get(&id) {
                let app = app_id(
                    container.labels.as_ref().unwrap_or(&HashMap::new()),
                    container.names.as_deref().unwrap_or(&[]),
                );
                let total = apps.entry(app).or_default();
                for (metric, value) in rates((before.0, &before.1), (reading.0, &reading.1)) {
                    *total.entry(metric).or_insert(0.0) += value;
                }
            }
            seen.insert(id, reading);
        }
        if !self.before.is_empty() {
            let elapsed = now - self.last;
            // Relógio acertado ou servidor suspenso: o intervalo não diz nada sobre o uso.
            if elapsed > 0.0 && elapsed < 5.0 * APP_SAMPLE_EVERY {
                for (app, values) in &apps {
                    let valores: Vec<(&str, Option<f64>)> =
                        values.iter().map(|(m, v)| (*m, Some(*v))).collect();
                    recorder.add(app, &valores, elapsed, now);
                }
            }
        }
        self.before = seen;
        self.last = now;
    }
}

/// Sobe o laço: leitura instantânea a cada 2 s; gravando, também apps a cada
/// 60 s e descarga no banco a cada 300 s, como os três laços do Python.
pub fn inicia(amostrador: Arc<Mutex<Amostrador>>) {
    let gravar = rust_amostra();
    if gravar {
        println!("[metricas] amostradas pelo Rust ({VARIAVEL})");
    }
    tokio::spawn(async move {
        let mut app_sampler = AppSampler::default();
        let mut ultimo_flush = agora();
        let mut ultima_apps = 0.0;
        loop {
            let now = agora();
            {
                let mut guard = amostrador.lock().unwrap_or_else(|p| p.into_inner());
                guard.tick(now, gravar);
                if gravar && now - ultimo_flush >= FLUSH_EVERY {
                    if let Ok(conn) = abre_banco(&caminho_banco()) {
                        guard.recorder.flush(&conn);
                    }
                    ultimo_flush = now;
                }
            }
            if gravar && now - ultima_apps >= APP_SAMPLE_EVERY {
                ultima_apps = now;
                // O gravador é emprestado fora da trava durante a leitura do Docker.
                let mut recorder = {
                    let mut guard = amostrador.lock().unwrap_or_else(|p| p.into_inner());
                    std::mem::take(&mut guard.recorder)
                };
                app_sampler.sample(&mut recorder, now).await;
                let mut guard = amostrador.lock().unwrap_or_else(|p| p.into_inner());
                for ((scope, metric, ts), item) in recorder.pending {
                    let entrada = guard.recorder.pending.entry((scope, metric, ts)).or_insert([0.0, item[1], 0.0, item[3]]);
                    entrada[0] += item[0];
                    entrada[1] = entrada[1].min(item[1]);
                    entrada[2] += item[2];
                    entrada[3] = entrada[3].max(item[3]);
                }
            }
            tokio::time::sleep(Duration::from_secs(2)).await;
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn gravador_soma_no_bloco_e_serie_resume() {
        let conn = abre_banco(Path::new(":memory:")).unwrap();
        let mut rec = Recorder::default();
        let now = 1_700_000_100.0;
        rec.add(HOST, &[("cpu", Some(10.0)), ("temp", None)], 2.0, now);
        rec.add(HOST, &[("cpu", Some(20.0))], 2.0, now + 2.0);
        rec.flush(&conn);
        let s = series(&conn, HOST, "24h", now + 10.0).unwrap();
        let cpu = &s["series"]["cpu"];
        assert_eq!(cpu["points"][0][1], json!(15.0));
        assert_eq!(cpu["min"], json!(10.0));
        assert_eq!(cpu["max"], json!(20.0));
        assert_eq!(cpu["total"], json!(60));
        assert!(s["series"].get("temp").is_none());
        rec.add("wiki", &[("memory", Some(1024.0))], 60.0, now);
        rec.flush(&conn);
        let a = apps(&conn, "24h", now + 10.0).unwrap();
        assert_eq!(a["apps"][0]["app"], json!("wiki"));
        assert_eq!(a["apps"][0]["memory"]["avg"], json!(1024.0));
    }

    #[test]
    fn uso_do_container_igual_ao_python() {
        let stats = json!({
            "cpu_stats": {"cpu_usage": {"total_usage": 300}, "system_cpu_usage": 1000},
            "precpu_stats": {"cpu_usage": {"total_usage": 100}, "system_cpu_usage": 600},
            "memory_stats": {"usage": 1000, "stats": {"inactive_file": 250}},
            "networks": {"eth0": {"rx_bytes": 10, "tx_bytes": 20}, "eth1": {"rx_bytes": 1, "tx_bytes": 2}},
        });
        let uso = usage_from_stats(&stats);
        assert_eq!(uso["cpu_percent"], json!(50.0));
        assert_eq!(uso["memory_bytes"], json!(750.0));
        assert_eq!(uso["rx_bytes"], json!(11.0));
        assert_eq!(uso["tx_bytes"], json!(22.0));
    }

    #[test]
    fn interfaces_fisicas_e_discos() {
        let nomes: HashSet<String> = ["eth0", "tailscale0", "docker0", "eth0.100"].iter().map(|s| s.to_string()).collect();
        assert_eq!(physical(&nomes), HashSet::from(["eth0".to_string(), "docker0".to_string()]));
        assert!(disco_fisico("sda") && disco_fisico("nvme0n1") && disco_fisico("mmcblk0"));
        assert!(!disco_fisico("sda1") && !disco_fisico("loop0") && !disco_fisico("nvme0n1p2"));
    }
}

/// Porte de tests/test_history.py::MetricsRange (faixa de 30 dias). As partes de atividade e
/// arquivo corrompido do history.py ainda não têm equivalente no Rust: ficam pendentes.
#[cfg(test)]
mod porte_test_history {
    use super::ranges;

    #[test]
    fn faixa_30d_e_retencao() {
        assert_eq!(ranges("30d"), (30 * 86400, 6 * 3600, 6 * 3600));
    }
}
