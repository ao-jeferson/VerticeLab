//! Catálogo de apps (cópia do verticelab-catalogo), com as mesmas regras de app/catalog.py e app/main.py.
//! Cada app é guardado como o _app() do Python: as rotas montam a lista e o detalhe a partir dele.

use regex::Regex;
use serde_json::{json, Map, Value};
use std::{collections::{HashMap, HashSet}, fs, path::{Path, PathBuf}, sync::{Arc, OnceLock, RwLock}};

const REPO: &str = "ao-jeferson/verticelab-catalogo";
const FILES_URL: &str = "https://cdn.jsdelivr.net/gh/ao-jeferson/verticelab-catalogo@main";
const SELFHST_ICONS: &str = "https://cdn.jsdelivr.net/gh/selfhst/icons/";
/// Pastas de dados quando o app não diz quais são (DEFAULT_VOLUMES em app/main.py).
const FORBIDDEN: &[&str] = &["/proc", "/sys", "/dev", "/run", "/var/run"];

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

/// Os mesmos padrões de app/catalog.py (ID_RE, IMAGE_RE, ICON_RE, ENV_RE) e de app/app_data.py (PATH_RE).
struct Patterns {
    user: Regex,
    id: Regex,
    image: Regex,
    icon: Regex,
    env: Regex,
    path: Regex,
}

fn patterns() -> &'static Patterns {
    static P: OnceLock<Patterns> = OnceLock::new();
    P.get_or_init(|| Patterns {
        user: Regex::new(r"^\d+(:\d+)?$").unwrap(),
        id: Regex::new(r"^[a-z0-9][a-z0-9._-]{0,80}$").unwrap(),
        image: Regex::new(r"^[a-z0-9][a-z0-9.:/_-]*:[A-Za-z0-9_][\w.-]{0,127}(@sha256:[0-9a-f]{64})?$").unwrap(),
        icon: Regex::new(r"^apps/[a-z0-9._-]+/icon\.(svg|png|webp)$").unwrap(),
        env: Regex::new(r"^[A-Za-z_][A-Za-z0-9_]{0,99}$").unwrap(),
        path: Regex::new(r"^/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$").unwrap(),
    })
}

static NULO: Value = Value::Null;

/// Um campo do JSON, ou nulo quando falta.
fn campo<'a>(o: &'a Map<String, Value>, chave: &str) -> &'a Value {
    o.get(chave).unwrap_or(&NULO)
}

/// str() do Python sobre um valor do JSON (None vira "None", True vira "True").
fn py_str(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Null => "None".into(),
        Value::Bool(true) => "True".into(),
        Value::Bool(false) => "False".into(),
        other => other.to_string().trim_matches('"').to_string(),
    }
}

/// `_text()` do Python: só texto entra, limitado a `limite` caracteres; o resto vira vazio.
fn texto(v: &Value, limite: usize) -> String {
    v.as_str().map(|s| s.chars().take(limite).collect()).unwrap_or_default()
}

/// `valor or padrão` do Python: nulo, falso, zero, vazio caem no padrão.
fn ou_padrao(v: &Value, padrao: Value) -> Value {
    let vazio = match v {
        Value::Null => true,
        Value::Bool(b) => !b,
        Value::Number(n) => n.as_f64() == Some(0.0),
        Value::String(s) => s.is_empty(),
        Value::Array(a) => a.is_empty(),
        Value::Object(o) => o.is_empty(),
    };
    if vazio { padrao } else { v.clone() }
}

/// `_defaults()` do Python: só o que tem conteúdo; env só com nomes válidos.
fn defaults(raw: &Value) -> Value {
    let Some(raw) = raw.as_object() else { return json!({}) };
    let env: Vec<Value> = raw
        .get("env")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter(|e| e.as_object().is_some_and(|o| patterns().env.is_match(&py_str(campo(o, "name")))))
        .cloned()
        .collect();
    let mut out = Map::new();
    if !env.is_empty() {
        out.insert("env".into(), Value::Array(env));
    }
    for chave in ["note", "command"] {
        let t = texto(campo(raw, chave), 2000);
        if !t.is_empty() {
            out.insert(chave.into(), json!(t));
        }
    }
    if campo(raw, "docker_socket") == &Value::Bool(true) {
        out.insert("docker_socket".into(), json!(true));
    }
    // Banco obrigatório do app (defaults.with_postgres/with_redis em app/catalog.py).
    for chave in ["with_postgres", "with_redis"] {
        if campo(raw, chave) == &Value::Bool(true) {
            out.insert(chave.into(), json!(true));
        }
    }
    let db_env: Vec<Value> = raw
        .get("db_env")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter(|e| e.as_object().is_some_and(|o| patterns().env.is_match(&py_str(campo(o, "name")))))
        .cloned()
        .collect();
    if !db_env.is_empty() {
        out.insert("db_env".into(), Value::Array(db_env));
    }
    Value::Object(out)
}

/// Ajustes locais homologados (app/data/catalogo-local.json), mesclados sobre o catálogo
/// baixado para a atualização diária não apagar IA nem banco obrigatório.
fn local() -> &'static Map<String, Value> {
    static LOCAL: OnceLock<Map<String, Value>> = OnceLock::new();
    LOCAL.get_or_init(|| {
        serde_json::from_str::<Value>(include_str!("../../app/data/catalogo-local.json"))
            .ok()
            .and_then(|v| v.get("apps").and_then(Value::as_object).cloned())
            .unwrap_or_default()
    })
}

/// `_ai()` do Python: integração com IA homologada, ou objeto vazio.
fn ai(raw: &Value) -> Value {
    let Some(raw) = raw.as_object() else { return json!({}) };
    let kind = texto(campo(raw, "kind"), 20);
    if !["env", "app", "worker", "mcp", "provider"].contains(&kind.as_str()) {
        return json!({});
    }
    let env_raw = campo(raw, "env").as_object();
    let mut env = Map::new();
    for chave in ["base_url", "api_key"] {
        let nome = env_raw.map(|e| texto(campo(e, chave), 100)).unwrap_or_default();
        if patterns().env.is_match(&nome) {
            env.insert(chave.into(), json!(nome));
        }
    }
    let modelos: Vec<Value> = env_raw
        .and_then(|e| e.get("model"))
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter(|m| m.as_str().is_some_and(|m| patterns().env.is_match(m)))
        .cloned()
        .collect();
    if !modelos.is_empty() {
        env.insert("model".into(), Value::Array(modelos));
    }
    let mut out = Map::new();
    out.insert("kind".into(), json!(kind));
    if !env.is_empty() {
        out.insert("env".into(), Value::Object(env));
    }
    let modelo = texto(campo(raw, "default_model"), 60);
    out.insert("default_model".into(), json!(if modelo.is_empty() { "geral".into() } else { modelo }));
    for chave in ["note", "docs"] {
        let t = texto(campo(raw, chave), if chave == "docs" { 300 } else { 2000 });
        if !t.is_empty() {
            out.insert(chave.into(), json!(t));
        }
    }
    Value::Object(out)
}

/// `app_data.clean()`: pastas sem repetição. None se alguma não servir; aí o app todo fica de fora.
fn limpar_pastas(paths: &[String]) -> Option<Vec<String>> {
    let mut out: Vec<String> = Vec::new();
    for raw in paths {
        let path = raw.trim().trim_end_matches('/');
        let bloqueada = FORBIDDEN.iter().any(|f| path == *f || path.starts_with(&format!("{f}/")));
        if !patterns().path.is_match(path) || path.split('/').any(|p| p == "..") || bloqueada {
            return None;
        }
        if !out.iter().any(|o| o == path) {
            out.push(path.to_string());
        }
    }
    Some(out)
}

/// `_app()` do Python. None quando o Python descartaria o app inteiro (pasta inválida).
fn parse_app(raw: &Map<String, Value>) -> Option<Map<String, Value>> {
    let id = py_str(campo(raw, "id"));
    let nome = texto(campo(raw, "name"), 200);
    let icon = py_str(&ou_padrao(campo(raw, "icon"), json!("")));
    let icon_url = if patterns().icon.is_match(&icon) {
        format!("{FILES_URL}/{icon}")
    } else if icon.starts_with(SELFHST_ICONS) {
        icon
    } else {
        format!("{SELFHST_ICONS}svg/{id}.svg")
    };
    let description = texto(campo(raw, "description"), 2000);

    let mut app = Map::new();
    app.insert("name".into(), json!(if nome.is_empty() { id.clone() } else { nome }));
    app.insert("icon".into(), json!(icon_url));
    app.insert("description".into(), if description.is_empty() { Value::Null } else { json!(description) });
    app.insert("summary".into(), json!(texto(campo(raw, "summary"), 2000)));
    app.insert("suggest".into(), json!(campo(raw, "suggest") != &Value::Bool(false)));
    // defaults/ai: o registro local homologado vence o catálogo baixado.
    let ajuste = local().get(&id).and_then(Value::as_object);
    let mut defaults_raw = campo(raw, "defaults").as_object().cloned().unwrap_or_default();
    if let Some(d) = ajuste.and_then(|a| a.get("defaults")).and_then(Value::as_object) {
        defaults_raw.extend(d.iter().map(|(k, v)| (k.clone(), v.clone())));
    }
    app.insert("defaults".into(), defaults(&Value::Object(defaults_raw)));
    let ai_raw = ajuste.and_then(|a| a.get("ai")).unwrap_or_else(|| campo(raw, "ai"));
    app.insert("ai".into(), ai(ai_raw));
    app.insert("origin".into(), json!(texto(campo(raw, "origin"), 40)));
    let needs: Vec<Value> = campo(raw, "needs").as_array().into_iter().flatten().map(|n| json!(texto(n, 40))).collect();
    app.insert("needs".into(), Value::Array(needs));
    app.insert("formats".into(), ou_padrao(campo(raw, "formats"), json!({})));
    app.insert("variants".into(), ou_padrao(campo(raw, "variants"), json!({})));
    app.insert("screenshots".into(), ou_padrao(campo(raw, "screenshots"), json!([])));
    app.insert("id".into(), json!(id));

    let image = py_str(&ou_padrao(campo(raw, "image"), json!("")));
    if !patterns().image.is_match(&image) {
        return Some(app);
    }
    app.insert("image".into(), json!(image));
    app.insert("version".into(), json!(texto(campo(raw, "version"), 60)));
    if let Some(p) = campo(raw, "port").as_i64().filter(|p| (1..=65535).contains(p)) {
        app.insert("port".into(), json!(p));
    }
    if let Some(u) = campo(raw, "user").as_str().filter(|u| patterns().user.is_match(u)) {
        app.insert("user".into(), json!(u));
    }
    if let Some(p) = campo(raw, "https_port").as_i64().filter(|p| (1..=65535).contains(p)) {
        app.insert("https_port".into(), json!(p));
    }
    if let Some(vols) = campo(raw, "volumes").as_array() {
        let textos: Vec<String> = vols.iter().map(py_str).collect();
        app.insert("volumes".into(), json!(limpar_pastas(&textos)?));
    }
    if campo(raw, "compose").as_str() == Some(format!("apps/{}/docker-compose.yml", py_str(campo(raw, "id"))).as_str()) {
        app.insert(
            "compose_url".into(),
            json!(format!("https://github.com/{REPO}/blob/main/apps/{}/docker-compose.yml", py_str(campo(raw, "id")))),
        );
    }
    Some(app)
}

/// `parse()` do Python: só entra app com imagem, porta e compose pronto. Arquivo inválido: vazio.
fn parse(file: &Value) -> Vec<Map<String, Value>> {
    let Some(obj) = file.as_object() else { return vec![] };
    if obj.get("schema").and_then(Value::as_f64) != Some(1.0) {
        return vec![];
    }
    let Some(items) = obj.get("apps").and_then(Value::as_array) else { return vec![] };
    let mut apps: Vec<Map<String, Value>> = Vec::new();
    let mut posicao: HashMap<String, usize> = HashMap::new();
    for raw in items {
        let Some(raw) = raw.as_object() else { continue };
        if !patterns().id.is_match(&py_str(campo(raw, "id"))) {
            continue;
        }
        let Some(app) = parse_app(raw) else { continue };
        if !(app.contains_key("image") && app.contains_key("port") && app.contains_key("compose_url")) {
            continue;
        }
        let id = app["id"].as_str().unwrap_or_default().to_string();
        match posicao.get(&id) {
            // Igual ao dict do Python: repetido troca o valor e mantém a posição.
            Some(&i) => apps[i] = app,
            None => {
                posicao.insert(id, apps.len());
                apps.push(app);
            }
        }
    }
    apps
}

fn texto_do<'a>(app: &'a Map<String, Value>, chave: &str) -> &'a str {
    app.get(chave).and_then(Value::as_str).unwrap_or_default()
}

/// Ids de todos os itens do arquivo com nome válido (icon_ids em app/catalog.py).
fn ids_icone(file: &Value) -> HashSet<String> {
    let Some(obj) = file.as_object() else { return HashSet::new() };
    if obj.get("schema").and_then(Value::as_f64) != Some(1.0) {
        return HashSet::new();
    }
    let re = &patterns().id;
    obj.get("apps")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter_map(|a| a.as_object())
        .map(|a| py_str(campo(a, "id")))
        .filter(|id| re.is_match(id))
        .collect()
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

fn id_de(app: &Map<String, Value>) -> &str {
    app.get("id").and_then(Value::as_str).unwrap_or_default()
}

fn nome_de(app: &Map<String, Value>) -> &str {
    app.get("name").and_then(Value::as_str).unwrap_or_default()
}

fn categoria_de(app: &Map<String, Value>) -> String {
    categorize(id_de(app), nome_de(app))
}

/// `_store_apps()` do Python: o item que a lista e o detalhe mostram.
fn item(app: &Map<String, Value>) -> Map<String, Value> {
    let mut m = Map::new();
    m.insert("id".into(), json!(id_de(app)));
    m.insert("name".into(), json!(nome_de(app)));
    m.insert("category".into(), json!(categoria_de(app)));
    m.insert("image".into(), app.get("image").cloned().unwrap_or(json!("")));
    m.insert("port".into(), app.get("port").cloned().unwrap_or(json!(8080)));
    m.insert("icon".into(), app.get("icon").cloned().unwrap_or(Value::Null));
    m.insert("description".into(), app.get("description").cloned().unwrap_or(Value::Null));
    m.insert("volumes".into(), app.get("volumes").cloned().unwrap_or(json!(["/data"])));
    m.insert("suggest".into(), app.get("suggest").cloned().unwrap_or(json!(true)));
    m.insert("defaults".into(), app.get("defaults").cloned().unwrap_or(json!({})));
    m.insert("ai".into(), app.get("ai").cloned().unwrap_or(json!({})));
    m
}

pub struct Catalog {
    pub apps: Vec<Map<String, Value>>,
    /// Ids de todo o arquivo, mesmo os que a Loja não aceita: servem para o ícone dos containers (ICON_IDS).
    pub ids_icone: HashSet<String>,
}

impl Catalog {
    pub fn load(path: &Path) -> Self {
        let file = fs::read_to_string(path)
            .ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .unwrap_or(Value::Null);
        Self { apps: parse(&file), ids_icone: ids_icone(&file) }
    }

    /// Lê a cópia guardada e, se ela não servir, a do painel (catalog.load do Python).
    /// Cópia ilegível, formato errado ou sem apps não conta.
    pub fn load_com_copia(guardada: &Path, do_painel: &Path) -> Self {
        for arquivo in [guardada, do_painel] {
            if let Ok(bytes) = fs::read(arquivo) {
                if let Ok((apps, ids)) = ler_conferido(&bytes) {
                    return Self { apps, ids_icone: ids };
                }
            }
        }
        Self { apps: Vec::new(), ids_icone: HashSet::new() }
    }

    /// Imagem sem versão -> id, dos apps conferidos (by_image em app/app_icons.py).
    pub fn imagens_curadas(&self) -> HashMap<String, String> {
        let mut mapa = HashMap::new();
        for app in self.apps.iter().filter(|a| texto_do(a, "origin") == "curado") {
            let imagem = texto_do(app, "image");
            if !imagem.is_empty() {
                mapa.insert(crate::containers_view::repo_da_imagem(imagem), id_de(app).to_string());
            }
        }
        mapa
    }

    /// Descrição de cada app do catálogo, para o detalhe do container ([C10]).
    pub fn descricoes(&self) -> HashMap<String, String> {
        self.apps.iter().filter_map(|a| {
            let d = texto_do(a, "description");
            (!d.is_empty()).then(|| (id_de(a).to_string(), d.to_string()))
        }).collect()
    }

    /// Sugestões: apps aleatórios com descrição, sem os instalados (pick_suggestions do Python).
    pub fn suggestions(&self, installed_names: &[String], count: usize) -> Vec<Value> {
        use rand::seq::SliceRandom;
        let mut pool: Vec<&Map<String, Value>> = self.apps.iter()
            .filter(|a| {
                let tem_desc = texto_do(a, "description").len() > 0;
                let sugestivel = a.get("suggest").map(|s| s.as_bool().unwrap_or(true)).unwrap_or(true);
                let nao_instalado = !installed_names.iter().any(|n| n.to_lowercase().contains(&id_de(a).to_lowercase()));
                tem_desc && sugestivel && nao_instalado
            })
            .collect();

        let mut rng = rand::thread_rng();
        pool.shuffle(&mut rng);

        pool.into_iter()
            .take(count)
            .map(|a| Value::Object({
                let mut m = item(a);
                m.insert("installed".into(), json!(false));
                m
            }))
            .collect()
    }

    /// Porta HTTPS própria de cada app conferido (_app_details(...).get("https_port") em app/main.py).
    pub fn portas_https(&self) -> HashMap<String, u64> {
        self.apps
            .iter()
            .filter(|a| texto_do(a, "origin") == "curado")
            .filter_map(|a| a.get("https_port").and_then(Value::as_u64).map(|p| (id_de(a).to_string(), p)))
            .collect()
    }

    /// Entrada normalizada do catálogo (como CATALOG.get no Python), ou Null se o app não existe.
    pub fn entrada(&self, id: &str) -> Value {
        self.apps.iter().find(|a| id_de(a) == id).map(|a| Value::Object(a.clone())).unwrap_or(Value::Null)
    }

    /// Detalhe de um app (formatos, variantes, descrição curada e o que mais o Python devolve).
    pub fn detail(&self, id: &str, installed: bool) -> Option<Value> {
        let app = self.apps.iter().find(|a| id_de(a) == id)?;
        let mut out = item(app);
        out.insert("installed".into(), json!(installed));
        out.insert("volumes_known".into(), json!(app.contains_key("volumes")));
        for chave in ["formats", "variants", "summary", "version", "needs", "origin", "compose_url", "screenshots"] {
            out.insert(chave.into(), app.get(chave).cloned().unwrap_or(Value::Null));
        }
        Some(Value::Object(out))
    }

    /// Listagem paginada com busca, categoria, ordem e contagens (igual a /api/catalog).
    pub fn list(
        &self,
        q: &str,
        category: &str,
        sort: &str,
        page: usize,
        per_page: usize,
        installed_names: &[String],
        domain: &str,
        authelia: Option<bool>,
    ) -> Value {
        let query = q.trim().to_lowercase();
        let cat = category.trim();
        let mut counts: HashMap<String, usize> = HashMap::new();
        counts.insert(String::new(), self.apps.len());
        for a in &self.apps {
            *counts.entry(categoria_de(a)).or_insert(0) += 1;
        }

        let mut filtered: Vec<&Map<String, Value>> = self.apps.iter().collect();
        if !cat.is_empty() {
            filtered.retain(|a| categoria_de(a) == cat);
        }
        if !query.is_empty() {
            filtered.retain(|a| nome_de(a).to_lowercase().contains(&query) || id_de(a).to_lowercase().contains(&query));
        }
        if !sort.is_empty() {
            let desc = sort == "za";
            filtered.sort_by(|a, b| {
                let (x, y) = (nome_de(a).to_lowercase(), nome_de(b).to_lowercase());
                if desc { y.cmp(&x) } else { x.cmp(&y) }
            });
        } else {
            // sort é estável: dentro de cada grupo continua a ordem do catálogo.
            filtered.sort_by_key(|a| {
                let sem_descricao = a.get("description").is_none_or(|d| d.as_str().is_none_or(str::is_empty));
                let sem_imagem = a.get("image").and_then(Value::as_str).is_none_or(str::is_empty);
                (!FEATURED.contains(&id_de(a)), sem_descricao, sem_imagem)
            });
        }

        let total = filtered.len();
        let per_page = if per_page == 0 { total.max(1) } else { per_page.min(100) };
        let page = page.max(1);
        let total_pages = total.div_ceil(per_page).max(1);
        let start = (page - 1).saturating_mul(per_page);
        let apps: Vec<Value> = filtered
            .into_iter()
            .skip(start)
            .take(per_page)
            .map(|a| {
                let mut m = item(a);
                m.insert("installed".into(), json!(installed_names.iter().any(|n| n.contains(id_de(a)))));
                Value::Object(m)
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
            "authelia": authelia,
        })
    }
}

/// Limite do arquivo baixado (MAX_BYTES de app/catalog.py).
pub const MAX_BYTES: usize = 20_000_000;

/// Caminho da cópia guardada: VERTICELAB_DATA_DIR ou /var/lib/verticelab, como SAVED.
pub fn caminho_guardado() -> PathBuf {
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    PathBuf::from(dir).join("catalogo.json")
}

/// _read() + parse() + icon_ids() do Python num só passo: erro se o formato não for schema 1,
/// se apps não for lista, ou se nenhum app passar. Devolve (apps, ids de ícone).
fn ler_conferido(bytes: &[u8]) -> Result<(Vec<Map<String, Value>>, HashSet<String>), String> {
    let file: Value = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
    let ok = file.as_object().is_some_and(|o| o.get("schema").and_then(Value::as_f64) == Some(1.0) && o.get("apps").is_some_and(Value::is_array));
    if !ok {
        return Err("formato de catálogo desconhecido".into());
    }
    let apps = parse(&file);
    if apps.is_empty() {
        return Err("catálogo vazio".into());
    }
    Ok((apps, ids_icone(&file)))
}

/// accept() do Python: confere o catálogo baixado e só guarda se não perdeu metade dos apps.
/// Guarda por arquivo temporário e troca de nome, para não deixar cópia pela metade.
pub fn aceitar(bytes: &[u8], atuais: usize, guardado: &Path) -> Result<Catalog, String> {
    let (apps, ids) = ler_conferido(bytes)?;
    if (apps.len() as f64) < atuais as f64 / 2.0 {
        return Err(format!("o catálogo novo tem só {} apps, contra {atuais}", apps.len()));
    }
    if let Some(dir) = guardado.parent() {
        fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    let parcial = guardado.with_extension("tmp");
    fs::write(&parcial, bytes).map_err(|e| e.to_string())?;
    fs::rename(&parcial, guardado).map_err(|e| e.to_string())?;
    Ok(Catalog { apps, ids_icone: ids })
}

/// fetch() do Python: GET com If-None-Match. None quando o servidor responde 304 (sem mudança).
pub async fn buscar(client: &reqwest::Client, url: &str, etag: &str) -> Result<Option<(Vec<u8>, String)>, String> {
    let mut pedido = client.get(url);
    if !etag.is_empty() {
        pedido = pedido.header(reqwest::header::IF_NONE_MATCH, etag);
    }
    let resposta = pedido.send().await.map_err(|e| e.to_string())?;
    if resposta.status() == reqwest::StatusCode::NOT_MODIFIED {
        return Ok(None);
    }
    let resposta = resposta.error_for_status().map_err(|e| e.to_string())?;
    let novo_etag = resposta.headers().get(reqwest::header::ETAG).and_then(|v| v.to_str().ok()).unwrap_or("").to_string();
    let corpo = resposta.bytes().await.map_err(|e| e.to_string())?;
    if corpo.len() > MAX_BYTES {
        return Err("catálogo grande demais".into());
    }
    Ok(Some((corpo.to_vec(), novo_etag)))
}

/// Catálogo em uso, trocável quando a busca periódica traz uma cópia nova (como CATALOG = ... no Python).
pub type CatalogoVivo = Arc<RwLock<Arc<Catalog>>>;

/// Foto do catálogo em uso. Quem lê guarda a foto; a troca não mexe nela.
pub fn atual(vivo: &CatalogoVivo) -> Arc<Catalog> {
    vivo.read().map(|c| c.clone()).unwrap_or_else(|e| e.into_inner().clone())
}

/// Um ciclo da busca: aceita o conteúdo baixado (accept do Python) e troca o catálogo em uso.
/// Erro: o catálogo anterior continua, como no Python.
pub fn aplicar(vivo: &CatalogoVivo, bytes: &[u8], guardado: &Path) -> Result<(), String> {
    let novo = aceitar(bytes, atual(vivo).apps.len(), guardado)?;
    let mut escrita = vivo.write().unwrap_or_else(|e| e.into_inner());
    *escrita = Arc::new(novo);
    Ok(())
}

/// Laço de fundo do Python (start_catalog_watcher): busca com ETag a cada hora, sem parar com erro.
pub async fn vigiar(vivo: CatalogoVivo, url: &'static str) {
    let cliente = reqwest::Client::builder().timeout(std::time::Duration::from_secs(30)).build();
    let Ok(cliente) = cliente else { return };
    let guardado = caminho_guardado();
    let mut etag = String::new();
    let mut ultimo_problema = String::new();
    loop {
        match buscar(&cliente, url, &etag).await {
            Ok(Some((bytes, novo))) => match aplicar(&vivo, &bytes, &guardado) {
                Ok(()) => {
                    etag = novo;
                    ultimo_problema.clear();
                }
                Err(e) => registra(&mut ultimo_problema, &e),
            },
            Ok(None) => ultimo_problema.clear(),
            Err(e) => registra(&mut ultimo_problema, &e),
        }
        tokio::time::sleep(std::time::Duration::from_secs(3600)).await;
    }
}

/// O aviso sai uma vez por problema, igual ao Python.
fn registra(ultimo: &mut String, erro: &str) {
    if ultimo != erro {
        *ultimo = erro.to_string();
        eprintln!("[catálogo] não foi possível atualizar: {erro}");
    }
}

#[cfg(test)]
mod paridade_python {
    use super::*;
    use std::path::Path;

    // Os casos saem de tests/gerar_catalogo_casos.py, que chama as rotas do Python com o mesmo catálogo.
    fn fixture() -> Value {
        serde_json::from_str(include_str!("../../tests/fixtures/catalogo_casos.json")).unwrap()
    }

    fn catalog() -> Catalog {
        Catalog::load(Path::new("../app/data/catalogo.json"))
    }

    fn diff(esperado: &Value, obtido: &Value) -> Vec<String> {
        let (Some(e), Some(o)) = (esperado.as_object(), obtido.as_object()) else {
            return vec!["não é objeto".into()];
        };
        let mut chaves: Vec<&String> = e.keys().chain(o.keys()).collect();
        chaves.sort();
        chaves.dedup();
        chaves.into_iter().filter(|k| e.get(*k) != o.get(*k)).map(|k| k.to_string()).collect()
    }

    #[test]
    fn lista_bate_com_o_python() {
        let cat = catalog();
        let mut falhas = Vec::new();
        for caso in fixture()["lista"].as_array().unwrap() {
            let p = &caso["params"];
            let s = |k: &str| p.get(k).and_then(Value::as_str).unwrap_or("").to_string();
            let n = |k: &str, padrao: usize| p.get(k).and_then(Value::as_str).and_then(|v| v.parse().ok()).unwrap_or(padrao);
            let obtido = cat.list(&s("q"), &s("category"), &s("sort"), n("page", 1), n("per_page", 24), &[], "", None);
            let difere = diff(&caso["resposta"], &obtido);
            if !difere.is_empty() {
                falhas.push(format!("{p} -> {difere:?}"));
            }
        }
        assert!(falhas.is_empty(), "listas diferentes do Python:\n{}", falhas.join("\n"));
    }

    #[test]
    fn lista_com_dominio_bate_com_o_python() {
        let cat = catalog();
        let obtido = cat.list("", "", "", 1, 3, &[], "exemplo.test", Some(true));
        let difere = diff(&fixture()["lista_com_dominio"], &obtido);
        assert!(difere.is_empty(), "lista com domínio diferente do Python: {difere:?}");
    }

    #[test]
    fn detalhe_bate_com_o_python() {
        let cat = catalog();
        let mut falhas = Vec::new();
        for caso in fixture()["detalhe"].as_array().unwrap() {
            let id = caso["id"].as_str().unwrap();
            let esperado = &caso["resposta"]["body"];
            match cat.detail(id, false) {
                Some(obtido) if caso["resposta"]["status"] == 200 => {
                    let difere = diff(esperado, &obtido);
                    if !difere.is_empty() {
                        falhas.push(format!("{id} -> {difere:?}"));
                    }
                }
                None if caso["resposta"]["status"] == 404 => {}
                _ => falhas.push(format!("{id}: status diferente")),
            }
        }
        assert!(falhas.is_empty(), "detalhes diferentes do Python:\n{}", falhas.join("\n"));
    }
}

/// Porte de tests/test_catalog.py (só a parte de leitura do arquivo). Download, cache e
/// recusa de catálogo que encolheu ainda não têm equivalente no Rust: ficam pendentes.
#[cfg(test)]
mod porte_test_catalog {
    use super::*;
    use serde_json::json;
    use std::path::Path;

    fn arquivo(apps: Vec<Value>, schema: i64) -> Value {
        json!({ "schema": schema, "apps": apps })
    }

    fn app_pronto(extra: Value) -> Value {
        let mut base = json!({"id": "x", "image": "a/x:1", "port": 80});
        for (k, v) in extra.as_object().unwrap() {
            base[k] = v.clone();
        }
        let id = base["id"].as_str().unwrap().to_string();
        if base.get("compose").is_none() {
            base["compose"] = json!(format!("apps/{id}/docker-compose.yml"));
        }
        base
    }

    fn um(extra: Value) -> Option<Value> {
        parse(&arquivo(vec![app_pronto(extra)], 1)).into_iter().find(|a| a["id"] == "x").map(Value::Object)
    }

    #[test]
    fn socket_do_docker_vem_nos_defaults_so_quando_marcado() {
        assert_eq!(defaults(&json!({"docker_socket": true}))["docker_socket"], json!(true));
        assert!(defaults(&json!({"docker_socket": false})).get("docker_socket").is_none());
        assert!(defaults(&json!({})).get("docker_socket").is_none());
    }

    #[test]
    fn copia_que_vem_com_o_painel() {
        let raw: Value = serde_json::from_str(&std::fs::read_to_string("../app/data/catalogo.json").unwrap()).unwrap();
        let apps = parse(&raw);
        let total = raw["apps"].as_array().unwrap().iter().filter(|a| a.get("compose").is_some()).count();
        assert_eq!(apps.len(), total);
        assert!(apps.iter().filter(|a| a.contains_key("image")).count() > 600);
        let vik = apps.iter().find(|a| a["id"] == "vikunja").expect("vikunja");
        assert_eq!(vik["user"], json!("1000:0"));
        let ntfy = apps.iter().find(|a| a["id"] == "ntfy").expect("ntfy");
        assert_eq!(ntfy["defaults"], json!({"command": "serve"}));
    }

    #[test]
    fn formato_desconhecido_vira_vazio() {
        assert!(parse(&json!([])).is_empty());
        assert!(parse(&arquivo(vec![app_pronto(json!({}))], 2)).is_empty());
        assert!(parse(&arquivo(vec![], 1)).is_empty());
    }

    #[test]
    fn dado_perigoso_nao_entra() {
        let apps = parse(&arquivo(
            vec![json!({"id": "x", "image": "a/x:1", "port": 80, "compose": "apps/x/docker-compose.yml", "volumes": ["/proc/x"]}), app_pronto(json!({"id": "ok"}))],
            1,
        ));
        let ids: Vec<&str> = apps.iter().map(|a| a["id"].as_str().unwrap()).collect();
        assert_eq!(ids, vec!["ok"]);
        assert!(um(json!({"user": "0; rm -rf /"})).unwrap().get("user").is_none());
        assert_eq!(um(json!({"user": "1000:0"})).unwrap()["user"], json!("1000:0"));
        let defs = um(json!({"defaults": {"env": [{"name": "A B"}, {"name": "OK"}]}})).unwrap();
        assert_eq!(defs["defaults"], json!({"env": [{"name": "OK"}]}));
        let ids2 = parse(&arquivo(vec![json!({"id": "../x", "image": "a/x:1", "port": 80, "compose": "apps/x/docker-compose.yml"}), app_pronto(json!({"id": "ok"}))], 1));
        assert_eq!(ids2.len(), 1);
    }

    #[test]
    fn app_sem_imagem_porta_ou_compose_fica_fora_da_loja() {
        for ruim in [json!({"image": ""}), json!({"image": "a/x:1\n    privileged: true"}), json!({"port": "80\n"}), json!({"port": null}), json!({"compose": null})] {
            let apps = parse(&arquivo(vec![app_pronto(ruim.clone()), app_pronto(json!({"id": "ok"}))], 1));
            let ids: Vec<&str> = apps.iter().map(|a| a["id"].as_str().unwrap()).collect();
            assert_eq!(ids, vec!["ok"], "{ruim}");
        }
    }

    #[test]
    fn icone_do_repositorio_ou_do_selfhst() {
        let do_repo = um(json!({"icon": "apps/x/icon.png"})).unwrap();
        assert_eq!(do_repo["icon"], json!(format!("{FILES_URL}/apps/x/icon.png")));
        let externo = um(json!({"icon": "https://outro.exemplo/x.svg"})).unwrap();
        assert_eq!(externo["icon"], json!(format!("{SELFHST_ICONS}svg/x.svg")));
    }

    #[test]
    fn catalogo_do_painel_carrega_pelo_caminho_real() {
        assert!(!Catalog::load(Path::new("../app/data/catalogo.json")).apps.is_empty());
    }
}

/// Porte de tests/test_catalog.py (cache e recusa). O download real (buscar) fica sem teste
/// local: depende da rede e do GitHub; a paridade do 304 segue pendente no harness.
#[cfg(test)]
mod porte_test_catalog_cache {
    use super::*;
    use serde_json::json;

    fn conteudo(ids: &[&str]) -> Vec<u8> {
        let apps: Vec<Value> = ids
            .iter()
            .map(|id| json!({"id": id, "image": "a/x:1", "port": 80, "compose": format!("apps/{id}/docker-compose.yml")}))
            .collect();
        serde_json::to_vec(&json!({"schema": 1, "apps": apps})).unwrap()
    }

    fn pasta(nome: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("vl-cat-{nome}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn guarda_e_usa_o_catalogo_baixado() {
        let dir = pasta("guarda");
        let guardado = dir.join("novo/catalogo.json");
        aceitar(&conteudo(&["novo"]), 0, &guardado).unwrap();
        let carregado = Catalog::load_com_copia(&guardado, Path::new("/nao-existe"));
        assert_eq!(carregado.apps[0]["id"], "novo");
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn copia_guardada_com_defeito_usa_a_do_painel() {
        let dir = pasta("defeito");
        let guardado = dir.join("catalogo.json");
        fs::write(&guardado, b"{").unwrap();
        let painel = Path::new("../app/data/catalogo.json");
        let cat = Catalog::load_com_copia(&guardado, painel);
        assert!(cat.apps.iter().any(|a| a["id"] == "jellyfin"));
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn catalogo_que_encolheu_demais_e_recusado() {
        let dir = pasta("encolheu");
        let guardado = dir.join("catalogo.json");
        assert!(aceitar(&conteudo(&["a"]), 3, &guardado).is_err());
        assert!(!guardado.exists());
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn formato_e_catalogo_vazio_sao_recusados() {
        assert!(ler_conferido(b"[]").is_err());
        assert!(ler_conferido(br#"{"schema": 2, "apps": []}"#).is_err());
        assert!(ler_conferido(br#"{"schema": 1, "apps": []}"#).is_err());
    }
}

#[cfg(test)]
mod porte_test_catalog_startup {
    use super::*;

    #[test]
    fn startup_prefere_a_copia_guardada_valida() {
        let dir = std::env::temp_dir().join(format!("vl-startup-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let guardado = dir.join("catalogo.json");
        fs::write(&guardado, br#"{"schema":1,"apps":[{"id":"so-guardado","image":"a/x:1","port":80,"compose":"apps/so-guardado/docker-compose.yml"}]}"#).unwrap();
        let cat = Catalog::load_com_copia(&guardado, Path::new("../app/data/catalogo.json"));
        assert_eq!(cat.apps.len(), 1);
        assert_eq!(cat.apps[0]["id"], "so-guardado");
        let _ = fs::remove_dir_all(&dir);
    }
}

#[cfg(test)]
mod porte_test_catalog_vivo {
    use super::*;

    fn bytes(ids: &[&str]) -> Vec<u8> {
        let apps: Vec<Value> = ids
            .iter()
            .map(|id| serde_json::json!({"id": id, "image": "a/x:1", "port": 80, "compose": format!("apps/{id}/docker-compose.yml")}))
            .collect();
        serde_json::to_vec(&serde_json::json!({"schema": 1, "apps": apps})).unwrap()
    }

    #[test]
    fn aplicar_troca_o_catalogo_em_uso_e_recusa_o_que_encolheu() {
        let dir = std::env::temp_dir().join(format!("vl-vivo-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let guardado = dir.join("catalogo.json");
        let vivo: CatalogoVivo = Arc::new(RwLock::new(Arc::new(Catalog { apps: Vec::new(), ids_icone: HashSet::new() })));
        let foto_antiga = atual(&vivo);
        aplicar(&vivo, &bytes(&["a", "b"]), &guardado).unwrap();
        assert_eq!(atual(&vivo).apps.len(), 2);
        assert_eq!(foto_antiga.apps.len(), 0, "quem guardou a foto antiga não muda");
        // Depois de 2 apps, cair para 1 é menos da metade de 2? Não: 1 < 1 é falso, então aceita.
        assert!(aplicar(&vivo, &bytes(&["a"]), &guardado).is_ok());
        // De 1 para 0 apps não passa: formato vazio já é recusado antes.
        assert!(aplicar(&vivo, &bytes(&[]), &guardado).is_err());
        assert_eq!(atual(&vivo).apps.len(), 1);
        let _ = fs::remove_dir_all(&dir);
    }
}

/// Porte de test_so_baixa_quando_muda: um servidor local responde 200 com ETag, depois 304
/// para If-None-Match igual, e 404 gera erro. Sem rede externa.
#[cfg(test)]
mod porte_test_catalog_busca {
    use super::*;
    use tokio::{io::{AsyncReadExt, AsyncWriteExt}, net::TcpListener};

    async fn servidor(respostas: Vec<&'static str>) -> (String, tokio::task::JoinHandle<Vec<String>>) {
        let ouvinte = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let url = format!("http://{}/catalogo.json", ouvinte.local_addr().unwrap());
        let handle = tokio::spawn(async move {
            let mut vistos = Vec::new();
            for resposta in respostas {
                let (mut conexao, _) = ouvinte.accept().await.unwrap();
                let mut buf = vec![0u8; 4096];
                let n = conexao.read(&mut buf).await.unwrap();
                vistos.push(String::from_utf8_lossy(&buf[..n]).to_string());
                conexao.write_all(resposta.as_bytes()).await.unwrap();
            }
            vistos
        });
        (url, handle)
    }

    #[tokio::test]
    async fn so_baixa_quando_muda() {
        let corpo = r#"{"schema":1,"apps":[]}"#;
        let ok = format!("HTTP/1.1 200 OK\r\nETag: \"novo\"\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{corpo}", corpo.len());
        let nao_mudou = "HTTP/1.1 304 Not Modified\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
        let nao_achou = "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
        let (url, handle) = servidor(vec![Box::leak(ok.into_boxed_str()), nao_mudou, nao_achou]).await;
        let cliente = reqwest::Client::new();
        let primeiro = buscar(&cliente, &url, "").await.unwrap().unwrap();
        assert_eq!(primeiro.1, "\"novo\"");
        assert!(buscar(&cliente, &url, "\"novo\"").await.unwrap().is_none());
        assert!(buscar(&cliente, &url, "\"novo\"").await.is_err());
        let vistos = handle.await.unwrap();
        assert!(vistos[1].to_lowercase().contains("if-none-match: \"novo\""), "{}", vistos[1]);
    }
}
