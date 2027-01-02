//! Demo pública do VerticeLab — um binário, quatro modos:
//! `host` (Docker fictício + /proc simulado), `gateway` (porta pública com
//! limite e bloqueios), `seed-db` e `seed-api` (dados de exemplo).
//! Ver demo/README.md para o desenho de isolamento.
//!
//! VerticeLab public demo — one binary, four modes:
//! `host` (fictional Docker + simulated /proc), `gateway` (public door with
//! rate limit and blocks), `seed-db` and `seed-api` (example data).
//! See demo/README.md for the isolation design.

mod data;
mod gateway;
mod host;
mod http;
mod seed;

use std::path::PathBuf;
use std::sync::Arc;

fn env_or(key: &str, default: &str) -> String {
    std::env::var(key).unwrap_or_else(|_| default.to_string())
}

fn main() {
    let mode = std::env::args().nth(1).unwrap_or_default();
    let result = match mode.as_str() {
        "host" => {
            let bind = env_or("DEMO_HOST_BIND", "0.0.0.0:2375");
            host::FakeFs::from_env().spawn();
            let fake = Arc::new(host::Host::new());
            println!("[demo] host fictício {} ouvindo em {bind}", data::HOSTNAME);
            http::serve(&bind, move |req| fake.handle(req)).map_err(|e| e.to_string())
        }
        "gateway" => {
            let bind = env_or("DEMO_GATEWAY_BIND", "0.0.0.0:8080");
            let panel = env_or("DEMO_PANEL", "panel:8000");
            let gateway = Arc::new(gateway::Gateway::new(panel.clone()));
            println!("[demo] gateway ouvindo em {bind}, painel em {panel}");
            http::serve(&bind, move |req| gateway.handle(req)).map_err(|e| e.to_string())
        }
        "seed-db" => {
            let data_dir = PathBuf::from(env_or("VERTICELAB_DATA_DIR", "/var/lib/verticelab"));
            let infra_dir = PathBuf::from(env_or("DEMO_INFRA_DIR", "/demo-infra"));
            seed::seed_db(&data_dir, &infra_dir)
        }
        "seed-api" => {
            let panel = env_or("DEMO_PANEL", "panel:8000");
            seed::seed_api(&panel)
        }
        "healthcheck" => {
            // verticelab-demo healthcheck <host:porta> <caminho>
            let target = std::env::args().nth(2).unwrap_or_else(|| "127.0.0.1:8080".into());
            let path = std::env::args().nth(3).unwrap_or_else(|| "/health".into());
            match http::request(&target, "GET", &path, &[], &[]) {
                Ok(resp) if resp.status == 200 => Ok(()),
                Ok(resp) => Err(format!("healthcheck HTTP {}", resp.status)),
                Err(e) => Err(format!("healthcheck: {e}")),
            }
        }
        _ => Err("uso: verticelab-demo <host|gateway|seed-db|seed-api|healthcheck>".into()),
    };
    if let Err(error) = result {
        eprintln!("[demo] erro: {error}");
        std::process::exit(1);
    }
}
