//! Feed RSS, Atom ou JSON Feed, igual a app/feeds.py. O servidor busca, lê e guarda 15 minutos.

use crate::remote;
use chrono::{DateTime, NaiveDateTime, TimeZone, Utc};
use roxmltree::Node;
use serde_json::{json, Value};
use std::{
    sync::Mutex,
    time::{SystemTime, UNIX_EPOCH},
};

const FRESH: f64 = 15.0 * 60.0;
const USABLE: f64 = 6.0 * 3600.0;
const MAX_ITEMS: usize = 5;
const MAX_CACHED: usize = 100;
const ATOM: &str = "http://www.w3.org/2005/Atom";
const NOT_FEED: &str = "O conteúdo do endereço não é um feed válido.";

static CACHE: Mutex<Vec<(String, Value)>> = Mutex::new(Vec::new());

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

fn when(raw: &str) -> Option<f64> {
    if raw.is_empty() {
        return None;
    }
    let secs = |d: DateTime<chrono::FixedOffset>| d.timestamp() as f64 + d.timestamp_subsec_micros() as f64 / 1e6;
    if let Ok(d) = DateTime::parse_from_rfc2822(raw) {
        return Some(secs(d));
    }
    let iso = raw.replace('Z', "+00:00");
    if let Ok(d) = DateTime::parse_from_rfc3339(&iso) {
        return Some(secs(d));
    }
    NaiveDateTime::parse_from_str(&iso, "%Y-%m-%dT%H:%M:%S%.f")
        .ok()
        .map(|n| Utc.from_utc_datetime(&n).timestamp() as f64)
}

/// Texto direto do elemento, com espaços juntados como no Python (" ".join(text.split())).
fn text_of(node: Option<Node>) -> String {
    node.and_then(|n| n.text()).map(|t| t.split_whitespace().collect::<Vec<_>>().join(" ")).unwrap_or_default()
}

fn child<'a, 'i>(node: Node<'a, 'i>, name: &str, ns: Option<&str>) -> Option<Node<'a, 'i>> {
    node.children().find(|c| c.is_element() && c.tag_name().name() == name && c.tag_name().namespace() == ns)
}

fn children<'a, 'i>(node: Node<'a, 'i>, name: &'static str, ns: Option<&'static str>) -> Vec<Node<'a, 'i>> {
    node.children()
        .filter(|c| c.is_element() && c.tag_name().name() == name && c.tag_name().namespace() == ns)
        .collect()
}

fn parse_xml(body: &[u8]) -> Result<Value, String> {
    let raw = String::from_utf8_lossy(body);
    let doc = roxmltree::Document::parse(&raw).map_err(|_| NOT_FEED.to_string())?;
    let root = doc.root_element();
    if root.tag_name().name() == "feed" && root.tag_name().namespace() == Some(ATOM) {
        let title = text_of(child(root, "title", Some(ATOM))).to_string();
        let title = if title.is_empty() { "Feed".into() } else { title };
        let items: Vec<Value> = children(root, "entry", Some(ATOM))
            .into_iter()
            .map(|e| {
                let t = text_of(child(e, "title", Some(ATOM)));
                let updated = text_of(child(e, "updated", Some(ATOM)));
                let stamp = if updated.is_empty() { text_of(child(e, "published", Some(ATOM))) } else { updated };
                json!({
                    "title": if t.is_empty() { "(sem título)".into() } else { t },
                    "link": atom_link(e),
                    "at": when(&stamp),
                })
            })
            .collect();
        return Ok(json!({"title": title, "items": items}));
    }
    let channel = child(root, "channel", None);
    if root.tag_name().name() != "rss" || root.tag_name().namespace().is_some() || channel.is_none() {
        return Err("O endereço não tem um feed RSS ou Atom.".into());
    }
    let channel = channel.unwrap();
    let title = text_of(child(channel, "title", None));
    let items: Vec<Value> = children(channel, "item", None)
        .into_iter()
        .map(|e| {
            let t = text_of(child(e, "title", None));
            json!({
                "title": if t.is_empty() { "(sem título)".into() } else { t },
                "link": text_of(child(e, "link", None)),
                "at": when(&text_of(child(e, "pubDate", None))),
            })
        })
        .collect();
    Ok(json!({"title": if title.is_empty() { "Feed".into() } else { title }, "items": items}))
}

fn atom_link(entry: Node) -> String {
    for link in children(entry, "link", Some(ATOM)) {
        let rel = link.attribute("rel").unwrap_or("alternate");
        if rel == "alternate" {
            if let Some(href) = link.attribute("href").filter(|h| !h.is_empty()) {
                return href.to_string();
            }
        }
    }
    String::new()
}

/// Primeiro valor "verdadeiro" (texto não vazio) entre as chaves, como `a or b` no Python.
fn first_text(obj: &Value, keys: &[&str]) -> String {
    keys.iter()
        .filter_map(|k| obj.get(*k))
        .find_map(|v| match v {
            Value::String(s) if !s.is_empty() => Some(s.clone()),
            Value::Number(n) => Some(n.to_string()),
            Value::Bool(true) => Some("True".to_string()),
            _ => None,
        })
        .unwrap_or_default()
}

fn parse_json(data: &Value) -> Result<Value, String> {
    let object = data.as_object().ok_or_else(|| NOT_FEED.to_string())?;
    let Some(raw_items) = object.get("items").and_then(Value::as_array) else {
        return Err("O endereço não tem um JSON Feed.".into());
    };
    let items: Vec<Value> = raw_items
        .iter()
        .filter(|i| i.is_object())
        .map(|i| {
            let title = first_text(i, &["title", "summary"]);
            let title = if title.is_empty() { "(sem título)".to_string() } else { title };
            let date = first_text(i, &["date_published"]);
            json!({
                "title": title.chars().take(300).collect::<String>(),
                "link": first_text(i, &["url", "external_url"]),
                "at": when(&date),
            })
        })
        .collect();
    let title = first_text(data, &["title"]);
    let title = if title.is_empty() { "Feed".to_string() } else { title };
    Ok(json!({"title": title.chars().take(200).collect::<String>(), "items": items}))
}

/// Lê o corpo (XML ou JSON, pelo tipo de conteúdo) e limita a 5 itens.
pub fn view(body: &[u8], kind: &str) -> Result<Value, String> {
    let mut view = if kind.contains("json") {
        let data: Value = serde_json::from_slice(body).map_err(|_| NOT_FEED.to_string())?;
        parse_json(&data)?
    } else {
        parse_xml(body)?
    };
    if let Some(items) = view["items"].as_array_mut() {
        items.truncate(MAX_ITEMS);
    }
    Ok(view)
}

fn cache_get(url: &str) -> Option<Value> {
    CACHE.lock().unwrap().iter().find(|(u, _)| u == url).map(|(_, v)| v.clone())
}

fn cache_put(url: &str, value: Value) {
    let mut cache = CACHE.lock().unwrap();
    if let Some(slot) = cache.iter_mut().find(|(u, _)| u == url) {
        slot.1 = value;
        return;
    }
    if cache.len() >= MAX_CACHED {
        cache.remove(0);
    }
    cache.push((url.to_string(), value));
}

/// Leitura com cache. Qualquer falha (rede ou conteúdo) usa a última leitura por até 6 horas.
pub async fn read(url: &str) -> Result<Value, String> {
    let hit = cache_get(url);
    let age = |h: &Value| now() - h["at"].as_f64().unwrap_or(0.0);
    if let Some(h) = &hit {
        if age(h) < FRESH {
            return Ok(h.clone());
        }
    }
    let result = match remote::fetch(url).await {
        Ok((body, kind)) => view(&body, &kind),
        Err(msg) => Err(msg),
    };
    match result {
        Ok(mut v) => {
            v["at"] = json!(now());
            cache_put(url, v.clone());
            Ok(v)
        }
        Err(msg) => match hit.filter(|h| age(h) < USABLE) {
            Some(h) => Ok(h),
            None => Err(msg),
        },
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Os mesmos casos que o Python lê de tests/fixtures/feed_casos.json.
    #[test]
    fn casos_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/feed_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            let texto = caso["texto"].as_str().unwrap().as_bytes();
            let tipo = caso["tipo"].as_str().unwrap();
            match caso.get("esperado_erro") {
                Some(erro) => assert_eq!(view(texto, tipo).unwrap_err(), erro.as_str().unwrap(), "{nome}"),
                None => assert_eq!(view(texto, tipo).unwrap(), caso["esperado"], "{nome}"),
            }
        }
    }
}
