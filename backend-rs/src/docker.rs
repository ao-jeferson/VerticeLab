//! Controle do Docker via socket: listagem com estatísticas, ações e logs.

use bollard::container::{
    ListContainersOptions, LogsOptions, RestartContainerOptions, StartContainerOptions,
    StatsOptions, StopContainerOptions,
};
use bollard::Docker;
use futures_util::{future::join_all, StreamExt};
use serde::Serialize;


/// Serviços da plataforma: a UI não pode parar nem reiniciar esses containers.
/// Mesma lista de PROTECTED_CONTAINERS em app/main.py.
pub const PROTECTED_CONTAINERS: &[&str] = &[
    "verticelab-ui",
    "verticelab-traefik",
    "verticelab-cloudflared",
    "verticelab-komodo-core",
    "verticelab-komodo-periphery",
];

#[derive(Serialize, Clone)]
pub struct ContainerInfo {
    pub name: String,
    pub image: String,
    pub state: String,
    pub status: String,
    pub stack: String,
    pub protected: bool,
    pub cpu_percent: f64,
    pub mem_mb: f64,
}

pub fn connect() -> Result<Docker, String> {
    Docker::connect_with_defaults().map_err(|e| format!("Docker indisponível: {e}"))
}

pub fn is_valid_name(name: &str) -> bool {
    let mut chars = name.chars();
    match chars.next() {
        Some(c) if c.is_ascii_alphanumeric() => {}
        _ => return false,
    }
    name.len() <= 128 && chars.all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '.' || c == '-')
}

pub async fn list(docker: &Docker) -> Result<Vec<ContainerInfo>, String> {
    let summaries = docker
        .list_containers(Some(ListContainersOptions::<String> { all: true, ..Default::default() }))
        .await
        .map_err(|e| e.to_string())?;

    let base: Vec<(String, String, String, String, String, String)> = summaries
        .into_iter()
        .map(|c| {
            let name = c
                .names
                .and_then(|n| n.into_iter().next())
                .unwrap_or_default()
                .trim_start_matches('/')
                .to_string();
            let stack = c
                .labels
                .as_ref()
                .and_then(|l| l.get("com.docker.compose.project").cloned())
                .unwrap_or_default();
            (
                c.id.unwrap_or_default(),
                name,
                c.image.unwrap_or_default(),
                c.state.unwrap_or_default(),
                c.status.unwrap_or_default(),
                stack,
            )
        })
        .collect();

    // Estatísticas só para containers em execução, em paralelo.
    let stats = join_all(base.iter().map(|(id, _, _, state, _, _)| async move {
        if state == "running" {
            one_shot_stats(docker, id).await
        } else {
            (0.0, 0.0)
        }
    }))
    .await;

    Ok(base
        .into_iter()
        .zip(stats)
        .map(|((_, name, image, state, status, stack), (cpu, mem))| ContainerInfo {
            protected: PROTECTED_CONTAINERS.contains(&name.to_lowercase().as_str()),
            name,
            image,
            state,
            status,
            stack,
            cpu_percent: cpu,
            mem_mb: mem,
        })
        .collect())
}

async fn one_shot_stats(docker: &Docker, id: &str) -> (f64, f64) {
    let opts = Some(StatsOptions { stream: false, one_shot: true });
    let mut stream = docker.stats(id, opts);
    let Some(Ok(s)) = stream.next().await else {
        return (0.0, 0.0);
    };
    let cpu_delta = s.cpu_stats.cpu_usage.total_usage as f64
        - s.precpu_stats.cpu_usage.total_usage as f64;
    let sys_delta = s.cpu_stats.system_cpu_usage.unwrap_or(0) as f64
        - s.precpu_stats.system_cpu_usage.unwrap_or(0) as f64;
    let cpus = s.cpu_stats.online_cpus.unwrap_or(1) as f64;
    let cpu = if sys_delta > 0.0 && cpu_delta > 0.0 {
        (cpu_delta / sys_delta) * cpus * 100.0
    } else {
        0.0
    };
    let mem = s.memory_stats.usage.unwrap_or(0) as f64 / 1024.0 / 1024.0;
    (round1(cpu), round1(mem))
}

pub async fn action(docker: &Docker, name: &str, action: &str) -> Result<(), String> {
    let lower = name.to_lowercase();
    if PROTECTED_CONTAINERS.contains(&lower.as_str()) && (action == "stop" || action == "restart") {
        return Err(format!("{name} é um serviço da plataforma e não pode ser {action}ado pela UI."));
    }
    let res = match action {
        "start" => docker.start_container(name, None::<StartContainerOptions<String>>).await,
        "stop" => docker.stop_container(name, Some(StopContainerOptions { t: 10 })).await,
        "restart" => docker.restart_container(name, Some(RestartContainerOptions { t: 10 })).await,
        _ => return Err("ação inválida".into()),
    };
    res.map_err(|e| e.to_string())
}

fn round1(v: f64) -> f64 {
    (v * 10.0).round() / 10.0
}


/// Nomes (minúsculos) de todos os containers, para marcar apps já instalados.
/// `_has_authelia()` do Python: true se algum container ligado cria o middleware authelia; None se o Docker não responde.
pub async fn creates_authelia(docker: &Docker) -> Option<bool> {
    let list = docker.list_containers(Some(ListContainersOptions::<String>::default())).await.ok()?;
    Some(list.iter().any(|c| {
        c.labels
            .as_ref()
            .is_some_and(|l| l.keys().any(|k| k.to_lowercase().starts_with("traefik.http.middlewares.authelia.")))
    }))
}

pub async fn names(docker: &Docker) -> Vec<String> {
    docker
        .list_containers(Some(ListContainersOptions::<String> { all: true, ..Default::default() }))
        .await
        .map(|list| {
            list.into_iter()
                .filter_map(|c| c.names.and_then(|n| n.into_iter().next()))
                .map(|n| n.trim_start_matches('/').to_lowercase())
                .collect()
        })
        .unwrap_or_default()
}

/// Erro de leitura de container, com o código que a API devolve. [R3]
/// Não existe: 404 com o nome. Docker fora: 503. Igual ao Python.
pub type LeituraErro = (u16, String);

fn erro_leitura(e: bollard::errors::Error, name: &str) -> LeituraErro {
    match e {
        bollard::errors::Error::DockerResponseServerError { status_code: 404, .. } => {
            (404, format!("Container {name} não encontrado."))
        }
        _ => (503, "Docker indisponível.".into()),
    }
}

/// Logs do container, igual a get_container_logs: tail ou tudo (full).
pub async fn logs_leitura(name: &str, tail: Option<i64>) -> Result<String, LeituraErro> {
    let docker = connect().map_err(|_| (503, "Docker indisponível.".to_string()))?;
    let opts = Some(LogsOptions::<String> {
        stdout: true,
        stderr: true,
        tail: tail.map(|t| t.to_string()).unwrap_or_else(|| "all".into()),
        ..Default::default()
    });
    let mut stream = docker.logs(name, opts);
    let mut out = String::new();
    while let Some(item) = stream.next().await {
        let msg = item.map_err(|e| erro_leitura(e, name))?;
        out.push_str(&String::from_utf8_lossy(&msg.into_bytes()));
    }
    Ok(out)
}

/// Detalhe de um container, igual a inspect_container do Python. [R3]
pub async fn inspect_leitura(name: &str) -> Result<serde_json::Value, LeituraErro> {
    use serde_json::json;
    let docker = connect().map_err(|_| (503, "Docker indisponível.".to_string()))?;
    let inspect = docker
        .inspect_container(name, None)
        .await
        .map_err(|e| erro_leitura(e, name))?;
    let attrs = serde_json::to_value(&inspect).unwrap_or_else(|_| json!({}));
    let status = attrs["State"]["Status"].as_str().unwrap_or("").to_string();
    let (mut mem_mb, mut cpu_pct) = (0.0, 0.0);
    if status == "running" {
        // Como c.stats(stream=False): espera a segunda leitura do Docker.
        let opts = Some(StatsOptions { stream: false, one_shot: false });
        let mut stream = docker.stats(name, opts);
        if let Some(Ok(s)) = stream.next().await {
            if let Ok(stats) = serde_json::to_value(&s) {
                let uso = crate::metricas::usage_from_stats(&stats);
                mem_mb = crate::metricas::round_casas(
                    uso["memory_bytes"].as_f64().unwrap_or(0.0) / (1024.0 * 1024.0),
                    1,
                );
                cpu_pct = uso["cpu_percent"].as_f64().unwrap_or(0.0);
            }
        }
    }
    let mut networks: Vec<String> = attrs["NetworkSettings"]["Networks"]
        .as_object()
        .map(|m| m.keys().cloned().collect())
        .unwrap_or_default();
    networks.sort();
    let mounts: Vec<serde_json::Value> = attrs["Mounts"]
        .as_array()
        .map(|lista| lista.iter().map(|m| m["Destination"].clone()).collect())
        .unwrap_or_default();
    Ok(json!({
        "name": attrs["Name"].as_str().unwrap_or("").trim_start_matches('/'),
        "status": status,
        "cpu_percent": cpu_pct,
        "memory_mb": mem_mb,
        "image": attrs["Config"]["Image"].as_str().unwrap_or(""),
        "networks": networks,
        "mounts": mounts,
        "labels": if attrs["Config"]["Labels"].is_object() { attrs["Config"]["Labels"].clone() } else { json!({}) },
    }))
}
