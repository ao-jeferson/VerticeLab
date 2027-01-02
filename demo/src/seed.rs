//! Seed da demo em duas fases:
//! 1. `seed-db`: histórico fictício (alertas encerrados, atividade, séries de
//!    métricas de 7 dias) gravado antes de o painel subir.
//! 2. `seed-api`: conta administradora com senha aleatória descartada, conta
//!    pública `demo` somente leitura e widgets de exemplo, pela API do painel.
//!
//! Demo seed in two phases:
//! 1. `seed-db`: fictional history (closed alerts, activity, 7 days of metric
//!    series) written before the panel starts.
//! 2. `seed-api`: admin account with a discarded random password, the public
//!    read-only `demo` account and example widgets, through the panel API.

use crate::host::now_unix;
use crate::http::{self, Response};
use serde_json::{json, Value};
use std::path::Path;

pub const DEMO_USER: &str = "demo";
pub const DEMO_PASSWORD: &str = "demo1234";

// ---------- fase 1: histórico / phase 1: history ----------

fn hash_password(password: &str) -> String {
    // Mesmo formato do painel (app/auth.py): scrypt$n$r$p$salt$digest em base64.
    // Same format as the panel (app/auth.py): scrypt$n$r$p$salt$digest in base64.
    use base64::{engine::general_purpose::STANDARD, Engine};
    let mut salt = [0u8; 16];
    if let Ok(mut file) = std::fs::File::open("/dev/urandom") {
        use std::io::Read;
        let _ = file.read_exact(&mut salt);
    }
    let params = scrypt::Params::new(14, 8, 1, 64).expect("parâmetros scrypt");
    let mut digest = [0u8; 64];
    scrypt::scrypt(password.as_bytes(), &salt, &params, &mut digest).expect("scrypt");
    format!(
        "scrypt$16384$8$1${}${}",
        STANDARD.encode(salt),
        STANDARD.encode(digest)
    )
}

fn seed_accounts(data_dir: &Path, infra_dir: &Path) -> Result<(), String> {
    // Contas e marca de instalação nascem aqui, antes do painel: o assistente
    // de primeiro uso nunca aparece na demo, e o administrador tem senha
    // aleatória descartada (só o hash fica gravado).
    // Accounts and the installed mark are born here, before the panel: the
    // first-run wizard never shows in the demo, and the admin password is
    // random and discarded (only the hash is stored).
    let auth_file = data_dir.join("auth.json");
    if !auth_file.exists() {
        let now = now_unix() as i64;
        let store = json!({
            "users": {
                "admin-demo": {
                    "password": hash_password(&random_password()),
                    "role": "admin",
                    "must_change_password": false,
                    "created_at": now,
                    "language": "pt-BR"
                },
                DEMO_USER: {
                    "password": hash_password(DEMO_PASSWORD),
                    "role": "user",
                    "must_change_password": false,
                    "created_at": now + 1,
                    "language": "pt-BR"
                }
            }
        });
        std::fs::write(&auth_file, serde_json::to_string_pretty(&store).unwrap())
            .map_err(|e| e.to_string())?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let _ = std::fs::set_permissions(&auth_file, std::fs::Permissions::from_mode(0o600));
        }
    }
    std::fs::create_dir_all(infra_dir.join("kopia")).map_err(|e| e.to_string())?;
    let env_file = infra_dir.join(".env");
    if !env_file.exists() {
        let installed_at = crate::host::rfc3339(now_unix());
        std::fs::write(
            &env_file,
            format!(
                "# Demo pública do VerticeLab: valores fictícios, sem segredo real.\n\
                 VERTICELAB_INSTALLED_AT={installed_at}\nDOMAIN=\nLAN_IP=\n"
            ),
        )
        .map_err(|e| e.to_string())?;
    }
    Ok(())
}

pub fn seed_db(data_dir: &Path, infra_dir: &Path) -> Result<(), String> {
    std::fs::create_dir_all(data_dir).map_err(|e| e.to_string())?;
    seed_accounts(data_dir, infra_dir)?;
    let db_path = data_dir.join("history.db");
    let mut conn = rusqlite::Connection::open(&db_path).map_err(|e| e.to_string())?;
    conn.execute_batch(
        "CREATE TABLE IF NOT EXISTS activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);
         CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT NOT NULL, kind TEXT NOT NULL, app TEXT NOT NULL, text TEXT NOT NULL,
            started INTEGER NOT NULL, ended INTEGER, notified INTEGER,
            hidden INTEGER NOT NULL DEFAULT 0);
         CREATE TABLE IF NOT EXISTS series (
            id INTEGER PRIMARY KEY, scope TEXT NOT NULL, metric TEXT NOT NULL,
            UNIQUE (scope, metric));
         CREATE TABLE IF NOT EXISTS samples (
            series INTEGER NOT NULL, ts INTEGER NOT NULL, secs REAL NOT NULL,
            lo REAL NOT NULL, total REAL NOT NULL, hi REAL NOT NULL,
            PRIMARY KEY (series, ts)) WITHOUT ROWID;",
    )
    .map_err(|e| e.to_string())?;

    // Alertas da demo aparecem sem a espera padrão de 3 minutos.
    // Demo alerts show without the default 3-minute wait.
    let alerts_settings = data_dir.join("alerts.json");
    if !alerts_settings.exists() {
        let _ = std::fs::write(&alerts_settings, "{\"wait_minutes\": 0}\n");
    }

    let now = now_unix() as i64;
    let tx = conn.transaction().map_err(|e| e.to_string())?;

    // Alertas já encerrados: os ativos nascem das condições do host fictício
    // (qbittorrent parado, navidrome sem responder à saúde).
    // Already-closed alerts: active ones come from the fake host conditions
    // (qbittorrent stopped, navidrome failing its health check).
    let alerts: [(&str, &str, &str, &str, i64, i64); 4] = [
        ("disk:/srv/dados", "disk", "", "Disco /srv/dados em 82% (demo)", now - 5 * 86400, now - 5 * 86400 + 5400),
        ("memory", "memory", "", "Memória em 91% por 10 min (demo)", now - 3 * 86400, now - 3 * 86400 + 1800),
        ("app:jellyfin", "app", "jellyfin", "jellyfin parado (demo)", now - 2 * 86400, now - 2 * 86400 + 900),
        ("temp:cpu", "temp", "", "CPU a 84 °C (demo)", now - 86400, now - 86400 + 2400),
    ];
    for (key, kind, app, text, started, ended) in alerts {
        tx.execute(
            "INSERT INTO alerts (key, kind, app, text, started, ended, notified, hidden)
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, 1, 0)",
            rusqlite::params![key, kind, app, text, started, ended],
        )
        .map_err(|e| e.to_string())?;
    }

    let activity: [(&str, &str, i64); 6] = [
        ("publicar", "publicar jellyfin: imagem atualizada (demo)", now - 4 * 86400),
        ("backup", "Backup concluído: 1,2 GB (demo)", now - 3 * 86400),
        ("container", "immich-server reiniciado (demo)", now - 2 * 86400),
        ("publicar", "publicar nextcloud: imagem atualizada (demo)", now - 86400),
        ("sistema", "Atualização do sistema aplicada (demo)", now - 12 * 3600),
        ("backup", "Backup concluído: 1,3 GB (demo)", now - 6 * 3600),
    ];
    for (action, detail, ts) in activity {
        tx.execute(
            "INSERT INTO activity (ts, action, detail) VALUES (?1, ?2, ?3)",
            rusqlite::params![ts, action, detail],
        )
        .map_err(|e| e.to_string())?;
    }

    // Séries de 7 dias, blocos de 1 h: host + apps principais.
    // 7 days of series, 1 h buckets: host plus the main apps.
    let scopes: [(&str, &[(&str, f64, f64)]); 4] = [
        ("", &[("cpu", 24.0, 14.0), ("memory", 52.0, 8.0), ("temp", 55.0, 6.0),
               ("rx", 125_000.0, 90_000.0), ("tx", 68_000.0, 45_000.0)]),
        ("jellyfin", &[("cpu", 8.0, 7.0), ("memory", 720.0 * 1024.0 * 1024.0, 90.0 * 1024.0 * 1024.0)]),
        ("immich", &[("cpu", 5.0, 4.0), ("memory", 640.0 * 1024.0 * 1024.0, 70.0 * 1024.0 * 1024.0)]),
        ("nextcloud", &[("cpu", 3.0, 2.0), ("memory", 480.0 * 1024.0 * 1024.0, 50.0 * 1024.0 * 1024.0)]),
    ];
    for (scope, metrics) in scopes {
        for (metric, base, swing) in metrics {
            tx.execute(
                "INSERT OR IGNORE INTO series (scope, metric) VALUES (?1, ?2)",
                rusqlite::params![scope, metric],
            )
            .map_err(|e| e.to_string())?;
            let series_id: i64 = tx
                .query_row(
                    "SELECT id FROM series WHERE scope = ?1 AND metric = ?2",
                    rusqlite::params![scope, metric],
                    |row| row.get(0),
                )
                .map_err(|e| e.to_string())?;
            for hour in 0..(7 * 24) {
                let ts = (now / 3600 - hour) * 3600;
                let phase = (hour as f64) / 24.0 * std::f64::consts::TAU;
                let daily = 0.5 + 0.5 * (phase - 1.2).sin();
                let value = (base + swing * (daily - 0.35)).max(base * 0.15);
                tx.execute(
                    "INSERT OR REPLACE INTO samples (series, ts, secs, lo, total, hi)
                     VALUES (?1, ?2, 3600, ?3, ?4, ?5)",
                    rusqlite::params![series_id, ts, value * 0.72, value * 3600.0, value * 1.45],
                )
                .map_err(|e| e.to_string())?;
            }
        }
    }
    tx.commit().map_err(|e| e.to_string())?;
    println!("[demo] histórico fictício gravado em {}", db_path.display());
    Ok(())
}

// ---------- fase 2: contas e widgets pela API / phase 2: accounts and widgets via API ----------

struct Client {
    panel: String,
    cookie: String,
}

impl Client {
    fn call(&mut self, method: &str, path: &str, body: Option<Value>) -> Result<Response, String> {
        let payload = body.map(|b| serde_json::to_vec(&b).unwrap_or_default()).unwrap_or_default();
        let mut headers = vec![("Content-Type".to_string(), "application/json".to_string())];
        if !self.cookie.is_empty() {
            headers.push(("Cookie".into(), self.cookie.clone()));
        }
        let resp = http::request(&self.panel, method, path, &headers, &payload)
            .map_err(|e| format!("{method} {path}: {e}"))?;
        for (k, v) in &resp.headers {
            if k.eq_ignore_ascii_case("set-cookie") {
                if let Some(pair) = v.split(';').next() {
                    self.cookie = pair.trim().to_string();
                }
            }
        }
        Ok(resp)
    }

    fn json(&mut self, method: &str, path: &str, body: Option<Value>) -> Result<(u16, Value), String> {
        let resp = self.call(method, path, body)?;
        let value = serde_json::from_slice(&resp.body).unwrap_or(json!({}));
        Ok((resp.status, value))
    }
}

fn random_password() -> String {
    // Senha do administrador da demo: aleatória e descartada, ninguém entra com ela.
    // Demo admin password: random and discarded, nobody logs in with it.
    let mut bytes = [0u8; 24];
    if let Ok(mut file) = std::fs::File::open("/dev/urandom") {
        use std::io::Read;
        let _ = file.read_exact(&mut bytes);
    }
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

pub fn seed_api(panel: &str) -> Result<(), String> {
    let mut client = Client { panel: panel.to_string(), cookie: String::new() };

    // Espera o painel responder (até ~2 min).
    let mut ready = false;
    for _ in 0..60 {
        if let Ok((status, _)) = client.json("GET", "/api/health", None) {
            if status == 200 {
                ready = true;
                break;
            }
        }
        std::thread::sleep(std::time::Duration::from_secs(2));
    }
    if !ready {
        return Err("painel não respondeu em /api/health".into());
    }

    // Entra como demo para deixar os widgets da conta pública prontos.
    let (code, _) = client.json(
        "POST",
        "/api/auth/login",
        Some(json!({"username": DEMO_USER, "password": DEMO_PASSWORD})),
    )?;
    if code != 200 {
        return Err(format!("login da conta pública falhou: HTTP {code}"));
    }
    let (_, existing) = client.json("GET", "/api/widgets", None)?;
    if existing["widgets"].as_array().map(|w| !w.is_empty()).unwrap_or(false) {
        println!("[demo] widgets já existem; seed da API pulado");
        return Ok(());
    }

    let note_text = "Esta é a demo pública do VerticeLab: um homelab fictício (casa-demo), \
        com apps, containers, alertas e gráficos de exemplo. Nada aqui é o servidor real.\n\n\
        A conta demo é somente leitura para a infraestrutura; você pode mexer nos widgets \
        e no layout. Tudo volta ao estado inicial a cada 6 horas.\n\n\
        This is the VerticeLab public demo: a fictional homelab (casa-demo) with example \
        apps, containers, alerts and charts. Nothing here is the real server. The demo \
        account is read-only for infrastructure; widgets and layout are yours to play \
        with. Everything resets every 6 hours.";
    let (_, note) = client.json(
        "POST",
        "/api/widgets",
        Some(json!({"kind": "notes", "title": "Demo pública / Public demo"})),
    )?;
    if let Some(id) = note["id"].as_str() {
        let _ = client.json(
            "PUT",
            &format!("/api/widgets/{id}/note"),
            Some(json!({"rev": 0, "title": "Demo pública / Public demo", "text": note_text})),
        );
        let _ = client.json(
            "PUT",
            &format!("/api/widgets/{id}/span"),
            Some(json!({"span": 2})),
        );
    }

    let (_, tasks) = client.json(
        "POST",
        "/api/widgets",
        Some(json!({"kind": "tasks", "title": "Para explorar / To explore"})),
    )?;
    if let Some(id) = tasks["id"].as_str() {
        let _ = client.json(
            "PUT",
            &format!("/api/widgets/{id}/tasks"),
            Some(json!({"items": [
                {"id": "t1", "text": "Visão Geral: host, containers e alertas", "done": false},
                {"id": "t2", "text": "Apps: Jellyfin, Immich, Nextcloud…", "done": false},
                {"id": "t3", "text": "Loja: catálogo de apps instaláveis", "done": false},
                {"id": "t4", "text": "Início: widgets e layout", "done": false}
            ]})),
        );
    }

    for (kind, title, target) in [
        ("clock", "", ""),
        ("container", "Jellyfin", "jellyfin"),
        ("alerts", "Alertas recentes", ""),
        ("link", "VerticeLab no GitHub", "https://github.com/ao-jeferson/VerticeLab"),
    ] {
        let _ = client.json(
            "POST",
            "/api/widgets",
            Some(json!({"kind": kind, "title": title, "target": target})),
        );
    }

    println!("[demo] conta pública pronta: {DEMO_USER} (somente leitura)");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn seed_db_grava_historico() {
        let dir = std::env::temp_dir().join(format!("verticelab-demo-seed-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        seed_db(&dir, &dir.join("infra")).expect("seed-db");
        let conn = rusqlite::Connection::open(dir.join("history.db")).unwrap();
        let alerts: i64 = conn
            .query_row("SELECT count(*) FROM alerts WHERE ended IS NOT NULL", [], |r| r.get(0))
            .unwrap();
        assert_eq!(alerts, 4);
        let samples: i64 = conn
            .query_row("SELECT count(*) FROM samples", [], |r| r.get(0))
            .unwrap();
        assert!(samples > 1000, "amostras: {samples}");
        let _ = std::fs::remove_dir_all(&dir);
    }
}
