//! Catálogo de apps (cópia do verticelab-catalogo), com as mesmas regras de app/main.py.

use serde::Serialize;
use serde_json::{json, Value};
use std::{collections::{HashMap, HashSet}, fs, path::Path};

/// Aparecem primeiro na Loja (mesmo FEATURED_IDS do Python).
const FEATURED: &[&str] = &[
    "jellyfin", "nextcloud", "vaultwarden", "paperless-ngx", "uptime-kuma", "it-tools", "homepage", "n8n",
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
    raw: HashMap<String, Value>,
}

fn categorize(reference: &str, name: &str) -> String {
    let text = format!("{reference} {name}").to_lowercase();
    for (cat, keywords) in CATEGORY_RULES {
        if keywords.iter().any(|k| text.contains(k)) {
            return (*cat).to_string();
        }
    }
    "Outros".into()
}

impl Catalog {
    pub fn load(path: &Path) -> Self {
        let file: Value = fs::read_to_string(path)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or(Value::Null);
        let mut apps = Vec::new();
        let mut raw = HashMap::new();
        for item in file["apps"].as_array().into_iter().flatten() {
            let Some(id) = item["id"].as_str() else { continue };
            let name = item["name"].as_str().unwrap_or(id);
            apps.push(CatalogApp {
                id: id.to_string(),
                name: name.to_string(),
                category: categorize(id, name),
                // Sem imagem conhecida fica vazia: a pessoa preenche.
                image: item["image"].as_str().unwrap_or_default().to_string(),
                port: item["port"].as_u64().and_then(|p| u16::try_from(p).ok()).unwrap_or(8080),
                icon: format!("https://cdn.jsdelivr.net/gh/selfhst/icons/svg/{id}.svg"),
            });
            raw.insert(id.to_string(), item.clone());
        }
        Self { apps, raw }
    }

    /// Detalhe de um app (formatos, variantes e descrição curada).
    pub fn detail(&self, id: &str, installed: bool) -> Option<Value> {
        let app = self.apps.iter().find(|a| a.id == id)?;
        let raw = self.raw.get(id)?;
        let mut out = serde_json::to_value(app).ok()?;
        let obj = out.as_object_mut()?;
        obj.insert("installed".into(), json!(installed));
        for key in ["formats", "variants", "description", "screenshots"] {
            obj.insert(key.into(), raw[key].clone());
        }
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
            let featured: HashSet<&str> = FEATURED.iter().copied().collect();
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
