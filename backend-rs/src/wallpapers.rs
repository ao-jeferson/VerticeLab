//! Papéis de parede enviados (app/wallpapers.py): regras, limites, tipo pelo conteúdo e índice.
//! Ainda sem rota ligada: as rotas e a conferência com imagem real vêm no próximo passo.
//! Escritores do índice: envio, remoção de uma imagem e remoção de conta (remove_all/remove
//! do Python, que continuam no Python até a [R11]).

use rand::Rng;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{collections::BTreeMap, fs, path::{Path, PathBuf}, sync::Mutex, time::{SystemTime, UNIX_EPOCH}};

pub const MAX_BYTES: usize = 8 * 1024 * 1024;
pub const MAX_PER_USER: usize = 20;
static LOCK: Mutex<()> = Mutex::new(());

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Item {
    pub owner: String,
    pub name: String,
    pub ext: String,
    pub size: u64,
    pub created_at: f64,
}

/// Erro com o código HTTP, como WallpaperError do Python.
#[derive(Debug, PartialEq)]
pub struct WallpaperError {
    pub status: u16,
    pub message: String,
}

fn fail(status: u16, message: &str) -> WallpaperError {
    WallpaperError { status, message: message.to_string() }
}

/// Tipo pelo conteúdo, não pelo nome. SVG fica de fora porque pode conter script.
pub fn sniff(data: &[u8]) -> Option<&'static str> {
    if data.starts_with(b"\xff\xd8\xff") {
        Some("jpg")
    } else if data.starts_with(b"\x89PNG\r\n\x1a\n") {
        Some("png")
    } else if data.len() >= 12 && &data[0..4] == b"RIFF" && &data[8..12] == b"WEBP" {
        Some("webp")
    } else {
        None
    }
}

pub fn media_type(ext: &str) -> Option<&'static str> {
    match ext {
        "jpg" => Some("image/jpeg"),
        "png" => Some("image/png"),
        "webp" => Some("image/webp"),
        _ => None,
    }
}

/// Nome sem caracteres de controle, aparado e com no máximo 60 caracteres. Vazio vira "Imagem enviada".
pub fn clean_name(raw: &str) -> String {
    let sem_controle: String = raw.chars().filter(|c| !c.is_control()).collect();
    let aparado: String = sem_controle.trim().chars().take(60).collect();
    if aparado.is_empty() { "Imagem enviada".into() } else { aparado }
}

pub fn dir() -> PathBuf {
    let base = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    PathBuf::from(base).join("wallpapers")
}

fn read_index(dir: &Path) -> Result<BTreeMap<String, Item>, String> {
    let path = dir.join("index.json");
    match fs::read_to_string(&path) {
        Ok(t) => serde_json::from_str(&t).map_err(|e| e.to_string()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(BTreeMap::new()),
        Err(e) => Err(e.to_string()),
    }
}

fn write_file(path: &Path, data: &[u8]) -> Result<(), String> {
    let tmp = path.with_file_name(format!("{}.tmp", path.file_name().unwrap().to_string_lossy()));
    fs::write(&tmp, data).map_err(|e| e.to_string())?;
    fs::rename(&tmp, path).map_err(|e| e.to_string())
}

fn save_index(dir: &Path, index: &BTreeMap<String, Item>) -> Result<(), String> {
    let text = serde_json::to_string_pretty(index).map_err(|e| e.to_string())?;
    write_file(&dir.join("index.json"), text.as_bytes())
}

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

fn new_key() -> String {
    let mut rng = rand::thread_rng();
    (0..32).map(|_| char::from_digit(rng.gen_range(0..16), 16).unwrap()).collect()
}

fn view(key: &str, item: &Item) -> Value {
    json!({"id": key, "name": item.name, "size": item.size, "url": format!("/api/wallpapers/{key}")})
}

/// Lista do dono, mais novas primeiro. Só mostra o que é dele.
pub fn list_for(dir: &Path, owner: &str) -> Result<Vec<Value>, String> {
    let _g = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let index = read_index(dir)?;
    let mut itens: Vec<(&String, &Item)> = index.iter().filter(|(_, v)| v.owner == owner).collect();
    itens.sort_by(|a, b| b.1.created_at.partial_cmp(&a.1.created_at).unwrap_or(std::cmp::Ordering::Equal));
    Ok(itens.into_iter().map(|(k, v)| view(k, v)).collect())
}

/// Guarda uma imagem do dono. Recusa tamanho, tipo que não é imagem e o limite por conta.
pub fn add(dir: &Path, owner: &str, raw_name: &str, data: &[u8]) -> Result<Value, WallpaperError> {
    if data.len() > MAX_BYTES {
        return Err(fail(413, "Imagem maior que 8 MB."));
    }
    let ext = sniff(data).ok_or_else(|| fail(415, "Formato não aceito. Use JPG, PNG ou WebP."))?;
    let nome = clean_name(raw_name);
    let _g = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let mut index = read_index(dir).map_err(|m| fail(500, &m))?;
    if index.values().filter(|v| v.owner == owner).count() >= MAX_PER_USER {
        return Err(fail(409, "Limite de 20 imagens atingido. Remova uma para enviar outra."));
    }
    fs::create_dir_all(dir).map_err(|e| fail(507, &e.to_string()))?;
    let key = new_key();
    write_file(&dir.join(format!("{key}.{ext}")), data).map_err(|m| fail(507, &m))?;
    let item = Item { owner: owner.into(), name: nome, ext: ext.into(), size: data.len() as u64, created_at: now() };
    index.insert(key.clone(), item.clone());
    save_index(dir, &index).map_err(|m| fail(507, &m))?;
    Ok(view(&key, &item))
}

/// Arquivo e tipo da imagem, só para o dono. None quando não é dele ou não existe.
pub fn find(dir: &Path, owner: &str, key: &str) -> Option<(PathBuf, &'static str)> {
    let _g = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let index = read_index(dir).ok()?;
    let item = index.get(key)?;
    if item.owner != owner {
        return None;
    }
    let path = dir.join(format!("{key}.{}", item.ext));
    if path.is_file() { media_type(&item.ext).map(|m| (path, m)) } else { None }
}

/// Remove uma imagem do dono (ou todas as dele, sem chave). Devolve quantas saíram.
pub fn remove(dir: &Path, owner: &str, key: Option<&str>) -> Result<usize, String> {
    let _g = LOCK.lock().unwrap_or_else(|p| p.into_inner());
    let mut index = read_index(dir)?;
    let sair: Vec<String> = index
        .iter()
        .filter(|(k, v)| v.owner == owner && key.map_or(true, |x| x == k.as_str()))
        .map(|(k, _)| k.clone())
        .collect();
    for k in &sair {
        let item = index.remove(k).unwrap();
        let _ = fs::remove_file(dir.join(format!("{k}.{}", item.ext)));
    }
    if !sair.is_empty() {
        save_index(dir, &index)?;
    }
    Ok(sair.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pasta(tag: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("vl-wall-{}-{tag}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        d
    }

    const PNG: &[u8] = b"\x89PNG\r\n\x1a\nresto";

    #[test]
    fn tipo_pelo_conteudo() {
        assert_eq!(sniff(b"\xff\xd8\xffx"), Some("jpg"));
        assert_eq!(sniff(PNG), Some("png"));
        assert_eq!(sniff(b"RIFF\0\0\0\0WEBPx"), Some("webp"));
        assert_eq!(sniff(b"<svg onload=alert(1)>"), None);
        assert_eq!(sniff(b"RIFF"), None);
    }

    #[test]
    fn nome_limpo() {
        assert_eq!(clean_name("  foto\u{0007} praia  "), "foto praia");
        assert_eq!(clean_name("   "), "Imagem enviada");
        assert_eq!(clean_name(&"a".repeat(80)).chars().count(), 60);
    }

    #[test]
    fn envia_lista_acha_e_remove_so_do_dono() {
        let d = pasta("ciclo");
        let v = add(&d, "ana", "praia", PNG).unwrap();
        let key = v["id"].as_str().unwrap().to_string();
        assert_eq!(list_for(&d, "ana").unwrap().len(), 1);
        assert!(list_for(&d, "bia").unwrap().is_empty());
        assert!(find(&d, "bia", &key).is_none());
        let (caminho, tipo) = find(&d, "ana", &key).unwrap();
        assert!(caminho.is_file());
        assert_eq!(tipo, "image/png");
        assert_eq!(remove(&d, "bia", Some(&key)).unwrap(), 0);
        assert_eq!(remove(&d, "ana", Some(&key)).unwrap(), 1);
        assert!(find(&d, "ana", &key).is_none());
    }

    #[test]
    fn recusa_tamanho_formato_e_limite() {
        let d = pasta("recusa");
        assert_eq!(add(&d, "ana", "x", b"<svg>").unwrap_err().status, 415);
        let grande = vec![0u8; MAX_BYTES + 1];
        assert_eq!(add(&d, "ana", "x", &grande).unwrap_err().status, 413);
        for _ in 0..MAX_PER_USER {
            add(&d, "ana", "x", PNG).unwrap();
        }
        assert_eq!(add(&d, "ana", "x", PNG).unwrap_err().status, 409);
        assert!(add(&d, "bia", "x", PNG).is_ok());
    }
}

// ----- Rotas (axum). O corpo é a imagem crua; o nome vem na query, como no Python.

use crate::{auth::SessionUser, err, AppState};
use axum::{
    body::Bytes,
    extract::{Extension, Path as UrlPath, Query, State},
    http::{header, StatusCode},
    response::{IntoResponse, Response},
    Json,
};

#[derive(Deserialize)]
pub struct NameQuery {
    #[serde(default)]
    pub name: String,
}

pub async fn list(State(_st): State<AppState>, Extension(user): Extension<SessionUser>) -> Response {
    match list_for(&dir(), &user.username) {
        Ok(itens) => Json(json!({"wallpapers": itens, "max_bytes": MAX_BYTES, "max_items": MAX_PER_USER})).into_response(),
        Err(m) => err(StatusCode::INTERNAL_SERVER_ERROR, m),
    }
}

pub async fn upload(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    Query(q): Query<NameQuery>,
    corpo: Bytes,
) -> Response {
    match add(&dir(), &user.username, &q.name, &corpo) {
        Ok(view) => Json(view).into_response(),
        Err(e) => err(StatusCode::from_u16(e.status).unwrap_or(StatusCode::BAD_REQUEST), e.message),
    }
}

pub async fn file(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    UrlPath(key): UrlPath<String>,
) -> Response {
    let Some((caminho, tipo)) = find(&dir(), &user.username, &key) else {
        return err(StatusCode::NOT_FOUND, "Imagem não encontrada.");
    };
    match fs::read(&caminho) {
        Ok(bytes) => (
            [
                (header::CONTENT_TYPE, tipo.to_string()),
                (header::CACHE_CONTROL, "private, max-age=86400".to_string()),
                (header::HeaderName::from_static("x-content-type-options"), "nosniff".to_string()),
            ],
            bytes,
        )
            .into_response(),
        Err(_) => err(StatusCode::NOT_FOUND, "Imagem não encontrada."),
    }
}

pub async fn delete(
    State(_st): State<AppState>,
    Extension(user): Extension<SessionUser>,
    UrlPath(key): UrlPath<String>,
) -> Response {
    match remove(&dir(), &user.username, Some(&key)) {
        Ok(0) => err(StatusCode::NOT_FOUND, "Imagem não encontrada."),
        Ok(_) => Json(json!({"status": "ok"})).into_response(),
        Err(m) => err(StatusCode::INTERNAL_SERVER_ERROR, m),
    }
}
