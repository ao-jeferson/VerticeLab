//! Dados fictícios da demo: um homelab inventado, claramente de exemplo (.example).
//! Fictional demo data: an invented homelab, clearly an example (.example).

use serde_json::{json, Value};

pub const HOSTNAME: &str = "casa-demo";
pub const CPU_MODEL: &str = "AMD Ryzen 5 5600G (demo)";
pub const CPU_CORES: u64 = 6;
pub const MEM_TOTAL_KB: u64 = 16 * 1024 * 1024;
pub const DISK_DEVICE: &str = "nvme0n1";
pub const DISK_MODEL: &str = "SSD NVMe 1 TB (demo)";
pub const DISK_SIZE_BYTES: u64 = 1_000_204_886_016;
pub const DADOS_SIZE_BYTES: u64 = 4_000_787_030_016;

#[derive(Debug, Clone)]
pub struct FakeContainer {
    pub name: &'static str,
    pub image: &'static str,
    pub project: &'static str,
    pub service: &'static str,
    pub description: &'static str,
    pub host: Option<&'static str>,
    pub port: Option<u16>,
    pub running: bool,
    pub health: Option<&'static str>,
    pub restart: &'static str,
    pub exit_code: i64,
    pub cpu_base: f64,
    pub mem_mb: f64,
    pub uptime_hours: f64,
    pub mounts: &'static [&'static str],
    pub log_lines: &'static [&'static str],
}

pub fn containers() -> Vec<FakeContainer> {
    vec![
        FakeContainer {
            name: "verticelab-ui", image: "ghcr.io/ao-jeferson/verticelab-panel:prod",
            project: "verticelab", service: "verticelab-ui",
            description: "Painel do VerticeLab (demo)",
            host: Some("vertice.casa.example"), port: Some(8000),
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 2.0, mem_mb: 180.0, uptime_hours: 240.0,
            mounts: &["/var/lib/verticelab"],
            log_lines: &["INFO: Uvicorn running on http://0.0.0.0:8000", "[alertas] ciclo ok, 1 alerta ativo"],
        },
        FakeContainer {
            name: "verticelab-traefik", image: "traefik:v3.6",
            project: "verticelab", service: "traefik",
            description: "Proxy reverso e rotas dos apps (demo)",
            host: None, port: None,
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 0.6, mem_mb: 64.0, uptime_hours: 240.0,
            mounts: &["/letsencrypt"],
            log_lines: &["Configuration loaded from flags.", "Starting provider *docker.Provider"],
        },
        FakeContainer {
            name: "verticelab-komodo-core", image: "ghcr.io/moghtech/komodo-core:1.19.5",
            project: "verticelab", service: "komodo-core",
            description: "Deploy dos apps via GitOps (demo)",
            host: Some("komodo.casa.example"), port: Some(9120),
            running: true, health: None, restart: "unless-stopped", exit_code: 0,
            cpu_base: 1.2, mem_mb: 140.0, uptime_hours: 240.0,
            mounts: &[],
            log_lines: &["Komodo Core started", "Resource sync finished: 10 stacks"],
        },
        FakeContainer {
            name: "verticelab-kopia", image: "kopia/kopia:0.23.1",
            project: "verticelab", service: "kopia",
            description: "Backups deduplicados (demo)",
            host: Some("kopia.casa.example"), port: Some(51515),
            running: true, health: None, restart: "unless-stopped", exit_code: 0,
            cpu_base: 0.4, mem_mb: 96.0, uptime_hours: 240.0,
            mounts: &["/app/backups", "/data/stacks"],
            log_lines: &["Server listening on 0.0.0.0:51515", "Snapshot of /data/stacks finished"],
        },
        FakeContainer {
            name: "jellyfin", image: "jellyfin/jellyfin:10.10.7",
            project: "jellyfin", service: "jellyfin",
            description: "Filmes e séries da família",
            host: Some("jellyfin.casa.example"), port: Some(8096),
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 8.0, mem_mb: 720.0, uptime_hours: 96.0,
            mounts: &["/config", "/media/filmes", "/media/series"],
            log_lines: &[
                "Jellyfin version 10.10.7 starting",
                "Library scan finished: 412 filmes, 38 séries",
                "Playback started: Filme de exemplo (demo)",
            ],
        },
        FakeContainer {
            name: "immich-server", image: "ghcr.io/immich-app/immich-server:v1.118.2",
            project: "immich", service: "immich-server",
            description: "Fotos do celular com backup automático",
            host: Some("fotos.casa.example"), port: Some(2283),
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 5.0, mem_mb: 640.0, uptime_hours: 96.0,
            mounts: &["/usr/src/app/upload"],
            log_lines: &["Immich Server is listening on port 2283", "Backup do celular concluído: 128 fotos"],
        },
        FakeContainer {
            name: "immich-postgres", image: "postgres:16-alpine",
            project: "immich", service: "database",
            description: "Banco de dados do Immich",
            host: None, port: None,
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 1.0, mem_mb: 210.0, uptime_hours: 96.0,
            mounts: &["/var/lib/postgresql/data"],
            log_lines: &["database system is ready to accept connections"],
        },
        FakeContainer {
            name: "immich-redis", image: "redis:7-alpine",
            project: "immich", service: "redis",
            description: "Cache e fila do Immich",
            host: None, port: None,
            running: true, health: None, restart: "unless-stopped", exit_code: 0,
            cpu_base: 0.3, mem_mb: 24.0, uptime_hours: 96.0,
            mounts: &["/data"],
            log_lines: &["Ready to accept connections tcp"],
        },
        FakeContainer {
            name: "nextcloud", image: "nextcloud:30.0.4",
            project: "nextcloud", service: "nextcloud",
            description: "Arquivos, calendário e contatos",
            host: Some("arquivos.casa.example"), port: Some(8080),
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 3.0, mem_mb: 480.0, uptime_hours: 120.0,
            mounts: &["/var/www/html/data"],
            log_lines: &["Apache/2.4 configured -- resuming normal operations", "Cron job finished"],
        },
        FakeContainer {
            name: "nextcloud-db", image: "mariadb:11.4",
            project: "nextcloud", service: "db",
            description: "Banco de dados do Nextcloud",
            host: None, port: None,
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 0.8, mem_mb: 260.0, uptime_hours: 120.0,
            mounts: &["/var/lib/mysql"],
            log_lines: &["mysqld: ready for connections"],
        },
        FakeContainer {
            name: "home-assistant", image: "ghcr.io/home-assistant/home-assistant:2026.12.1",
            project: "home-assistant", service: "home-assistant",
            description: "Automação da casa: luzes, sensores e alarmes",
            host: Some("casa.casa.example"), port: Some(8123),
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 4.0, mem_mb: 560.0, uptime_hours: 72.0,
            mounts: &["/config"],
            log_lines: &["Home Assistant initialized", "Automation 'Boa noite' triggered"],
        },
        FakeContainer {
            name: "pihole", image: "pihole/pihole:2026.01.0",
            project: "pihole", service: "pihole",
            description: "DNS que bloqueia anúncios na rede toda",
            host: Some("pihole.casa.example"), port: Some(8081),
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 0.5, mem_mb: 88.0, uptime_hours: 240.0,
            mounts: &["/etc/pihole"],
            log_lines: &["FTL started", "Gravity updated: 142031 domínios bloqueados"],
        },
        FakeContainer {
            name: "vaultwarden", image: "vaultwarden/server:1.32.7",
            project: "vaultwarden", service: "vaultwarden",
            description: "Gerenciador de senhas da família",
            host: Some("senhas.casa.example"), port: Some(8222),
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 0.4, mem_mb: 72.0, uptime_hours: 240.0,
            mounts: &["/data"],
            log_lines: &["Vaultwarden is running", "Rocket has launched"],
        },
        FakeContainer {
            name: "grafana", image: "grafana/grafana:11.4.0",
            project: "grafana", service: "grafana",
            description: "Gráficos de consumo de energia e rede",
            host: Some("grafana.casa.example"), port: Some(3000),
            running: true, health: None, restart: "unless-stopped", exit_code: 0,
            cpu_base: 1.5, mem_mb: 190.0, uptime_hours: 168.0,
            mounts: &["/var/lib/grafana"],
            log_lines: &["HTTP Server Listen", "Alert rule evaluated: energia alta"],
        },
        FakeContainer {
            name: "prometheus", image: "prom/prometheus:v3.0.1",
            project: "grafana", service: "prometheus",
            description: "Coleta de métricas dos serviços",
            host: None, port: Some(9090),
            running: true, health: None, restart: "unless-stopped", exit_code: 0,
            cpu_base: 1.1, mem_mb: 230.0, uptime_hours: 168.0,
            mounts: &["/prometheus"],
            log_lines: &["Server is ready to receive web requests"],
        },
        FakeContainer {
            name: "paperless-ngx", image: "ghcr.io/paperless-ngx/paperless-ngx:2.14.7",
            project: "paperless-ngx", service: "paperless-ngx",
            description: "Documentos digitalizados com busca",
            host: Some("documentos.casa.example"), port: Some(8000),
            running: true, health: Some("healthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 2.2, mem_mb: 410.0, uptime_hours: 48.0,
            mounts: &["/usr/src/paperless/data", "/usr/src/paperless/media"],
            log_lines: &["Paperless-ngx webserver starting", "Documento consumido: conta-de-luz.pdf"],
        },
        FakeContainer {
            name: "navidrome", image: "deluan/navidrome:0.54.5",
            project: "navidrome", service: "navidrome",
            description: "Música da coleção pessoal",
            host: Some("musica.casa.example"), port: Some(4533),
            running: true, health: Some("unhealthy"), restart: "unless-stopped", exit_code: 0,
            cpu_base: 0.9, mem_mb: 130.0, uptime_hours: 30.0,
            mounts: &["/data", "/music"],
            log_lines: &["Navidrome server starting", "WARN scanner: pasta /music demorou a responder"],
        },
        FakeContainer {
            name: "qbittorrent", image: "linuxserver/qbittorrent:5.0.3",
            project: "qbittorrent", service: "qbittorrent",
            description: "Downloads (parado na demo para mostrar o alerta)",
            host: Some("downloads.casa.example"), port: Some(8082),
            running: false, health: None, restart: "unless-stopped", exit_code: 0,
            cpu_base: 0.0, mem_mb: 0.0, uptime_hours: 0.0,
            mounts: &["/config", "/downloads"],
            log_lines: &["qBittorrent is shutting down", "Web UI stopped"],
        },
        FakeContainer {
            name: "backup-diario", image: "alpine:3.20",
            project: "backup", service: "backup-diario",
            description: "Tarefa diária de backup (terminou com sucesso)",
            host: None, port: None,
            running: false, health: None, restart: "no", exit_code: 0,
            cpu_base: 0.0, mem_mb: 0.0, uptime_hours: 0.0,
            mounts: &["/origem", "/destino"],
            log_lines: &["backup concluído: 1,2 GB copiados", "exit 0"],
        },
    ]
}

pub fn stack_names() -> Vec<&'static str> {
    vec![
        "jellyfin", "immich", "nextcloud", "home-assistant", "pihole", "vaultwarden",
        "grafana", "paperless-ngx", "navidrome", "qbittorrent",
    ]
}

/// Uso fictício por volume: (total, usado, disponível) em bytes.
/// Fictional per-volume usage: (total, used, available) in bytes.
pub fn volume_usage(mount: &str) -> Option<(u64, u64, u64)> {
    let gib = 1024u64 * 1024 * 1024;
    match mount {
        "/" => Some((DISK_SIZE_BYTES, 412 * gib, DISK_SIZE_BYTES - 412 * gib - 20 * gib)),
        "/srv/dados" => Some((DADOS_SIZE_BYTES, 2_610 * gib, DADOS_SIZE_BYTES - 2_610 * gib)),
        _ => None,
    }
}

pub fn smart_json(device: &str) -> Value {
    if device.contains("sda") {
        json!({
            "smartctl": {"version": [7, 4], "exit_status": 0},
            "model_name": "HD 4 TB (demo)",
            "serial_number": "DEMO00000001",
            "firmware_version": "DEMO1.0",
            "smart_support": {"available": true, "enabled": true},
            "smart_status": {"passed": true},
            "temperature": {"current": 34},
            "power_on_time": {"hours": 18240},
            "ata_smart_attributes": {"table": [
                {"id": 5, "raw": {"value": 0}},
                {"id": 9, "raw": {"value": 18240}},
                {"id": 194, "raw": {"value": 34}},
                {"id": 197, "raw": {"value": 0}}
            ]},
            "ata_smart_data": {
                "capabilities": {"self_tests_supported": true},
                "self_test": {"status": {"value": 0, "remaining_percent": 0}}
            }
        })
    } else {
        json!({
            "smartctl": {"version": [7, 4], "exit_status": 0},
            "model_name": DISK_MODEL,
            "serial_number": "DEMO00000002",
            "firmware_version": "DEMO2.0",
            "smart_status": {"passed": true},
            "temperature": {"current": 41},
            "power_on_time": {"hours": 9640},
            "nvme_smart_health_information_log": {
                "critical_warning": 0,
                "temperature": 41,
                "available_spare": 100,
                "percentage_used": 7,
                "data_units_read": 482_000_000u64,
                "data_units_written": 391_000_000u64,
                "power_on_hours": 9640,
                "unsafe_shutdowns": 3,
                "media_errors": 0
            },
            "nvme_optional_admin_commands": {"self_test": true},
            "nvme_self_test_log": {"table": [
                {"self_test_result": {"value": 0, "string": "Completed without error"}, "power_on_hours": 9600}
            ]}
        })
    }
}
