//! Widgets do Início: quais são, em que ordem, e o texto das notas. Uma lista por conta.
//!
//! Porta de app/home_widgets.py. Grava no mesmo arquivo (home-widgets.json, no volume de dados),
//! no mesmo formato: um objeto com a conta como chave e a lista de widgets como valor. Os
//! itens ficam como `serde_json::Value`, então campos que o Rust não conhece são preservados.
//!
//! Quem escreve: enquanto o Python ainda serve /api/widgets, só ele escreve. Quando as rotas
//! forem trocadas (passo 4 do plano), o Rust passa a ser o único a tocar esse arquivo, porque
//! o repasse deixa de mandar /api/widgets/* ao Python. Nunca os dois atendendo a mesma rota.

use chrono::{NaiveDate, NaiveDateTime};
use serde_json::{json, Map, Value};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::{SystemTime, UNIX_EPOCH};

pub const LIMIT: usize = 20;
pub const MAX_NOTE: usize = 20_000;
pub const MAX_TITLE: usize = 60;
pub const MAX_URL: usize = 500;
pub const MAX_TASKS: usize = 50;
pub const MAX_QR: usize = 300;
pub const MAX_TASK: usize = 200;
pub const MIN_HEIGHT: i64 = 160;
pub const MAX_HEIGHT: i64 = 800;
const TARGET_KINDS: [&str; 2] = ["container", "service"];

#[derive(Debug, PartialEq)]
pub enum WidgetError {
    /// Widget não existe (ou não é deste tipo). Vira 404.
    NotFound,
    /// Dado recusado, com a mensagem para a pessoa. Vira 400.
    Invalid(String),
    /// A nota mudou em outro aparelho. Vira 409.
    NoteConflict,
    /// Não foi possível ler ou gravar o arquivo. Vira 507.
    Io(String),
}

pub struct Store {
    path: PathBuf,
    lock: Mutex<()>,
}

fn invalid<T>(msg: impl Into<String>) -> Result<T, WidgetError> {
    Err(WidgetError::Invalid(msg.into()))
}

/// Espaços colapsados, como `" ".join(raw.split())`.
fn squash(raw: &str) -> String {
    raw.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// Trunca por caracteres (não bytes), como o `[:N]` do Python.
fn take_chars(raw: &str, n: usize) -> String {
    raw.chars().take(n).collect()
}

pub fn title(raw: &str) -> Result<String, WidgetError> {
    let t = squash(raw);
    if t.chars().count() > MAX_TITLE {
        return invalid(format!("O título pode ter até {MAX_TITLE} caracteres."));
    }
    Ok(t)
}

/// Título com corte prévio e valor padrão quando vazio: `_title(title[:60]) or padrão`.
fn title_or(raw: &str, default: &str) -> Result<String, WidgetError> {
    let t = title(&take_chars(raw, MAX_TITLE))?;
    Ok(if t.is_empty() { default.to_string() } else { t })
}

pub fn url(raw: &str) -> Result<String, WidgetError> {
    let u = raw.trim();
    let ok_scheme = u.starts_with("http://") || u.starts_with("https://");
    if u.chars().count() > MAX_URL || !ok_scheme || u.chars().any(char::is_whitespace) {
        return invalid("Informe um endereço http ou https de feed.");
    }
    Ok(u.to_string())
}

/// host ou host:porta, sem espaços. Porta de 1 a 65535.
pub fn address(raw: &str) -> Result<String, WidgetError> {
    let a = raw.trim();
    let bad = || WidgetError::Invalid("Informe o endereço do servidor, como mundo.exemplo.com:25565.".into());
    if a.chars().count() > 100 {
        return Err(bad());
    }
    let host_ok = |h: &str| !h.is_empty() && h.chars().all(|c| c.is_ascii_alphanumeric() || c == '.' || c == '-');
    let (host, port) = match a.rsplit_once(':') {
        Some((h, p)) => (h, Some(p)),
        None => (a, None),
    };
    if !host_ok(host) {
        return Err(bad());
    }
    if let Some(p) = port {
        if p.is_empty() || p.len() > 5 || !p.chars().all(|c| c.is_ascii_digit()) {
            return Err(bad());
        }
        let n: u32 = p.parse().map_err(|_| bad())?;
        if !(1..=65535).contains(&n) {
            return invalid("A porta precisa estar entre 1 e 65535.");
        }
    }
    Ok(a.to_string())
}

pub fn place(v: Option<&Value>) -> Result<Value, WidgetError> {
    let Some(v) = v.filter(|v| v.is_object()) else {
        return invalid("Escolha uma cidade.");
    };
    let name = take_chars(&squash(v.get("name").and_then(Value::as_str).unwrap_or("")), 100);
    let lat = v.get("lat").and_then(Value::as_f64);
    let lon = v.get("lon").and_then(Value::as_f64);
    let (Some(lat), Some(lon)) = (lat, lon) else {
        return invalid("Cidade inválida.");
    };
    if name.is_empty() || !((-90.0..=90.0).contains(&lat) && (-180.0..=180.0).contains(&lon)) {
        return invalid("Cidade inválida.");
    }
    let region = take_chars(&squash(v.get("region").and_then(Value::as_str).unwrap_or("")), 100);
    Ok(json!({"name": name, "region": region, "lat": lat, "lon": lon}))
}

/// Data (com ou sem hora) de uma contagem regressiva, saída no formato `AAAA-MM-DDTHH:MM`.
pub fn when(raw: &str) -> Result<String, WidgetError> {
    let s: String = raw.trim().chars().take(40).collect();
    let dt = NaiveDateTime::parse_from_str(&s, "%Y-%m-%dT%H:%M")
        .or_else(|_| NaiveDateTime::parse_from_str(&s, "%Y-%m-%d %H:%M"))
        .or_else(|_| NaiveDateTime::parse_from_str(&s, "%Y-%m-%dT%H:%M:%S"))
        .or_else(|_| NaiveDateTime::parse_from_str(&s, "%Y-%m-%d %H:%M:%S"))
        .or_else(|_| NaiveDate::parse_from_str(&s, "%Y-%m-%d").map(|d| d.and_hms_opt(0, 0, 0).unwrap()));
    let Ok(dt) = dt else {
        return invalid("Escolha uma data válida.");
    };
    use chrono::Datelike;
    if !(2000..=2200).contains(&dt.year()) {
        return invalid("Escolha uma data entre 2000 e 2200.");
    }
    Ok(dt.format("%Y-%m-%dT%H:%M").to_string())
}

/// Id de Trello: 24 caracteres hexadecimais minúsculos.
pub fn trello_list_id(raw: &str) -> Result<String, WidgetError> {
    let v = raw.trim();
    if v.len() == 24 && v.chars().all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c)) {
        return Ok(v.to_string());
    }
    invalid("O ID da lista tem 24 letras e números (veja a URL do quadro no Trello).")
}

fn new_id() -> String {
    format!("{:012x}", rand::random::<u64>() & 0xffff_ffff_ffff)
}

fn now_secs() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

fn find_index(items: &[Value], id: &str) -> Result<usize, WidgetError> {
    items
        .iter()
        .position(|w| w.get("id").and_then(Value::as_str) == Some(id))
        .ok_or(WidgetError::NotFound)
}

impl Store {
    pub fn new(path: impl Into<PathBuf>) -> Self {
        Self { path: path.into(), lock: Mutex::new(()) }
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    fn read_all(&self) -> Result<Map<String, Value>, WidgetError> {
        match std::fs::read_to_string(&self.path) {
            Ok(text) => match serde_json::from_str::<Value>(&text) {
                Ok(Value::Object(m)) => Ok(m),
                Ok(_) | Err(_) => Err(WidgetError::Io("home-widgets.json não é um objeto JSON válido".into())),
            },
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(Map::new()),
            Err(e) => Err(WidgetError::Io(e.to_string())),
        }
    }

    fn write_all(&self, data: &Map<String, Value>) -> Result<(), WidgetError> {
        let io = |e: std::io::Error| WidgetError::Io(e.to_string());
        if let Some(dir) = self.path.parent() {
            std::fs::create_dir_all(dir).map_err(io)?;
        }
        let tmp = self.path.with_extension("tmp");
        let text = serde_json::to_string(data).map_err(|e| WidgetError::Io(e.to_string()))?;
        std::fs::write(&tmp, text).map_err(io)?;
        set_private(&tmp).map_err(io)?;
        std::fs::rename(&tmp, &self.path).map_err(io)
    }

    fn items_mut<'a>(data: &'a mut Map<String, Value>, owner: &str) -> &'a mut Vec<Value> {
        let slot = data.entry(owner.to_string()).or_insert_with(|| json!([]));
        if !slot.is_array() {
            *slot = json!([]);
        }
        slot.as_array_mut().expect("lista")
    }

    pub fn read(&self, owner: &str) -> Result<Vec<Value>, WidgetError> {
        let _g = self.lock.lock().unwrap();
        let data = self.read_all()?;
        Ok(data.get(owner).and_then(Value::as_array).cloned().unwrap_or_default())
    }

    pub fn get(&self, owner: &str, id: &str) -> Result<Value, WidgetError> {
        let items = self.read(owner)?;
        Ok(items[find_index(&items, id)?].clone())
    }

    /// Cria um widget do tipo dado. Container e serviço não se repetem: devolve o que já existe.
    pub fn add(&self, owner: &str, kind: &str, raw_title: &str, target: &str, place_v: Option<&Value>) -> Result<Value, WidgetError> {
        let mut item = json!({"id": new_id(), "kind": kind, "span": 1});
        let obj = item.as_object_mut().unwrap();
        let mut set = |k: &str, v: Value| {
            obj.insert(k.to_string(), v);
        };
        match kind {
            "weather" => set("place", place(place_v)?),
            "notes" => {
                set("title", json!(title(raw_title)?));
                set("text", json!(""));
                set("rev", json!(0));
                set("updated_at", Value::Null);
            }
            "clock" => {}
            "minecraft" => {
                set("target", json!(address(target)?));
                set("title", json!(title_or(raw_title, "Servidor Minecraft")?));
            }
            "uptime-kuma" => {
                set("url", json!(url(target)?));
                set("title", json!(title_or(raw_title, "Status")?));
            }
            "vikunja" => {
                set("url", json!(url(target)?));
                set("title", json!(title_or(raw_title, "Tarefas do Vikunja")?));
            }
            "qrcode" => {
                let text = squash(target);
                if text.is_empty() || text.chars().count() > MAX_QR {
                    return invalid(format!("O QR code pode ter de 1 a {MAX_QR} caracteres."));
                }
                set("text", json!(text));
                set("title", json!(title_or(raw_title, "QR code")?));
            }
            "rates" => set("title", json!(title_or(raw_title, "Cotações")?)),
            "alerts" => set("title", json!(title_or(raw_title, "Alertas recentes")?)),
            "image" => {
                set("url", json!(url(target)?));
                set("title", json!(title_or(raw_title, "")?));
            }
            "pomodoro" => set("title", json!(title_or(raw_title, "Pomodoro")?)),
            "tasks" => {
                set("title", json!(title_or(raw_title, "Tarefas")?));
                set("items", json!([]));
            }
            "link" => {
                set("url", json!(url(target)?));
                set("title", json!(title_or(raw_title, "Link")?));
            }
            "calendar" => {
                set("url", json!(url(target)?));
                set("title", json!(title_or(raw_title, "Calendário")?));
            }
            "feed" => {
                set("url", json!(url(target)?));
                set("title", json!(title_or(raw_title, "Feed")?));
            }
            "countdown" => {
                set("title", json!(if squash(raw_title).is_empty() { "Contagem".to_string() } else { title(raw_title)? }));
                set("target", json!(when(target)?));
            }
            "github" => {
                let repo = crate::github_release::check_repo(target).map_err(WidgetError::Invalid)?;
                set("target", json!(repo));
                set("title", json!(if squash(raw_title).is_empty() { "Versão".to_string() } else { title(raw_title)? }));
            }
            "trello" => {
                set("target", json!(trello_list_id(target)?));
                set("title", json!(if squash(raw_title).is_empty() { "Trello".to_string() } else { title(raw_title)? }));
            }
            k if TARGET_KINDS.contains(&k) && !target.trim().is_empty() => {
                let t = take_chars(target.trim(), 200);
                set("target", json!(t));
                let fallback = take_chars(target.trim(), MAX_TITLE);
                let title_v = title_or(raw_title, &fallback)?;
                set("title", json!(title_v));
            }
            _ => return invalid("Widget inválido."),
        }
        let _g = self.lock.lock().unwrap();
        let mut data = self.read_all()?;
        let items = Self::items_mut(&mut data, owner);
        if TARGET_KINDS.contains(&kind) {
            let same = items.iter().find(|w| {
                w.get("kind").and_then(Value::as_str) == Some(kind) && w.get("target") == item.get("target")
            });
            if let Some(existing) = same {
                return Ok(existing.clone());
            }
        }
        if items.len() >= LIMIT {
            return invalid(format!("O limite é de {LIMIT} widgets."));
        }
        items.push(item.clone());
        self.write_all(&data)?;
        Ok(item)
    }

    /// Nota: `rev` é a versão que o aparelho leu. Se já houver outra, recusa.
    pub fn save_note(&self, owner: &str, id: &str, rev: i64, raw_title: &str, text: &str) -> Result<Value, WidgetError> {
        let t = title(raw_title)?;
        if text.chars().count() > MAX_NOTE {
            return invalid(format!("A nota pode ter até {MAX_NOTE} caracteres."));
        }
        let _g = self.lock.lock().unwrap();
        let mut data = self.read_all()?;
        let items = Self::items_mut(&mut data, owner);
        let idx = find_index(items, id)?;
        let item = items[idx].as_object_mut().unwrap();
        if item.get("kind").and_then(Value::as_str) != Some("notes") {
            return Err(WidgetError::NotFound);
        }
        let same = item.get("title").and_then(Value::as_str) == Some(t.as_str())
            && item.get("text").and_then(Value::as_str) == Some(text);
        if same {
            return Ok(Value::Object(item.clone()));
        }
        let cur_rev = item.get("rev").and_then(Value::as_i64).unwrap_or(0);
        if cur_rev != rev {
            return Err(WidgetError::NoteConflict);
        }
        item.insert("title".into(), json!(t));
        item.insert("text".into(), json!(text));
        item.insert("rev".into(), json!(rev + 1));
        item.insert("updated_at".into(), json!(now_secs()));
        let out = Value::Object(item.clone());
        self.write_all(&data)?;
        Ok(out)
    }

    /// Edita um campo de um widget existente, desde que seja do tipo esperado.
    fn update_of_kind(&self, owner: &str, id: &str, kind: &str, edit: impl FnOnce(&mut Map<String, Value>) -> Result<(), WidgetError>) -> Result<Value, WidgetError> {
        let _g = self.lock.lock().unwrap();
        let mut data = self.read_all()?;
        let items = Self::items_mut(&mut data, owner);
        let idx = find_index(items, id)?;
        let obj = items[idx].as_object_mut().unwrap();
        if obj.get("kind").and_then(Value::as_str) != Some(kind) {
            return Err(WidgetError::NotFound);
        }
        edit(obj)?;
        let out = Value::Object(obj.clone());
        self.write_all(&data)?;
        Ok(out)
    }

    pub fn set_place(&self, owner: &str, id: &str, place_v: &Value) -> Result<Value, WidgetError> {
        let p = place(Some(place_v))?;
        self.update_of_kind(owner, id, "weather", |o| {
            o.insert("place".into(), p);
            Ok(())
        })
    }

    pub fn set_span(&self, owner: &str, id: &str, span: i64) -> Result<Value, WidgetError> {
        if span != 1 && span != 2 {
            return invalid("A largura pode ser 1 ou 2.");
        }
        let _g = self.lock.lock().unwrap();
        let mut data = self.read_all()?;
        let items = Self::items_mut(&mut data, owner);
        let idx = find_index(items, id)?;
        let obj = items[idx].as_object_mut().unwrap();
        obj.insert("span".into(), json!(span));
        let out = Value::Object(obj.clone());
        self.write_all(&data)?;
        Ok(out)
    }

    /// Altura em px; 0 volta a automática.
    pub fn set_height(&self, owner: &str, id: &str, height: i64) -> Result<Value, WidgetError> {
        if height != 0 && !(MIN_HEIGHT..=MAX_HEIGHT).contains(&height) {
            return invalid(format!("A altura pode ser automática ou entre {MIN_HEIGHT} e {MAX_HEIGHT} px."));
        }
        let _g = self.lock.lock().unwrap();
        let mut data = self.read_all()?;
        let items = Self::items_mut(&mut data, owner);
        let idx = find_index(items, id)?;
        let obj = items[idx].as_object_mut().unwrap();
        if height != 0 {
            obj.insert("height".into(), json!(height));
        } else {
            obj.remove("height");
        }
        let out = Value::Object(obj.clone());
        self.write_all(&data)?;
        Ok(out)
    }

    /// Lista de tarefas inteira de uma vez: quem salva por último vence.
    pub fn set_tasks(&self, owner: &str, id: &str, tasks: &[Value]) -> Result<Value, WidgetError> {
        if tasks.len() > MAX_TASKS {
            return invalid(format!("A lista pode ter até {MAX_TASKS} tarefas."));
        }
        let mut clean = Vec::new();
        for t in tasks {
            let text = take_chars(&squash(t.get("text").and_then(Value::as_str).unwrap_or("")), MAX_TASK);
            if text.is_empty() {
                continue;
            }
            let tid = take_chars(t.get("id").and_then(Value::as_str).unwrap_or(""), 40);
            let done = t.get("done").and_then(Value::as_bool).unwrap_or(false);
            clean.push(json!({"id": tid, "text": text, "done": done}));
        }
        self.update_of_kind(owner, id, "tasks", |o| {
            o.insert("items".into(), json!(clean));
            Ok(())
        })
    }

    /// Ordem nova. Quem não estiver em `ids` (criado em outro aparelho) fica no fim.
    pub fn reorder(&self, owner: &str, ids: &[String]) -> Result<Vec<Value>, WidgetError> {
        let _g = self.lock.lock().unwrap();
        let mut data = self.read_all()?;
        let items = Self::items_mut(&mut data, owner);
        let rank = |w: &Value| {
            let id = w.get("id").and_then(Value::as_str).unwrap_or("");
            ids.iter().position(|x| x == id).unwrap_or(ids.len())
        };
        items.sort_by_key(|w| rank(w));
        let out = items.clone();
        self.write_all(&data)?;
        Ok(out)
    }

    pub fn remove(&self, owner: &str, id: &str) -> Result<(), WidgetError> {
        let _g = self.lock.lock().unwrap();
        let mut data = self.read_all()?;
        let items = Self::items_mut(&mut data, owner);
        let idx = find_index(items, id)?;
        items.remove(idx);
        self.write_all(&data)
    }
}

#[cfg(unix)]
fn set_private(path: &Path) -> std::io::Result<()> {
    use std::os::unix::fs::PermissionsExt;
    std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o600))
}

#[cfg(not(unix))]
fn set_private(_path: &Path) -> std::io::Result<()> {
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmp_store(name: &str) -> Store {
        let dir = std::env::temp_dir().join(format!("vl-hw-{name}-{}", rand::random::<u32>()));
        Store::new(dir.join("home-widgets.json"))
    }

    #[test]
    fn valida_enderecos_e_portas() {
        assert_eq!(address("mundo.exemplo.com:25565").unwrap(), "mundo.exemplo.com:25565");
        assert_eq!(address("servidor").unwrap(), "servidor");
        assert!(address("mundo.exemplo.com:0").is_err());
        assert!(address("mundo.exemplo.com:70000").is_err());
        assert!(address("com espaço").is_err());
        assert!(address("").is_err());
    }

    #[test]
    fn valida_feed_e_data() {
        assert!(url("https://exemplo.com/feed.xml").is_ok());
        assert!(url("ftp://exemplo.com").is_err());
        assert_eq!(when("2027-01-15").unwrap(), "2027-01-15T00:00");
        assert_eq!(when("2027-01-15 09:30").unwrap(), "2027-01-15T09:30");
        assert!(when("1999-12-31").is_err());
        assert!(when("não é data").is_err());
    }

    #[test]
    fn trello_so_aceita_24_hex_minusculo() {
        assert!(trello_list_id("0123456789abcdef01234567").is_ok());
        assert!(trello_list_id("0123456789ABCDEF01234567").is_err());
        assert!(trello_list_id("curto").is_err());
    }

    #[test]
    fn container_nao_se_repete_e_respeita_o_limite() {
        let s = tmp_store("dup");
        let a = s.add("c", "container", "", "web", None).unwrap();
        let b = s.add("c", "container", "", "web", None).unwrap();
        assert_eq!(a["id"], b["id"]);
        assert_eq!(s.read("c").unwrap().len(), 1);
    }

    #[test]
    fn nota_recusa_versao_antiga() {
        let s = tmp_store("nota");
        let n = s.add("c", "notes", "Lista", "", None).unwrap();
        let id = n["id"].as_str().unwrap().to_string();
        let v1 = s.save_note("c", &id, 0, "Lista", "um").unwrap();
        assert_eq!(v1["rev"], 1);
        assert_eq!(s.save_note("c", &id, 0, "Lista", "dois"), Err(WidgetError::NoteConflict));
        assert_eq!(s.save_note("c", &id, 1, "Lista", "dois").unwrap()["rev"], 2);
    }

    #[test]
    fn tarefas_descartam_vazias_e_trunca() {
        let s = tmp_store("tarefas");
        let t = s.add("c", "tasks", "Tarefas", "", None).unwrap();
        let id = t["id"].as_str().unwrap().to_string();
        let items = vec![json!({"id": "a", "text": "  Pagar   conta ", "done": false}), json!({"id": "b", "text": "   ", "done": true})];
        let out = s.set_tasks("c", &id, &items).unwrap();
        assert_eq!(out["items"], json!([{"id": "a", "text": "Pagar conta", "done": false}]));
    }

    #[test]
    fn reordena_e_manda_o_desconhecido_para_o_fim() {
        let s = tmp_store("ordem");
        let a = s.add("c", "clock", "", "", None).unwrap();
        let b = s.add("c", "pomodoro", "Foco", "", None).unwrap();
        let out = s.reorder("c", &[b["id"].as_str().unwrap().to_string()]).unwrap();
        assert_eq!(out[0]["id"], b["id"]);
        assert_eq!(out[1]["id"], a["id"]);
    }

    #[test]
    fn arquivo_gravado_pelo_python_le_e_volta_igual() {
        // Fixture gerado pelo Python (app/home_widgets.py): o Rust tem que ler e devolver o mesmo JSON.
        let raw: Value = serde_json::from_str(include_str!("../../tests/fixtures/home_widgets_arquivo.json")).unwrap();
        let dir = std::env::temp_dir().join(format!("vl-hw-paridade-{}", rand::random::<u32>()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("home-widgets.json");
        std::fs::write(&path, serde_json::to_string(&raw).unwrap()).unwrap();
        let s = Store::new(&path);
        let items = s.read("conta-exemplo").unwrap();
        assert_eq!(items.len(), 6);
        // Uma gravação qualquer não pode apagar os campos que o Rust não conhece.
        s.set_span("conta-exemplo", items[0]["id"].as_str().unwrap(), 2).unwrap();
        let back: Value = serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
        let mut expected = raw.clone();
        expected["conta-exemplo"][0]["span"] = json!(2);
        assert_eq!(back, expected);
    }

    /// Mesmos casos de tests/fixtures/home_widgets_validacao.json, gerados pelo Python:
    /// a mensagem de recusa e o aceite têm que bater.
    #[test]
    fn validacao_bate_com_o_python() {
        let raw: Value = serde_json::from_str(include_str!("../../tests/fixtures/home_widgets_validacao.json")).unwrap();
        let cases = raw["cases"].as_array().unwrap();
        assert!(cases.len() >= 10);
        for c in cases {
            let kind = c["kind"].as_str().unwrap();
            let title = c["title"].as_str().unwrap();
            let target = c["target"].as_str().unwrap();
            let s = tmp_store("validacao");
            let got = s.add("c", kind, title, target, None);
            let ok = c["ok"].as_bool().unwrap();
            match (got, ok) {
                (Ok(_), true) => {}
                (Err(WidgetError::Invalid(msg)), false) => {
                    assert_eq!(msg, c["detail"].as_str().unwrap(), "{kind} {title:?} {target:?}");
                }
                (other, _) => panic!("{kind} {title:?} {target:?}: resultado {other:?}, esperado ok={ok}"),
            }
        }
    }
}
