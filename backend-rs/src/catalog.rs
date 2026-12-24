//! Catálogo de apps (índice selfh.st), com as mesmas regras de app/main.py.

use serde::Serialize;
use serde_json::{json, Value};
use std::{collections::{HashMap, HashSet}, fs, path::Path};

/// Apps em destaque: imagem e porta padrão (mesmo FEATURED_DEFAULTS do Python).
const FEATURED: &[(&str, &str, u16)] = &[
    ("jellyfin", "lscr.io/linuxserver/jellyfin:latest", 8096),
    ("nextcloud", "nextcloud:latest", 80),
    ("vaultwarden", "vaultwarden/server:latest", 80),
    ("paperless-ngx", "ghcr.io/paperless-ngx/paperless-ngx:latest", 8000),
    ("uptime-kuma", "louislam/uptime-kuma:1", 3001),
    ("it-tools", "corentinth/it-tools:latest", 80),
    ("homepage", "ghcr.io/gethomepage/homepage:latest", 3000),
    ("n8n", "docker.n8n.io/n8nio/n8n:latest", 5678),
];

/// Mesmas regras de CATEGORY_RULES em app/main.py (ordem importa).
const CATEGORY_RULES: &[(&str, &[&str])] = &[
    ("Mídia", &["jellyfin", "plex", "emby", "navidrome", "calibre", "audiobook", "metube", "pinchflat", "immich", "photo", "music", "video", "media", "kavita", "komga"]),
    ("Downloads & *Arr", &["sonarr", "radarr", "lidarr", "readarr", "prowlarr", "bazarr", "qbittorrent", "transmission", "sabnzbd", "nzbget", "seerr", "overseerr", "jellyseerr"]),
    ("IA & LLMs", &["ollama", "open-webui", "libretranslate", "comfyui", "stable-diffusion", "whisper", "localai", "litellm", "ai", "llm"]),
    ("Produtividade", &["nextcloud", "paperless", "joplin", "trilium", "wekan", "planka", "tasks", "note", "wiki", "bookstack", "outline", "affine", "doc", "office", "calendar"]),
    ("Segurança", &["vaultwarden", "bitwarden", "authelia", "authentik", "keycloak", "fail2ban", "crowdsec", "vpn", "wireguard", "tailscale", "auth", "pass"]),
    ("Monitoramento", &["uptime", "grafana", "prometheus", "beszel", "dozzle", "netdata", "glance", "watchyourlan", "monitor", "status", "alert", "speedtest"]),
    ("Rede/DNS", &["traefik", "caddy", "nginx", "pihole", "adguard", "cloudflared", "dns", "proxy", "unbound"]),
    ("Backup & Storage", &["kopia", "restic", "duplicati", "syncthing", "rclone", "filebrowser", "minio", "s3", "nas", "backup"]),
    ("Desenvolvimento & Git", &["gitea", "forgejo", "gitlab", "github", "code-server", "vscode", "jenkins", "drone", "woodpecker", "it-tools", "portainer", "dockge"]),
    ("Banco de Dados", &["postgres", "mariadb", "mysql", "mongo", "redis", "sqlite", "phpmyadmin", "pgadmin", "adminer", "nocodb", "baserow"]),
    ("Automação", &["n8n", "home-assistant", "homeassistant", "node-red", "changedetection", "cron", "komodo", "renovate", "ntfy", "gotify"]),
    ("Utilitários", &["librespeed", "pairdrop", "searxng", "linkwarden", "archivebox", "shlink", "yourls", "stirling-pdf"]),
];

#[derive(Serialize, Clone)]
pub struct CatalogApp {
    pub id: String,
    pub name: String,
    pub category: String,
    pub image: String,
    pub port: u16,
    pub icon: String,
}

pub struct Catalog {
    pub apps: Vec<CatalogApp>,
    index: HashMap<String, (Value, Value)>,
    details: Value,
}

fn categorize(reference: &str, name: &str, tags: &[Value]) -> String {
    let tag_text: Vec<String> = tags.iter().filter_map(|t| t.as_str().map(str::to_string)).collect();
    let text = format!("{reference} {name} {}", tag_text.join(" ")).to_lowercase();
    for (cat, keywords) in CATEGORY_RULES {
        if keywords.iter().any(|k| text.contains(k)) {
            return (*cat).to_string();
        }
    }
    "Outros".into()
}

fn as_text(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Null => String::new(),
        other => other.to_string(),
    }
}

fn is_yes(v: &Value) -> bool {
    let s = as_text(v).trim().to_lowercase();
    matches!(s.as_str(), "y" | "yes" | "true" | "1")
}

fn title_case(s: &str) -> String {
    s.split(' ')
        .map(|w| {
            let mut c = w.chars();
            match c.next() {
                Some(f) => f.to_uppercase().collect::<String>() + &c.as_str().to_lowercase(),
                None => String::new(),
            }
        })
        .collect::<Vec<_>>()
        .join(" ")
}

fn items_of(raw: Value) -> Vec<Value> {
    match raw {
        Value::Array(a) => a,
        Value::Object(mut o) => match o.remove("icons").or_else(|| o.remove("apps")) {
            Some(Value::Array(a)) => a,
            _ => vec![],
        },
        _ => vec![],
    }
}

impl Catalog {
    pub fn load(index_path: &Path, details_path: &Path) -> Self {
        let raw: Value = fs::read_to_string(index_path)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or(Value::Null);
        let items = items_of(raw.clone());

        let mut apps = Vec::new();
        let mut index: HashMap<String, (Value, Value)> = HashMap::new();
        for item in &items {
            // Formatos aceitos: texto, linha posicional do selfh.st e objeto.
            let (reference, name, tags): (String, String, Vec<Value>) = match item {
                Value::String(s) => (s.clone(), title_case(&s.replace('-', " ")), vec![]),
                Value::Array(row) if !row.is_empty() => {
                    let name = as_text(&row[0]);
                    let mut reference = row.get(1).map(as_text).unwrap_or_default();
                    if reference.is_empty() {
                        reference = name.to_lowercase().replace(' ', "-");
                    }
                    let tags = row.get(8).and_then(|t| t.as_array().cloned()).unwrap_or_default();
                    (reference.trim().to_lowercase(), name, tags)
                }
                Value::Object(o) => {
                    let reference = o
                        .get("Reference")
                        .or_else(|| o.get("id"))
                        .map(as_text)
                        .filter(|s| !s.is_empty())
                        .unwrap_or_else(|| o.get("Name").map(as_text).unwrap_or_default().to_lowercase().replace(' ', "-"));
                    let name = o.get("Name").map(as_text).filter(|s| !s.is_empty()).unwrap_or_else(|| reference.clone());
                    let tags = o.get("Tags").and_then(|t| t.as_array().cloned()).unwrap_or_default();
                    (reference, name, tags)
                }
                _ => continue,
            };
            if reference.is_empty() {
                continue;
            }
            // Índice de formatos e variantes (usado nos detalhes).
            if let Value::Array(row) = item {
                if row.len() >= 7 {
                    let key = as_text(&row[1]).to_lowercase();
                    index.insert(key, (
                        json!({"SVG": is_yes(&row[2]), "PNG": is_yes(&row[3]), "WebP": is_yes(&row[4])}),
                        json!({"light": is_yes(&row[5]), "dark": is_yes(&row[6])}),
                    ));
                }
            } else if let Value::Object(o) = item {
                let key = o.get("Reference").map(as_text).unwrap_or_default().to_lowercase();
                if !key.is_empty() {
                    let g = |k: &str| o.get(k).map(is_yes).unwrap_or(false);
                    index.insert(key, (
                        json!({"SVG": g("SVG"), "PNG": g("PNG"), "WebP": g("WebP")}),
                        json!({"light": g("Light"), "dark": g("Dark")}),
                    ));
                }
            }
            let (image, port) = FEATURED
                .iter()
                .find(|(id, _, _)| *id == reference)
                .map(|(_, img, port)| (img.to_string(), *port))
                .unwrap_or_else(|| (format!("{reference}:latest"), 8080));
            apps.push(CatalogApp {
                category: categorize(&reference, &name, &tags),
                icon: format!("https://cdn.jsdelivr.net/gh/selfhst/icons/svg/{reference}.svg"),
                image,
                port,
                id: reference,
                name,
            });
        }

        let details: Value = fs::read_to_string(details_path)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_else(|| json!({}));

        Self { apps, index, details }
    }

    /// Detalhe de um app (formatos, variantes e descrição curada).
    pub fn detail(&self, id: &str, installed: bool) -> Option<Value> {
        let app = self.apps.iter().find(|a| a.id == id)?;
        let (formats, variants) = self
            .index
            .get(id)
            .cloned()
            .unwrap_or_else(|| (json!({}), json!({})));
        let det = self.details.get(id).cloned().unwrap_or_else(|| json!({}));
        let mut out = serde_json::to_value(app).ok()?;
        let obj = out.as_object_mut()?;
        obj.insert("installed".into(), json!(installed));
        obj.insert("formats".into(), formats);
        obj.insert("variants".into(), variants);
        obj.insert("description".into(), det.get("description").cloned().unwrap_or(Value::Null));
        obj.insert("description_source".into(), det.get("source").cloned().unwrap_or(Value::Null));
        obj.insert("screenshots".into(), det.get("screenshots").cloned().unwrap_or_else(|| json!([])));
        Some(out)
    }

    /// Listagem paginada com busca, categoria e contagens (igual a /api/catalog).
    pub fn list(&self, q: &str, category: &str, page: usize, per_page: usize, installed_names: &[String], domain: &str) -> Value {
        let query = q.trim().to_lowercase();
        let cat = category.trim();
        let mut counts: HashMap<String, usize> = HashMap::new();
        counts.insert(String::new(), self.apps.len());
        for a in &self.apps {
            *counts.entry(a.category.clone()).or_insert(0) += 1;
        }

        let mut filtered: Vec<&CatalogApp> = self.apps.iter().collect();
        if !cat.is_empty() {
            filtered.retain(|a| a.category == cat);
        }
        if !query.is_empty() {
            filtered.retain(|a| a.name.to_lowercase().contains(&query) || a.id.contains(&query));
        } else if cat.is_empty() {
            let featured: HashSet<&str> = FEATURED.iter().map(|(id, _, _)| *id).collect();
            let (mut first, rest): (Vec<&CatalogApp>, Vec<&CatalogApp>) =
                filtered.into_iter().partition(|a| featured.contains(a.id.as_str()));
            first.extend(rest);
            filtered = first;
        }

        let total = filtered.len();
        let per_page = per_page.clamp(1, 100);
        let page = page.max(1);
        let total_pages = total.div_ceil(per_page).max(1);
        let start = (page - 1) * per_page;
        let apps: Vec<Value> = filtered
            .into_iter()
            .skip(start)
            .take(per_page)
            .map(|a| {
                let installed = installed_names.iter().any(|n| n.contains(&a.id));
                let mut v = serde_json::to_value(a).unwrap_or(Value::Null);
                if let Some(o) = v.as_object_mut() {
                    o.insert("installed".into(), json!(installed));
                }
                v
            })
            .collect();

        json!({
            "apps": apps,
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
            "counts": counts,
            "domain": domain,
        })
    }
}
