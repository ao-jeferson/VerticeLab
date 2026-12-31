//! Catálogo de apps (cópia do verticelab-catalogo), com as mesmas regras de app/catalog.py e app/main.py.
//! Cada app é guardado como o _app() do Python: as rotas montam a lista e o detalhe a partir dele.

use regex::Regex;
use serde_json::{json, Map, Value};
use std::{collections::{HashMap, HashSet}, fs, path::Path, sync::OnceLock};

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
    id: Regex,
    image: Regex,
    icon: Regex,
    env: Regex,
    path: Regex,
}

fn patterns() -> &'static Patterns {
    static P: OnceLock<Patterns> = OnceLock::new();
    P.get_or_init(|| Patterns {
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
    app.insert("defaults".into(), defaults(campo(raw, "defaults")));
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
        // O campo "user" do Python ainda não é copiado pelo Rust: conferido só na paridade da lista.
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
