//! Gateway público da demo: único serviço exposto ao Traefik.
//! Limita pedidos por IP, bloqueia o que uma conta pública nunca deve fazer
//! (trocar a senha da conta compartilhada, ligar 2FA, recuperar conta, mexer
//! no assistente de instalação, integrações com segredo, terminal) e repassa
//! o resto ao painel, que fica numa rede interna sem saída.
//!
//! Public demo gateway: the only service exposed to Traefik.
//! It rate-limits per IP, blocks what a public account must never do
//! (change the shared account password, enable 2FA, recover the account,
//! touch the setup wizard, secret integrations, terminal) and proxies the
//! rest to the panel, which sits on an internal network with no egress.

use crate::http::{self, Request, Response};
use serde_json::json;
use std::collections::HashMap;
use std::sync::Mutex;
use std::time::Instant;

const BLOCKED_DETAIL: &str =
    "Demo pública: esta ação está desligada para a conta compartilhada. / Public demo: this action is disabled for the shared account.";

/// Widgets que buscam URL no servidor (SSRF) ou guardam segredo: fora da demo.
/// Widgets that fetch a URL server-side (SSRF) or store a secret: not in the demo.
const BLOCKED_WIDGET_KINDS: &[&str] = &[
    "weather", "feed", "minecraft", "trello", "uptime-kuma", "calendar", "github",
    "rates", "vikunja", "image", "qrcode",
];

pub fn blocked(req: &Request) -> bool {
    let path = req.path.as_str();
    let write = matches!(req.method.as_str(), "POST" | "PUT" | "PATCH" | "DELETE");
    if path.starts_with("/ws/") {
        return true;
    }
    if !write {
        return false;
    }
    if path.starts_with("/api/setup/") {
        return true;
    }
    if path == "/api/auth/password"
        || path.starts_with("/api/auth/totp/")
        || path.starts_with("/api/auth/recover/")
    {
        return true;
    }
    if path.starts_with("/api/home-integrations") {
        return true;
    }
    if req.method == "POST" && path == "/api/widgets" {
        if let Ok(body) = serde_json::from_slice::<serde_json::Value>(&req.body) {
            if let Some(kind) = body["kind"].as_str() {
                return BLOCKED_WIDGET_KINDS.contains(&kind);
            }
        }
    }
    false
}

struct Bucket {
    tokens: f64,
    updated: Instant,
}

pub struct RateLimiter {
    buckets: Mutex<HashMap<String, Bucket>>,
    capacity: f64,
    refill_per_sec: f64,
}

impl RateLimiter {
    pub fn new(capacity: f64, refill_per_sec: f64) -> Self {
        Self {
            buckets: Mutex::new(HashMap::new()),
            capacity,
            refill_per_sec,
        }
    }

    pub fn allow(&self, key: &str) -> bool {
        let now = Instant::now();
        let mut buckets = self.buckets.lock().unwrap();
        if buckets.len() > 10_000 {
            buckets.retain(|_, b| now.duration_since(b.updated).as_secs() < 600);
        }
        let bucket = buckets.entry(key.to_string()).or_insert(Bucket {
            tokens: self.capacity,
            updated: now,
        });
        let elapsed = now.duration_since(bucket.updated).as_secs_f64();
        bucket.tokens = (bucket.tokens + elapsed * self.refill_per_sec).min(self.capacity);
        bucket.updated = now;
        if bucket.tokens >= 1.0 {
            bucket.tokens -= 1.0;
            true
        } else {
            false
        }
    }
}

pub struct Gateway {
    panel: String,
    general: RateLimiter,
    login: RateLimiter,
}

impl Gateway {
    pub fn new(panel: String) -> Self {
        Self {
            panel,
            // Painel consulta várias rotas a cada poucos segundos.
            general: RateLimiter::new(240.0, 8.0),
            login: RateLimiter::new(20.0, 20.0 / 60.0),
        }
    }

    fn client_ip(&self, req: &Request) -> String {
        // Atrás do túnel Cloudflare + Traefik: CF-Connecting-IP é o visitante.
        // Behind the Cloudflare tunnel + Traefik: CF-Connecting-IP is the visitor.
        req.header("cf-connecting-ip")
            .or_else(|| req.header("x-forwarded-for").and_then(|v| v.split(',').next()))
            .map(|v| v.trim().to_string())
            .filter(|v| !v.is_empty())
            .unwrap_or_else(|| req.peer_ip.clone())
    }

    pub fn handle(&self, req: &Request) -> Response {
        if req.path == "/health" {
            return Response::json(200, json!({"status": "ok", "demo": true}));
        }
        let ip = self.client_ip(req);
        if req.method == "POST" && req.path == "/api/auth/login" && !self.login.allow(&ip) {
            return too_many();
        }
        if !self.general.allow(&ip) {
            return too_many();
        }
        if blocked(req) {
            return Response::json(403, json!({"detail": BLOCKED_DETAIL}));
        }
        let target = if req.query.is_empty() {
            req.path.clone()
        } else {
            format!("{}?{}", req.path, req.query)
        };
        let mut headers: Vec<(String, String)> = req
            .headers
            .iter()
            .filter(|(k, _)| {
                !k.eq_ignore_ascii_case("cf-connecting-ip")
                    && !k.eq_ignore_ascii_case("x-forwarded-for")
                    && !k.eq_ignore_ascii_case("x-forwarded-host")
                    && !k.eq_ignore_ascii_case("x-forwarded-proto")
            })
            .cloned()
            .collect();
        headers.push(("X-Forwarded-For".into(), ip));
        headers.push(("X-Forwarded-Proto".into(), "https".into()));
        match http::request(&self.panel, &req.method, &target, &headers, &req.body) {
            Ok(mut resp) => {
                resp.headers
                    .push(("X-Robots-Tag".into(), "noindex, nofollow".into()));
                if req.path.starts_with("/api/") {
                    resp.headers
                        .push(("Cache-Control".into(), "no-store".into()));
                }
                resp
            }
            Err(_) => Response::json(
                502,
                json!({"detail": "A demo está reiniciando; tente de novo em instantes. / The demo is restarting; try again shortly."}),
            ),
        }
    }
}

fn too_many() -> Response {
    let mut resp = Response::json(
        429,
        json!({"detail": "Muitos pedidos; aguarde um pouco. / Too many requests; please wait a bit."}),
    );
    resp.headers.push(("Retry-After".into(), "30".into()));
    resp
}

#[cfg(test)]
mod tests {
    use super::*;

    fn req(method: &str, path: &str, body: &[u8]) -> Request {
        Request {
            method: method.into(),
            path: path.into(),
            query: String::new(),
            headers: Vec::new(),
            body: body.to_vec(),
            peer_ip: "203.0.113.7".into(),
        }
    }

    #[test]
    fn bloqueia_conta_compartilhada() {
        assert!(blocked(&req("POST", "/api/auth/password", b"")));
        assert!(blocked(&req("POST", "/api/auth/totp/enable", b"")));
        assert!(blocked(&req("POST", "/api/auth/recover/request", b"")));
        assert!(blocked(&req("POST", "/api/setup/account", b"")));
        assert!(blocked(&req("POST", "/api/setup/reset", b"")));
        assert!(blocked(&req("POST", "/api/home-integrations/x/test", b"")));
        assert!(blocked(&req("GET", "/ws/terminal/web", b"")));
        assert!(blocked(&req("POST", "/api/widgets", br#"{"kind":"feed"}"#)));
    }

    #[test]
    fn libera_uso_normal_da_demo() {
        assert!(!blocked(&req("POST", "/api/auth/login", b"")));
        assert!(!blocked(&req("GET", "/api/containers", b"")));
        assert!(!blocked(&req("GET", "/api/setup/status", b"")));
        assert!(!blocked(&req("POST", "/api/widgets", br#"{"kind":"notes"}"#)));
        assert!(!blocked(&req("PUT", "/api/widgets/abc/note", b"")));
    }

    #[test]
    fn limite_por_ip() {
        let limiter = RateLimiter::new(3.0, 0.0);
        assert!(limiter.allow("1.2.3.4"));
        assert!(limiter.allow("1.2.3.4"));
        assert!(limiter.allow("1.2.3.4"));
        assert!(!limiter.allow("1.2.3.4"));
        assert!(limiter.allow("5.6.7.8"));
    }
}
