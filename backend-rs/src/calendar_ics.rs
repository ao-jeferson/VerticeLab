//! Próximos eventos de um calendário .ics, igual a app/calendar_ics.py.
//! Eventos que se repetem (RRULE) ficam de fora. Leitura guardada 15 minutos.

use crate::remote;
use chrono::{NaiveDate, NaiveDateTime, TimeZone, Utc};
use chrono_tz::Tz;
use serde_json::{json, Value};
use std::{
    collections::HashMap,
    sync::Mutex,
    time::{SystemTime, UNIX_EPOCH},
};

const FRESH: f64 = 15.0 * 60.0;
const USABLE: f64 = 6.0 * 3600.0;
const MAX_EVENTS: usize = 5;
const MAX_CACHED: usize = 50;

/// Ordem de inserção, como o dict do Python: ao encher, sai o mais antigo.
static CACHE: Mutex<Vec<(String, Value)>> = Mutex::new(Vec::new());

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

fn unfold(text: &str) -> Vec<String> {
    let text = text.replace("\r\n", "\n");
    let mut lines: Vec<String> = Vec::new();
    for raw in text.split('\n') {
        if (raw.starts_with(' ') || raw.starts_with('\t')) && !lines.is_empty() {
            lines.last_mut().unwrap().push_str(&raw[1..]);
        } else if !raw.is_empty() {
            lines.push(raw.to_string());
        }
    }
    lines
}

fn prop(line: &str) -> (String, HashMap<String, String>, String) {
    let (head, value) = line.split_once(':').unwrap_or((line, ""));
    let mut parts = head.split(';');
    let name = parts.next().unwrap_or("").to_uppercase();
    let mut options = HashMap::new();
    for p in parts {
        if let Some((k, v)) = p.split_once('=') {
            options.insert(k.to_string(), v.to_string());
        }
    }
    (name, options, value.to_string())
}

fn text(value: &str) -> String {
    value
        .replace("\\n", " ")
        .replace("\\N", " ")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
        .trim()
        .chars()
        .take(200)
        .collect()
}

/// (momento em segundos, dia inteiro?). None quando a data não se lê.
fn start(value: &str, options: &HashMap<String, String>) -> Option<(f64, bool)> {
    if value.chars().count() == 8 {
        let day = NaiveDate::parse_from_str(value, "%Y%m%d").ok()?.and_hms_opt(0, 0, 0)?;
        return Some((Utc.from_utc_datetime(&day).timestamp() as f64, true));
    }
    if value.ends_with('Z') {
        let at = NaiveDateTime::parse_from_str(value, "%Y%m%dT%H%M%SZ").ok()?;
        return Some((Utc.from_utc_datetime(&at).timestamp() as f64, false));
    }
    let naive = NaiveDateTime::parse_from_str(value, "%Y%m%dT%H%M%S").ok()?;
    let zone: Option<Tz> = options.get("TZID").and_then(|z| z.parse::<Tz>().ok());
    let at = match zone {
        Some(tz) => tz.from_local_datetime(&naive).earliest()?.timestamp(),
        None => Utc.from_utc_datetime(&naive).timestamp(),
    };
    Some((at as f64, false))
}

#[derive(Default)]
struct Pending {
    dtstart: Option<(String, HashMap<String, String>)>,
    summary: Option<String>,
    rrule: bool,
}

pub fn parse(raw: &str) -> Result<Value, String> {
    let mut title = "Calendário".to_string();
    let mut events: Vec<(String, f64, bool)> = Vec::new();
    let mut current: Option<Pending> = None;
    for line in unfold(raw) {
        let (name, options, value) = prop(&line);
        if name == "BEGIN" && value == "VEVENT" {
            current = Some(Pending::default());
        } else if name == "END" && value == "VEVENT" {
            if let Some(c) = current.take() {
                if let (Some((v, o)), false) = (&c.dtstart, c.rrule) {
                    if let Some((at, all_day)) = start(v, o) {
                        let t = c.summary.filter(|s| !s.is_empty()).unwrap_or_else(|| "(sem título)".into());
                        events.push((t, at, all_day));
                    }
                }
            }
        } else if let Some(c) = current.as_mut() {
            match name.as_str() {
                "DTSTART" => c.dtstart = Some((value, options)),
                "SUMMARY" => c.summary = Some(text(&value)),
                "RRULE" => c.rrule = true,
                _ => {}
            }
        } else if name == "X-WR-CALNAME" {
            let t: String = text(&value).chars().take(120).collect();
            if !t.is_empty() {
                title = t;
            }
        }
    }
    if events.is_empty() && !raw.to_uppercase().contains("BEGIN:VCALENDAR") {
        return Err("O endereço não tem um calendário .ics.".into());
    }
    let from = now() - 86400.0;
    let mut upcoming: Vec<(String, f64, bool)> = events.into_iter().filter(|e| e.1 >= from).collect();
    upcoming.sort_by(|a, b| a.1.partial_cmp(&b.1).unwrap_or(std::cmp::Ordering::Equal));
    upcoming.truncate(MAX_EVENTS);
    let items: Vec<Value> = upcoming
        .into_iter()
        .map(|(t, at, all_day)| json!({"title": t, "at": at, "all_day": all_day}))
        .collect();
    Ok(json!({"title": title, "events": items}))
}

fn cache_get(url: &str) -> Option<Value> {
    CACHE.lock().unwrap().iter().find(|(u, _)| u == url).map(|(_, v)| v.clone())
}

fn cache_put(url: &str, view: Value) {
    let mut cache = CACHE.lock().unwrap();
    if let Some(slot) = cache.iter_mut().find(|(u, _)| u == url) {
        slot.1 = view;
        return;
    }
    if cache.len() >= MAX_CACHED {
        cache.remove(0);
    }
    cache.push((url.to_string(), view));
}

/// Leitura com cache. Falha do site usa a última leitura por até 6 horas; erro de conteúdo não.
pub async fn read(url: &str) -> Result<Value, String> {
    let hit = cache_get(url);
    let age = |h: &Value| now() - h["at"].as_f64().unwrap_or(0.0);
    if let Some(h) = &hit {
        if age(h) < FRESH {
            return Ok(h.clone());
        }
    }
    let body = match remote::fetch(url).await {
        Ok((body, _)) => body,
        Err(msg) => {
            if let Some(h) = hit.filter(|h| age(h) < USABLE) {
                return Ok(h);
            }
            return Err(msg);
        }
    };
    let mut view = parse(&String::from_utf8_lossy(&body))?;
    view["at"] = json!(now());
    cache_put(url, view.clone());
    Ok(view)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Os mesmos casos que o Python lê de tests/fixtures/calendario_ics_casos.json.
    #[test]
    fn casos_batem_com_o_python() {
        let casos: Vec<Value> =
            serde_json::from_str(include_str!("../../tests/fixtures/calendario_ics_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            let texto = caso["texto"].as_str().unwrap();
            match caso.get("esperado_erro") {
                Some(erro) => assert_eq!(parse(texto).unwrap_err(), erro.as_str().unwrap(), "{nome}"),
                None => assert_eq!(parse(texto).unwrap(), caso["esperado"], "{nome}"),
            }
        }
    }
}
