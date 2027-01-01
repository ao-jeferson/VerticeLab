//! Notas de versão do próprio VerticeLab, igual a app/release_notes.py: versão instalada, anteriores e a próxima.
//! Fontes públicas: o CHANGELOG.md do repositório e as releases no GitHub. Guardado em memória por uma hora.

use serde_json::{json, Value};
use std::{
    sync::Mutex,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

const TTL: f64 = 3600.0;
const LIMIT: usize = 200_000;
const UNRELEASED: &str = "Não lançado";

static CACHE: Mutex<Option<(f64, Value)>> = Mutex::new(None);

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// Versão do VerticeLab, lida de app/version.py (a mesma fonte do Python).
pub fn app_version() -> String {
    include_str!("../../app/version.py")
        .lines()
        .find_map(|l| l.strip_prefix("VERSION = \"").and_then(|r| r.strip_suffix('"')))
        .unwrap_or("0.0.0")
        .to_string()
}

fn repo() -> String {
    std::env::var("VERTICELAB_REPO_ATUALIZACAO").unwrap_or_else(|_| "ao-jeferson/VerticeLab".into())
}

/// `v1.2.3` no início do texto, sem o `v` e com os três números. Devolve o tamanho consumido.
fn tag_len(text: &str) -> Option<usize> {
    let rest = text.strip_prefix('v')?;
    let mut len = 1;
    let mut parts = 0;
    for part in rest.split('.').take(3) {
        let digits: usize = part.chars().take_while(|c| c.is_ascii_digit()).count();
        if digits == 0 {
            return None;
        }
        len += digits;
        parts += 1;
        if parts < 3 {
            len += 1; // o ponto
        }
        if parts == 3 {
            break;
        }
    }
    (parts == 3).then_some(len)
}

fn tag_key(tag: &str) -> (i64, i64, i64) {
    if tag_len(tag) == Some(tag.len()) {
        let nums: Vec<i64> = tag[1..].split('.').map(|p| p.parse().unwrap_or(0)).collect();
        (nums[0], nums[1], nums[2])
    } else {
        (0, 0, 0)
    }
}

/// Título de uma seção: "vX.Y.Z — título" ou "vX.Y.Z". None quando a linha não é cabeçalho de versão.
fn parse_header(line: &str) -> Option<(bool, String, String)> {
    let rest = line.strip_prefix("## ")?.trim_end();
    if rest == UNRELEASED {
        return Some((true, String::new(), String::new()));
    }
    let len = tag_len(rest)?;
    let tail = &rest[len..];
    if tail.is_empty() {
        return Some((false, rest[..len].to_string(), String::new()));
    }
    let after_ws = tail.trim_start_matches(|c: char| c.is_whitespace());
    if after_ws.len() == tail.len() {
        return None;
    }
    let title = after_ws.strip_prefix('—')?;
    if !title.starts_with(char::is_whitespace) {
        return None;
    }
    Some((false, rest[..len].to_string(), title.trim().to_string()))
}

/// Seções do CHANGELOG: a próxima versão (sem número) e cada versão, com o texto abaixo do cabeçalho.
pub fn sections(changelog: &str) -> Vec<Value> {
    let mut found: Vec<Value> = Vec::new();
    let mut texts: Vec<Vec<String>> = Vec::new();
    for line in changelog.lines() {
        match parse_header(line) {
            Some((true, _, _)) => {
                found.push(json!({"versao": "", "tag": "", "titulo": "Próxima versão", "data": "", "texto": "", "proxima": true}));
                texts.push(Vec::new());
            }
            Some((false, tag, titulo)) => {
                found.push(json!({"versao": tag[1..].to_string(), "tag": tag, "titulo": titulo, "data": "", "texto": "", "proxima": false}));
                texts.push(Vec::new());
            }
            None => {
                if let Some(current) = texts.last_mut() {
                    current.push(line.to_string());
                }
            }
        }
    }
    for (item, lines) in found.iter_mut().zip(texts) {
        item["texto"] = json!(lines.join("\n").trim().to_string());
    }
    found
}

/// Releases publicadas (sem rascunho e só com tag de versão): tag → data, link e texto.
pub fn releases(list: &[Value]) -> Value {
    let mut out = serde_json::Map::new();
    for item in list {
        let tag = item.get("tag_name").and_then(Value::as_str).unwrap_or("");
        let draft = item.get("draft").and_then(Value::as_bool).unwrap_or(false);
        if tag_len(tag) == Some(tag.len()) && !draft {
            out.insert(
                tag.to_string(),
                json!({
                    "data": item.get("published_at").and_then(Value::as_str).unwrap_or(""),
                    "link": item.get("html_url").and_then(Value::as_str).unwrap_or(""),
                    "texto": item.get("body").and_then(Value::as_str).unwrap_or("").trim(),
                }),
            );
        }
    }
    Value::Object(out)
}

/// Junta CHANGELOG e releases numa resposta só. Pura: não lê rede.
pub fn montar(secoes: &[Value], publicadas: &Value, erros: &[String], versao: &str) -> Value {
    let publicadas_map = publicadas.as_object().cloned().unwrap_or_default();
    let mut versoes: Vec<Value> = Vec::new();
    let mut vistas: Vec<String> = Vec::new();
    for item in secoes {
        if item["proxima"].as_bool().unwrap_or(false) {
            let mut v = item.clone();
            v["link"] = json!("");
            versoes.push(v);
            continue;
        }
        let tag = item["tag"].as_str().unwrap_or("").to_string();
        let rel = publicadas_map.get(&tag).cloned().unwrap_or(json!({}));
        vistas.push(tag);
        let texto = item["texto"].as_str().unwrap_or("");
        let mut v = item.clone();
        v["data"] = rel.get("data").cloned().unwrap_or(json!(""));
        v["link"] = rel.get("link").cloned().unwrap_or(json!(""));
        v["texto"] = if texto.is_empty() { rel.get("texto").cloned().unwrap_or(json!("")) } else { json!(texto) };
        versoes.push(v);
    }
    for (tag, rel) in &publicadas_map {
        if !vistas.contains(tag) {
            versoes.push(json!({
                "versao": tag[1..].to_string(), "tag": tag, "titulo": "",
                "data": rel["data"], "link": rel["link"], "texto": rel["texto"], "proxima": false,
            }));
        }
    }
    versoes.retain(|v| v["proxima"].as_bool().unwrap_or(false) || !v["texto"].as_str().unwrap_or("").is_empty());
    versoes.sort_by_key(|v| {
        let proxima = v["proxima"].as_bool().unwrap_or(false);
        let (a, b, c) = tag_key(v["tag"].as_str().unwrap_or(""));
        (!proxima, -a, -b, -c)
    });
    let instalada = format!("v{versao}");
    for v in versoes.iter_mut() {
        let flag = v["tag"].as_str() == Some(instalada.as_str()) && !v["proxima"].as_bool().unwrap_or(false);
        v["instalada"] = json!(flag);
    }
    json!({"versao": versao, "versoes": versoes, "erro": erros.join("; ")})
}

async fn get_text(http: &reqwest::Client, url: &str) -> Result<String, String> {
    let mut resp = http
        .get(url)
        .header("Accept", "application/vnd.github+json")
        .header("User-Agent", "VerticeLab")
        .timeout(Duration::from_secs(15))
        .send()
        .await
        .and_then(|r| r.error_for_status())
        .map_err(|e| e.to_string())?;
    let mut body: Vec<u8> = Vec::new();
    while let Some(chunk) = resp.chunk().await.map_err(|e| e.to_string())? {
        let room = LIMIT.saturating_sub(body.len());
        body.extend_from_slice(&chunk[..chunk.len().min(room)]);
        if body.len() >= LIMIT {
            break;
        }
    }
    Ok(String::from_utf8_lossy(&body).into_owned())
}

async fn build(http: &reqwest::Client) -> Value {
    let repo = repo();
    let mut erros: Vec<String> = Vec::new();
    // Erro com texto fixo, igual ao Python: a mensagem da biblioteca difere entre os lados.
    let secoes = match get_text(http, &format!("https://raw.githubusercontent.com/{repo}/main/CHANGELOG.md")).await {
        Ok(text) => sections(&text),
        Err(_) => {
            erros.push("não consegui ler o CHANGELOG".into());
            Vec::new()
        }
    };
    let publicadas = match get_text(http, &format!("https://api.github.com/repos/{repo}/releases?per_page=30")).await {
        Ok(text) => match serde_json::from_str::<Vec<Value>>(&text) {
            Ok(list) => releases(&list),
            Err(_) => {
                erros.push("não consegui ler as releases do GitHub".into());
                json!({})
            }
        },
        Err(_) => {
            erros.push("não consegui ler as releases do GitHub".into());
            json!({})
        }
    };
    montar(&secoes, &publicadas, &erros, &app_version())
}

/// Cache compartilhado com o Python no volume de dados: quem lê primeiro
/// guarda por uma hora e os dois lados devolvem o mesmo texto. [R3]
fn cache_file() -> std::path::PathBuf {
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    std::path::PathBuf::from(dir).join("release-notes-cache.json")
}

fn cache_ler() -> Option<Value> {
    let texto = std::fs::read_to_string(cache_file()).ok()?;
    let dados: Value = serde_json::from_str(&texto).ok()?;
    let em = dados["em"].as_f64()?;
    if now() - em <= TTL {
        Some(dados["dados"].clone())
    } else {
        None
    }
}

fn cache_gravar(value: &Value) {
    let file = cache_file();
    if let Some(dir) = file.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let tmp = file.with_extension("tmp");
    let texto = json!({"em": now(), "dados": value}).to_string();
    if std::fs::write(&tmp, texto).is_ok() {
        let _ = std::fs::rename(&tmp, &file);
    }
}

/// Notas com cache de uma hora, compartilhado com o Python.
pub async fn view(http: &reqwest::Client) -> Value {
    if let Some(value) = cache_ler() {
        return value;
    }
    if let Some((at, value)) = CACHE.lock().unwrap().as_ref() {
        if now() - at <= TTL {
            return value.clone();
        }
    }
    let value = build(http).await;
    cache_gravar(&value);
    *CACHE.lock().unwrap() = Some((now(), value.clone()));
    value
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Os mesmos casos que o Python lê de tests/fixtures/notas_versao_casos.json.
    #[test]
    fn casos_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/notas_versao_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            match caso["tipo"].as_str().unwrap() {
                "secoes" => assert_eq!(sections(caso["entrada"].as_str().unwrap()), caso["esperado"].as_array().unwrap().clone(), "{nome}"),
                "releases" => assert_eq!(releases(caso["entrada"].as_array().unwrap()), caso["esperado"], "{nome}"),
                _ => {
                    let e = &caso["entrada"];
                    let erros: Vec<String> = e["erros"].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect();
                    let got = montar(e["secoes"].as_array().unwrap(), &e["publicadas"], &erros, e["versao"].as_str().unwrap());
                    assert_eq!(got, caso["esperado"], "{nome}");
                }
            }
        }
    }

    #[test]
    fn versao_vem_do_app_version() {
        assert_eq!(app_version(), "4.17.0");
    }
}
