//! Host fictício da demo: API do Docker Engine falsa + /proc e /sys simulados.
//! O painel conversa com ele como se fosse o Docker do servidor, mas nada aqui
//! alcança o servidor real: sem socket, sem rede externa, estado só em memória.
//!
//! Fictional demo host: a fake Docker Engine API plus simulated /proc and /sys.
//! The panel talks to it as if it were the server's Docker, but nothing here
//! reaches the real server: no socket, no external network, in-memory state only.

use crate::data::{self, FakeContainer};
use crate::http::{Request, Response};
use serde_json::{json, Map, Value};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::{SystemTime, UNIX_EPOCH};

pub fn now_unix() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

/// RFC3339 UTC a partir de segundos Unix (sem dependência de data).
/// RFC3339 UTC from Unix seconds (no date dependency).
pub fn rfc3339(unix: f64) -> String {
    let secs = unix as i64;
    let (days, rem) = (secs.div_euclid(86400), secs.rem_euclid(86400));
    let (h, m, s) = (rem / 3600, (rem % 3600) / 60, rem % 60);
    // civil-from-days (Howard Hinnant)
    let z = days + 719468;
    let era = z.div_euclid(146097);
    let doe = z.rem_euclid(146097);
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = if month <= 2 { y + 1 } else { y };
    format!("{year:04}-{month:02}-{d:02}T{h:02}:{m:02}:{s:02}.000000000Z")
}

fn fake_id(name: &str) -> String {
    // FNV-1a expandido: id estável de 64 hex, como o do Docker.
    let mut out = String::new();
    let mut seed = 0xcbf29ce484222325u64;
    for round in 0..4 {
        for b in name.bytes().chain([round]) {
            seed ^= b as u64;
            seed = seed.wrapping_mul(0x100000001b3);
        }
        out.push_str(&format!("{seed:016x}"));
    }
    out
}

#[derive(Clone)]
struct Helper {
    id: String,
    argv: Vec<String>,
    labels: Map<String, Value>,
}

pub struct Host {
    started: f64,
    containers: Mutex<Vec<FakeContainer>>,
    helpers: Mutex<HashMap<String, Helper>>,
}

impl Host {
    pub fn new() -> Self {
        Self {
            started: now_unix(),
            containers: Mutex::new(data::containers()),
            helpers: Mutex::new(HashMap::new()),
        }
    }

    fn elapsed(&self) -> f64 {
        (now_unix() - self.started).max(0.0)
    }

    fn find(&self, id_or_name: &str) -> Option<FakeContainer> {
        self.containers
            .lock()
            .unwrap()
            .iter()
            .find(|c| c.name == id_or_name || fake_id(c.name).starts_with(id_or_name))
            .cloned()
    }

    fn labels(&self, c: &FakeContainer) -> Map<String, Value> {
        let mut labels = Map::new();
        labels.insert("com.docker.compose.project".into(), json!(c.project));
        labels.insert("com.docker.compose.service".into(), json!(c.service));
        labels.insert(
            "org.opencontainers.image.description".into(),
            json!(c.description),
        );
        if let Some(host) = c.host {
            let router = c.name.replace('-', "_");
            labels.insert(
                format!("traefik.http.routers.{router}.rule"),
                json!(format!("Host(`{host}`)")),
            );
            labels.insert("traefik.enable".into(), json!("true"));
        }
        labels
    }

    fn ports(&self, c: &FakeContainer) -> Value {
        match c.port {
            Some(port) => json!({
                format!("{port}/tcp"): [{"HostIp": "0.0.0.0", "HostPort": port.to_string()}]
            }),
            None => json!({}),
        }
    }

    fn inspect(&self, c: &FakeContainer) -> Value {
        let now = now_unix();
        let created = now - (c.uptime_hours.max(1.0) + 24.0) * 3600.0;
        let started = if c.running {
            now - c.uptime_hours * 3600.0 - self.elapsed()
        } else {
            now - 5.0 * 3600.0
        };
        let finished = if c.running { 0.0 } else { now - 3.0 * 3600.0 };
        let mut state = json!({
            "Status": if c.running { "running" } else { "exited" },
            "Running": c.running,
            "Paused": false,
            "Restarting": false,
            "Dead": false,
            "Pid": if c.running { 1000 + (fake_id(c.name)[..4].parse::<u64>().unwrap_or(7) % 9000) } else { 0 },
            "ExitCode": c.exit_code,
            "StartedAt": rfc3339(started),
            "FinishedAt": if c.running { "0001-01-01T00:00:00Z".to_string() } else { rfc3339(finished) },
        });
        if let Some(health) = c.health {
            if c.running {
                state["Health"] = json!({
                    "Status": health,
                    "FailingStreak": if health == "unhealthy" { 3 } else { 0 },
                    "Log": []
                });
            }
        }
        json!({
            "Id": fake_id(c.name),
            "Created": rfc3339(created),
            "Path": "/entrypoint.sh",
            "Args": [],
            "State": state,
            "Image": format!("sha256:{}", fake_id(c.image)),
            "Name": format!("/{}", c.name),
            "RestartCount": 0,
            "Driver": "overlay2",
            "Platform": "linux",
            "HostConfig": {
                "RestartPolicy": {"Name": c.restart, "MaximumRetryCount": 0},
                "NetworkMode": "proxy",
                "PortBindings": self.ports(c),
                "Privileged": false,
                "ReadonlyRootfs": false
            },
            "Config": {
                "Hostname": c.name,
                "Image": c.image,
                "Labels": self.labels(c),
                "Env": ["DEMO=1"],
                "Cmd": null,
                "Entrypoint": null,
                "Tty": false
            },
            "NetworkSettings": {
                "Ports": self.ports(c),
                "Networks": {
                    "proxy": {
                        "NetworkID": fake_id("proxy"),
                        "IPAddress": format!("172.20.0.{}", 10 + (c.name.len() % 40)),
                        "Gateway": "172.20.0.1"
                    }
                }
            },
            "Mounts": c.mounts.iter().map(|m| json!({
                "Type": "bind",
                "Source": format!("/srv/stacks/{}{}", c.project, m),
                "Destination": m,
                "Mode": "rw",
                "RW": true
            })).collect::<Vec<_>>()
        })
    }

    fn list_item(&self, c: &FakeContainer) -> Value {
        // Superconjunto: campos da lista do Docker + inspect, que o painel lê.
        // Superset: Docker list fields plus inspect fields the panel reads.
        let inspect = self.inspect(c);
        json!({
            "Id": fake_id(c.name),
            "Names": [format!("/{}", c.name)],
            "Name": format!("/{}", c.name),
            "Image": c.image,
            "ImageID": format!("sha256:{}", fake_id(c.image)),
            "Command": "/entrypoint.sh",
            "Created": (now_unix() - (c.uptime_hours.max(1.0) + 24.0) * 3600.0) as i64,
            "Ports": c.port.map(|p| vec![json!({
                "IP": "0.0.0.0", "PrivatePort": p, "PublicPort": p, "Type": "tcp"
            })]).unwrap_or_default(),
            "Labels": self.labels(c),
            "State": inspect["State"].clone(),
            "Status": if c.running {
                format!("Up {:.0} hours{}", c.uptime_hours, match c.health {
                    Some("healthy") => " (healthy)",
                    Some("unhealthy") => " (unhealthy)",
                    _ => "",
                })
            } else {
                format!("Exited ({}) 3 hours ago", c.exit_code)
            },
            "HostConfig": {"NetworkMode": "proxy", "RestartPolicy": {"Name": c.restart}},
            "NetworkSettings": inspect["NetworkSettings"].clone(),
            "Mounts": inspect["Mounts"].clone(),
            "Config": inspect["Config"].clone()
        })
    }

    fn stats(&self, c: &FakeContainer) -> Value {
        let t = self.elapsed();
        let wave = 1.0 + 0.35 * (t / 47.0 + c.name.len() as f64).sin();
        let cpu_pct = if c.running { c.cpu_base * wave } else { 0.0 };
        // total_usage em nanossegundos de CPU; system em nanossegundos do host.
        // Integral da onda: a derivada bate com cpu_pct, sem salto entre leituras.
        let phase = c.name.len() as f64;
        let integral = (t + 3600.0) + 0.35 * 47.0 * (1.0 - (t / 47.0 + phase).cos());
        let total = if c.running {
            (c.cpu_base / 100.0) * integral * 1e9
        } else {
            0.0
        };
        let delta = (cpu_pct / 100.0) * 1e9;
        let system = data::CPU_CORES as f64 * (t + 3600.0) * 1e9;
        let mem = if c.running {
            c.mem_mb * (1.0 + 0.08 * (t / 61.0).sin()) * 1024.0 * 1024.0
        } else {
            0.0
        };
        json!({
            "read": rfc3339(now_unix()),
            "id": fake_id(c.name),
            "name": format!("/{}", c.name),
            "cpu_stats": {
                "cpu_usage": {"total_usage": total as u64, "percpu_usage": vec![(total / data::CPU_CORES as f64) as u64; data::CPU_CORES as usize]},
                "system_cpu_usage": system as u64,
                "online_cpus": data::CPU_CORES
            },
            "precpu_stats": {
                "cpu_usage": {"total_usage": (total - delta).max(0.0) as u64},
                "system_cpu_usage": (system - data::CPU_CORES as f64 * 1e9) as u64,
                "online_cpus": data::CPU_CORES
            },
            "memory_stats": {
                "usage": mem as u64,
                "limit": data::MEM_TOTAL_KB * 1024,
                "stats": {"inactive_file": (mem * 0.1) as u64}
            },
            "networks": {
                "eth0": {
                    "rx_bytes": ((t + 3600.0) * 42000.0 * wave) as u64,
                    "tx_bytes": ((t + 3600.0) * 26000.0 * wave) as u64,
                    "rx_packets": 1000, "tx_packets": 900,
                    "rx_errors": 0, "tx_errors": 0, "rx_dropped": 0, "tx_dropped": 0
                }
            },
            "blkio_stats": {"io_service_bytes_recursive": []},
            "pids_stats": {"current": if c.running { 12 } else { 0 }}
        })
    }

    fn logs_body(&self, lines: &[String], stdout: bool, stderr: bool) -> Vec<u8> {
        // Frames multiplexados do Docker: tipo(1) + 3 zeros + tamanho BE u32.
        let mut out = Vec::new();
        for (i, line) in lines.iter().enumerate() {
            let is_err = line.contains("WARN") || line.contains("ERROR");
            if (is_err && !stderr) || (!is_err && !stdout) {
                continue;
            }
            let ts = rfc3339(now_unix() - (lines.len() - i) as f64 * 137.0);
            let payload = format!("{ts} {line}\n");
            out.push(if is_err { 2u8 } else { 1u8 });
            out.extend_from_slice(&[0, 0, 0]);
            out.extend_from_slice(&(payload.len() as u32).to_be_bytes());
            out.extend_from_slice(payload.as_bytes());
        }
        out
    }

    fn helper_stdout(&self, argv: &[String]) -> String {
        let joined = argv.join(" ");
        if argv.first().map(|a| a.as_str()) == Some("smartctl") {
            let device = argv.last().cloned().unwrap_or_default();
            return data::smart_json(&device).to_string();
        }
        if joined.contains("statvfs") {
            let mut map = Map::new();
            for mount in argv.iter().skip(4) {
                if let Some((total, used, avail)) = data::volume_usage(mount) {
                    map.insert(mount.clone(), json!([total, used, avail]));
                }
            }
            return Value::Object(map).to_string();
        }
        if joined.contains("compose.yaml") && joined.contains("basename") {
            return data::stack_names().join("\n") + "\n";
        }
        if joined.contains("du -sx") {
            let path = argv.last().cloned().unwrap_or_default();
            return format!("{}\t{}\n", 18u64 * 1024 * 1024 * 1024, path);
        }
        if joined.contains("du -sb") && joined.contains("stacks") {
            let mut out = String::new();
            for (i, name) in data::stack_names().iter().enumerate() {
                out.push_str(&format!(
                    "{}\t/srv/stacks/stacks/{}\n",
                    (i as u64 + 2) * 731 * 1024 * 1024,
                    name
                ));
            }
            return out;
        }
        if joined.contains("journal") {
            return "184549376\t/var/log/journal\n52428800\tjellyfin-json.log\n31457280\timmich-server-json.log\n".into();
        }
        if argv.first().map(|a| a.as_str()) == Some("nice") {
            // maiores arquivos de uma pasta (demo)
            return "4294967296\t/host/srv/dados/filmes/filme-de-exemplo.mkv\n2147483648\t/host/srv/dados/fotos/backup-celular.zip\n".into();
        }
        String::new()
    }

    pub fn handle(&self, req: &Request) -> Response {
        let path_owned = strip_version(&req.path);
        let path = path_owned.as_ref();
        let parts: Vec<&str> = path.trim_matches('/').split('/').filter(|p| !p.is_empty()).collect();
        match (req.method.as_str(), parts.as_slice()) {
            ("GET", ["_ping"]) => Response::text(200, "OK"),
            ("GET", ["version"]) => Response::json(200, json!({
                "Version": "27.5.1-demo", "ApiVersion": "1.47", "MinAPIVersion": "1.24",
                "Os": "linux", "Arch": "amd64", "GitCommit": "demo", "BuildTime": rfc3339(self.started)
            })),
            ("GET", ["info"]) => {
                let containers = self.containers.lock().unwrap();
                Response::json(200, json!({
                    "ID": fake_id("daemon"),
                    "Name": data::HOSTNAME,
                    "ServerVersion": "27.5.1-demo",
                    "Driver": "overlay2",
                    "OperatingSystem": "Debian GNU/Linux 13 (demo)",
                    "OSType": "linux",
                    "Architecture": "x86_64",
                    "NCPU": data::CPU_CORES,
                    "MemTotal": data::MEM_TOTAL_KB * 1024,
                    "Containers": containers.len(),
                    "ContainersRunning": containers.iter().filter(|c| c.running).count(),
                    "ContainersPaused": 0,
                    "ContainersStopped": containers.iter().filter(|c| !c.running).count(),
                    "Images": containers.len(),
                    "DockerRootDir": "/var/lib/docker",
                    "Labels": ["verticelab.demo=1"]
                }))
            }
            ("GET", ["containers", "json"]) => {
                let params = req.query_params();
                let all = params.get("all").map(|v| v == "1" || v == "true").unwrap_or(false);
                // Filtro de label do Docker: {"label":["chave"]} ou {"label":["chave=valor"]}.
                // Sem honrar o filtro, a limpeza de auxiliares do painel apaga a demo.
                let label_filters: Vec<String> = params
                    .get("filters")
                    .and_then(|raw| serde_json::from_str::<Value>(raw).ok())
                    .and_then(|v| v["label"].as_array().cloned())
                    .map(|items| {
                        items
                            .iter()
                            .filter_map(|v| v.as_str().map(String::from))
                            .collect()
                    })
                    .unwrap_or_default();
                let containers = self.containers.lock().unwrap();
                let items: Vec<Value> = containers
                    .iter()
                    .filter(|c| all || c.running)
                    .filter(|c| {
                        let labels = self.labels(c);
                        label_filters.iter().all(|filter| match filter.split_once('=') {
                            Some((key, value)) => {
                                labels.get(key).and_then(|v| v.as_str()) == Some(value)
                            }
                            None => labels.contains_key(filter),
                        })
                    })
                    .map(|c| self.list_item(c))
                    .collect();
                Response::json(200, Value::Array(items))
            }
            ("POST", ["containers", "create"]) => {
                let body: Value = serde_json::from_slice(&req.body).unwrap_or(json!({}));
                let mut argv: Vec<String> = Vec::new();
                for key in ["Entrypoint", "Cmd"] {
                    match &body[key] {
                        Value::Array(items) => {
                            argv.extend(items.iter().filter_map(|v| v.as_str().map(String::from)))
                        }
                        Value::String(s) => argv.push(s.clone()),
                        _ => {}
                    }
                }
                let id = fake_id(&format!("helper-{}-{}", now_unix(), argv.join(" ")));
                let labels = body["Labels"].as_object().cloned().unwrap_or_default();
                self.helpers.lock().unwrap().insert(
                    id.clone(),
                    Helper { id: id.clone(), argv, labels },
                );
                Response::json(201, json!({"Id": id, "Warnings": []}))
            }
            ("GET", ["containers", id, "json"]) => {
                if let Some(helper) = self.helpers.lock().unwrap().get(*id).cloned() {
                    return Response::json(200, json!({
                        "Id": helper.id, "Name": "/verticelab-helper-demo",
                        "Image": format!("sha256:{}", fake_id("helper-image")),
                        "State": {"Status": "exited", "Running": false, "ExitCode": 0},
                        "Config": {"Image": "verticelab-panel:prod", "Labels": helper.labels, "Tty": false, "OpenStdin": false},
                        "HostConfig": {"RestartPolicy": {"Name": "no"}},
                        "NetworkSettings": {"Ports": {}, "Networks": {}},
                        "Mounts": []
                    }));
                }
                match self.find(id) {
                    Some(c) => Response::json(200, self.inspect(&c)),
                    None => not_found_container(id),
                }
            }
            ("GET", ["containers", id, "stats"]) => match self.find(id) {
                Some(c) => Response::json(200, self.stats(&c)),
                None => not_found_container(id),
            },
            ("GET", ["containers", id, "logs"]) => {
                let params = req.query_params();
                let want_stdout = params.get("stdout").map(|v| v != "0").unwrap_or(true);
                let want_stderr = params.get("stderr").map(|v| v != "0").unwrap_or(true);
                let tail: usize = params
                    .get("tail")
                    .and_then(|v| v.parse().ok())
                    .unwrap_or(100);
                if let Some(helper) = self.helpers.lock().unwrap().get(*id).cloned() {
                    let stdout = self.helper_stdout(&helper.argv);
                    let lines: Vec<String> = stdout.lines().map(String::from).collect();
                    let mut resp = Response::empty(200);
                    resp.headers.push(("Content-Type".into(), "application/vnd.docker.raw-stream".into()));
                    // Saída do auxiliar vai sem carimbo de tempo: o painel lê JSON puro.
                    resp.body = self.raw_frames(&lines, want_stdout, want_stderr);
                    return resp;
                }
                match self.find(id) {
                    Some(c) => {
                        let mut lines: Vec<String> =
                            c.log_lines.iter().map(|s| s.to_string()).collect();
                        if c.running {
                            lines.push(format!("{} respondendo normalmente (demo)", c.name));
                        }
                        let start = lines.len().saturating_sub(tail);
                        let mut resp = Response::empty(200);
                        resp.headers.push(("Content-Type".into(), "application/vnd.docker.raw-stream".into()));
                        resp.body = self.logs_body(&lines[start..], want_stdout, want_stderr);
                        resp
                    }
                    None => not_found_container(id),
                }
            }
            ("POST", ["containers", id, action]) => {
                if self.helpers.lock().unwrap().contains_key(*id) {
                    return match *action {
                        "wait" => Response::json(200, json!({"StatusCode": 0})),
                        _ => Response::empty(204),
                    };
                }
                let mut containers = self.containers.lock().unwrap();
                let Some(c) = containers
                    .iter_mut()
                    .find(|c| c.name == *id || fake_id(c.name).starts_with(id))
                else {
                    return not_found_container(id);
                };
                match *action {
                    "start" | "restart" | "unpause" => {
                        c.running = true;
                        if c.health == Some("unhealthy") {
                            c.health = Some("healthy");
                        }
                        Response::empty(204)
                    }
                    "stop" | "kill" | "pause" => {
                        c.running = false;
                        Response::empty(204)
                    }
                    "wait" => Response::json(200, json!({"StatusCode": c.exit_code})),
                    _ => Response::json(404, json!({"message": "ação não existe na demo"})),
                }
            }
            ("DELETE", ["containers", id]) => {
                if self.helpers.lock().unwrap().remove(*id).is_some() {
                    return Response::empty(204);
                }
                let mut containers = self.containers.lock().unwrap();
                let before = containers.len();
                containers.retain(|c| c.name != *id && !fake_id(c.name).starts_with(id));
                if containers.len() == before {
                    not_found_container(id)
                } else {
                    Response::empty(204)
                }
            }
            ("GET", ["images", "json"]) => {
                let containers = self.containers.lock().unwrap();
                let mut seen = Vec::new();
                let mut items = Vec::new();
                for c in containers.iter() {
                    if seen.contains(&c.image) {
                        continue;
                    }
                    seen.push(c.image);
                    items.push(json!({
                        "Id": format!("sha256:{}", fake_id(c.image)),
                        "RepoTags": [c.image],
                        "RepoDigests": [format!("{}@sha256:{}", c.image.split(':').next().unwrap_or(c.image), fake_id(c.image))],
                        "Created": (now_unix() - 30.0 * 86400.0) as i64,
                        "Size": 420 * 1024 * 1024,
                        "VirtualSize": 420 * 1024 * 1024,
                        "Labels": {}
                    }));
                }
                Response::json(200, Value::Array(items))
            }
            ("GET", ["images", ..]) => {
                let name = parts[1..parts.len() - 1].join("/");
                Response::json(200, json!({
                    "Id": format!("sha256:{}", fake_id(&name)),
                    "RepoTags": [name],
                    "RepoDigests": [format!("{}@sha256:{}", name.split(':').next().unwrap_or(&name), fake_id(&name))],
                    "Created": rfc3339(now_unix() - 30.0 * 86400.0),
                    "Size": 420 * 1024 * 1024,
                    "Config": {"User": "", "Labels": {}, "Env": []},
                    "Architecture": "amd64",
                    "Os": "linux"
                }))
            }
            ("POST", ["images", "create"]) => {
                let mut resp = Response::empty(200);
                resp.headers.push(("Content-Type".into(), "application/json".into()));
                resp.body = b"{\"status\":\"Pulling from demo\"}\n{\"status\":\"Status: Image is up to date for demo\"}\n".to_vec();
                resp
            }
            ("GET", ["volumes"]) => Response::json(200, json!({
                "Volumes": data::stack_names().iter().map(|name| json!({
                    "Name": format!("{name}_data"),
                    "Driver": "local",
                    "Mountpoint": format!("/var/lib/docker/volumes/{name}_data/_data"),
                    "Labels": {"com.docker.compose.project": name},
                    "Scope": "local"
                })).collect::<Vec<_>>(),
                "Warnings": null
            })),
            ("GET", ["networks"]) => Response::json(200, json!([
                {"Id": fake_id("bridge"), "Name": "bridge", "Driver": "bridge", "Scope": "local", "Labels": {}},
                {"Id": fake_id("proxy"), "Name": "proxy", "Driver": "bridge", "Scope": "local", "Labels": {}}
            ])),
            ("GET", ["networks", id]) => Response::json(200, json!({
                "Id": fake_id(id), "Name": id, "Driver": "bridge", "Scope": "local",
                "Containers": {}, "Labels": {}
            })),
            ("POST", ["networks", "create"]) => {
                Response::json(201, json!({"Id": fake_id("nova-rede-demo"), "Warning": ""}))
            }
            ("GET", ["system", "df"]) => Response::json(200, json!({
                "LayersSize": 8u64 * 1024 * 1024 * 1024,
                "Images": [], "Containers": [], "Volumes": [], "BuildCache": []
            })),
            ("POST", [_, "prune"]) => Response::json(200, json!({
                "ImagesDeleted": [], "ContainersDeleted": [], "VolumesDeleted": [],
                "NetworksDeleted": [], "SpaceReclaimed": 0
            })),
            ("GET", ["events"]) => Response::empty(200),
            _ => Response::json(404, json!({
                "message": format!("rota não existe no host fictício da demo: {} {}", req.method, path)
            })),
        }
    }

    fn raw_frames(&self, lines: &[String], stdout: bool, stderr: bool) -> Vec<u8> {
        let mut out = Vec::new();
        if stdout {
            for line in lines {
                let payload = format!("{line}\n");
                out.push(1u8);
                out.extend_from_slice(&[0, 0, 0]);
                out.extend_from_slice(&(payload.len() as u32).to_be_bytes());
                out.extend_from_slice(payload.as_bytes());
            }
        }
        let _ = stderr;
        out
    }
}

fn not_found_container(id: &str) -> Response {
    Response::json(404, json!({"message": format!("No such container: {id}")}))
}

fn strip_version(path: &str) -> std::borrow::Cow<'_, str> {
    // docker-py chama /v1.47/containers/json; a demo aceita com ou sem versão.
    if let Some(rest) = path.strip_prefix("/v") {
        if let Some((version, tail)) = rest.split_once('/') {
            if version.chars().all(|c| c.is_ascii_digit() || c == '.') {
                return std::borrow::Cow::Owned(format!("/{tail}"));
            }
        }
    }
    std::borrow::Cow::Borrowed(path)
}

// ---------- /proc e /sys simulados / simulated /proc and /sys ----------

fn write_atomic(path: &Path, content: &str) {
    if let Some(parent) = path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    let tmp = path.with_extension("tmp-demo");
    if std::fs::write(&tmp, content).is_ok() {
        let _ = std::fs::rename(&tmp, path);
    }
}

#[derive(Default)]
struct Counters {
    user: f64,
    system: f64,
    idle: f64,
    iowait: f64,
    rx: f64,
    tx: f64,
    sectors_read: f64,
    sectors_written: f64,
    last_t: f64,
}

pub struct FakeFs {
    pub proc_dir: Option<PathBuf>,
    pub sys_block: Option<PathBuf>,
    pub sys_hwmon: Option<PathBuf>,
    pub sys_thermal: Option<PathBuf>,
    started: f64,
    counters: Mutex<Counters>,
}

impl FakeFs {
    pub fn from_env() -> Self {
        let get = |key: &str| std::env::var(key).ok().filter(|v| !v.is_empty()).map(PathBuf::from);
        Self {
            proc_dir: get("DEMO_FAKEPROC_DIR"),
            sys_block: get("DEMO_FAKESYS_BLOCK"),
            sys_hwmon: get("DEMO_FAKESYS_HWMON"),
            sys_thermal: get("DEMO_FAKESYS_THERMAL"),
            started: now_unix(),
            counters: Mutex::new(Counters {
                user: 18_000_000.0,
                system: 8_000_000.0,
                idle: 190_000_000.0,
                iowait: 3_000_000.0,
                rx: 10_800_000_000.0,
                tx: 5_900_000_000.0,
                sectors_read: 77_000_000.0,
                sectors_written: 55_000_000.0,
                last_t: 0.0,
            }),
        }
    }

    pub fn spawn(self) {
        std::thread::spawn(move || loop {
            self.write_all();
            std::thread::sleep(std::time::Duration::from_secs(2));
        });
    }

    fn write_all(&self) {
        let t = (now_unix() - self.started).max(0.0);
        let wave = 0.5 + 0.5 * (t / 53.0).sin();
        if let Some(proc_dir) = &self.proc_dir {
            self.write_proc(proc_dir, t, wave);
        }
        if let Some(block) = &self.sys_block {
            self.write_sys_block(block);
        }
        if let Some(hwmon) = &self.sys_hwmon {
            self.write_hwmon(hwmon, wave);
        }
        if let Some(thermal) = &self.sys_thermal {
            let _ = std::fs::create_dir_all(thermal);
        }
    }

    fn write_proc(&self, dir: &Path, t: f64, wave: f64) {
        // Contadores acumulados de verdade: cada escrita soma o intervalo,
        // senão a taxa entre duas leituras explode quando a onda muda.
        // Truly cumulative counters: each write adds the interval, otherwise
        // the rate between two reads explodes when the wave moves.
        let (user, system, idle, iowait, rx, tx, sectors_read, sectors_written) = {
            let mut c = self.counters.lock().unwrap();
            let dt = (t - c.last_t).clamp(0.0, 10.0);
            c.last_t = t;
            let busy_ratio = 0.18 + 0.20 * wave;
            let jiffies = dt * 100.0 * data::CPU_CORES as f64;
            c.user += jiffies * busy_ratio * 0.62;
            c.system += jiffies * busy_ratio * 0.28;
            c.iowait += jiffies * busy_ratio * 0.10;
            c.idle += jiffies * (1.0 - busy_ratio);
            c.rx += dt * 125_000.0 * (0.6 + wave);
            c.tx += dt * 68_000.0 * (0.6 + wave);
            c.sectors_read += dt * 900.0;
            c.sectors_written += dt * 640.0;
            (
                c.user, c.system, c.idle, c.iowait, c.rx, c.tx, c.sectors_read,
                c.sectors_written,
            )
        };
        let mut stat = format!(
            "cpu  {:.0} 0 {:.0} {:.0} {:.0} 0 0 0 0 0\n",
            user, system, idle, iowait
        );
        for core in 0..data::CPU_CORES {
            stat.push_str(&format!(
                "cpu{} {:.0} 0 {:.0} {:.0} {:.0} 0 0 0 0 0\n",
                core,
                user / data::CPU_CORES as f64,
                system / data::CPU_CORES as f64,
                idle / data::CPU_CORES as f64,
                iowait / data::CPU_CORES as f64
            ));
        }
        stat.push_str("intr 0\nctxt 0\nbtime 0\nprocesses 0\nprocs_running 2\nprocs_blocked 0\n");
        write_atomic(&dir.join("stat"), &stat);

        let used_kb = (data::MEM_TOTAL_KB as f64 * (0.48 + 0.10 * wave)) as u64;
        let available_kb = data::MEM_TOTAL_KB - used_kb;
        let meminfo = format!(
            "MemTotal:       {} kB\nMemFree:        {} kB\nMemAvailable:   {} kB\nBuffers:        524288 kB\nCached:         3145728 kB\nSwapTotal:      4194304 kB\nSwapFree:       3984588 kB\n",
            data::MEM_TOTAL_KB,
            available_kb / 3,
            available_kb
        );
        write_atomic(&dir.join("meminfo"), &meminfo);

        let mut cpuinfo = String::new();
        for core in 0..data::CPU_CORES {
            cpuinfo.push_str(&format!(
                "processor\t: {core}\nmodel name\t: {}\ncpu MHz\t\t: 3900.000\ncache size\t: 16384 KB\n\n",
                data::CPU_MODEL
            ));
        }
        write_atomic(&dir.join("cpuinfo"), &cpuinfo);

        let uptime = 240.0 * 3600.0 + t;
        write_atomic(&dir.join("uptime"), &format!("{uptime:.2} {:.2}\n", uptime * 4.2));
        write_atomic(
            &dir.join("loadavg"),
            &format!("{:.2} {:.2} {:.2} 2/412 12345\n", 0.8 + wave, 0.9 + wave * 0.6, 1.0),
        );

        let diskstats = format!(
            " 259       0 {} 120000 0 {:.0} 45000 90000 0 {:.0} 38000 0 22000 83000\n   8       0 sda 80000 0 {:.0} 60000 40000 0 {:.0} 50000 0 18000 110000\n",
            data::DISK_DEVICE,
            sectors_read,
            sectors_written,
            sectors_read / 2.0,
            sectors_written / 3.0
        );
        write_atomic(&dir.join("diskstats"), &diskstats);

        let net_dev = format!(
            "Inter-|   Receive                                                |  Transmit\n face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed\n    lo: 1000000 5000 0 0 0 0 0 0 1000000 5000 0 0 0 0 0 0\n  eth0: {:.0} {:.0} 0 0 0 0 0 0 {:.0} {:.0} 0 0 0 0 0 0\n",
            rx,
            rx / 1400.0,
            tx,
            tx / 1400.0
        );
        write_atomic(&dir.join("net/dev"), &net_dev);
        write_atomic(&dir.join("1/net/dev"), &net_dev);

        let mountinfo = "\
36 25 259:0 / / rw,relatime shared:1 - ext4 /dev/nvme0n1 rw\n\
37 36 8:0 / /srv/dados rw,relatime shared:2 - ext4 /dev/sda rw\n\
38 36 0:32 / /run tmpfs tmpfs rw,nosuid,nodev - tmpfs tmpfs rw\n";
        write_atomic(&dir.join("1/mountinfo"), mountinfo);
    }

    fn write_sys_block(&self, dir: &Path) {
        for (device, size, rotational, model) in [
            (data::DISK_DEVICE, data::DISK_SIZE_BYTES / 512, "0", data::DISK_MODEL),
            ("sda", data::DADOS_SIZE_BYTES / 512, "1", "HD 4 TB (demo)"),
        ] {
            let base = dir.join(device);
            write_atomic(&base.join("size"), &format!("{size}\n"));
            write_atomic(&base.join("hidden"), "0\n");
            write_atomic(&base.join("queue/rotational"), &format!("{rotational}\n"));
            write_atomic(&base.join("device/model"), &format!("{model}\n"));
        }
    }

    fn write_hwmon(&self, dir: &Path, wave: f64) {
        let cpu_temp = 52_000 + (9_000.0 * wave) as i64;
        write_atomic(&dir.join("hwmon0/name"), "k10temp\n");
        write_atomic(&dir.join("hwmon0/temp1_input"), &format!("{cpu_temp}\n"));
        write_atomic(&dir.join("hwmon0/temp1_label"), "Tctl\n");
        write_atomic(&dir.join("hwmon0/temp1_max"), "95000\n");
        write_atomic(&dir.join("hwmon0/temp1_crit"), "100000\n");
        write_atomic(&dir.join("hwmon1/name"), "nvme\n");
        write_atomic(&dir.join("hwmon1/temp1_input"), "41000\n");
        write_atomic(&dir.join("hwmon1/temp1_label"), "Composite\n");
        write_atomic(&dir.join("hwmon2/name"), "nct6775\n");
        write_atomic(&dir.join("hwmon2/fan1_input"), &format!("{}\n", 880 + (160.0 * wave) as i64));
        write_atomic(&dir.join("hwmon2/fan1_label"), "CPU Fan\n");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn req(method: &str, path: &str) -> Request {
        Request {
            method: method.into(),
            path: path.into(),
            query: String::new(),
            headers: Vec::new(),
            body: Vec::new(),
            peer_ip: "127.0.0.1".into(),
        }
    }

    #[test]
    fn lista_containers_ficticios() {
        let host = Host::new();
        let mut r = req("GET", "/v1.47/containers/json");
        r.query = "all=1".into();
        let resp = host.handle(&r);
        assert_eq!(resp.status, 200);
        let items: Value = serde_json::from_slice(&resp.body).unwrap();
        let items = items.as_array().unwrap();
        assert!(items.len() >= 15);
        let jellyfin = items
            .iter()
            .find(|c| c["Names"][0] == "/jellyfin")
            .expect("jellyfin na lista");
        assert_eq!(jellyfin["Config"]["Image"], "jellyfin/jellyfin:10.10.7");
        assert_eq!(jellyfin["State"]["Health"]["Status"], "healthy");
    }

    #[test]
    fn parar_e_iniciar_muda_estado() {
        let host = Host::new();
        assert_eq!(host.handle(&req("POST", "/containers/jellyfin/stop")).status, 204);
        let resp = host.handle(&req("GET", "/containers/jellyfin/json"));
        let body: Value = serde_json::from_slice(&resp.body).unwrap();
        assert_eq!(body["State"]["Status"], "exited");
        assert_eq!(host.handle(&req("POST", "/containers/jellyfin/start")).status, 204);
        let resp = host.handle(&req("GET", "/containers/jellyfin/json"));
        let body: Value = serde_json::from_slice(&resp.body).unwrap();
        assert_eq!(body["State"]["Status"], "running");
    }

    #[test]
    fn auxiliar_devolve_uso_dos_volumes() {
        let host = Host::new();
        let mut create = req("POST", "/containers/create");
        create.body = serde_json::to_vec(&json!({
            "Image": "verticelab-panel:prod",
            "Entrypoint": ["python"],
            "Cmd": ["-I", "-c", "import os,sys; os.statvfs('/host'+sys.argv[1])", "/"],
            "Labels": {"verticelab.helper": "teste"}
        }))
        .unwrap();
        let resp = host.handle(&create);
        assert_eq!(resp.status, 201);
        let id = serde_json::from_slice::<Value>(&resp.body).unwrap()["Id"]
            .as_str()
            .unwrap()
            .to_string();
        assert_eq!(host.handle(&req("POST", &format!("/containers/{id}/start"))).status, 204);
        let wait = host.handle(&req("POST", &format!("/containers/{id}/wait")));
        assert_eq!(serde_json::from_slice::<Value>(&wait.body).unwrap()["StatusCode"], 0);
        let mut logs = req("GET", &format!("/containers/{id}/logs"));
        logs.query = "stdout=1&stderr=0".into();
        let resp = host.handle(&logs);
        // pula o cabeçalho do frame multiplexado / skip the multiplexed frame header
        let text = String::from_utf8_lossy(&resp.body[8..]).to_string();
        let parsed: Value = serde_json::from_str(text.trim()).unwrap();
        assert!(parsed["/"][0].as_u64().unwrap() > 0);
    }

    #[test]
    fn rfc3339_conhecido() {
        assert_eq!(rfc3339(0.0), "1970-01-01T00:00:00.000000000Z");
        assert_eq!(rfc3339(1_767_225_600.0), "2026-01-01T00:00:00.000000000Z");
    }
}
