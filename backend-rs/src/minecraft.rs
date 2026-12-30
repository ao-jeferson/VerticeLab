//! Estado de um servidor Minecraft (Java) pelo protocolo de status, igual a app/minecraft.py.
//! Guarda a resposta por 60 segundos. Servidor fora do ar vira "offline", sem erro.

use serde_json::{json, Value};
use std::{
    sync::Mutex,
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use tokio::{
    io::{AsyncReadExt, AsyncWriteExt},
    net::TcpStream,
    time::timeout,
};

const DEFAULT_PORT: u16 = 25565;
const FRESH: f64 = 60.0;
const TIMEOUT: Duration = Duration::from_secs(5);
const MAX_BYTES: u64 = 64 * 1024;
const MAX_CACHED: usize = 100;

/// Ordem de inserção, como o dict do Python.
static CACHE: Mutex<Vec<(String, u16, Value)>> = Mutex::new(Vec::new());

#[derive(Debug)]
pub struct MinecraftError;

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

pub fn encode_varint(value: i64) -> Vec<u8> {
    let mut v = (value & 0xFFFF_FFFF) as u64;
    let mut out = Vec::new();
    loop {
        let byte = (v & 0x7F) as u8;
        v >>= 7;
        if v != 0 {
            out.push(byte | 0x80);
        } else {
            out.push(byte);
            return out;
        }
    }
}

fn string_bytes(text: &str) -> Vec<u8> {
    let mut out = encode_varint(text.len() as i64);
    out.extend_from_slice(text.as_bytes());
    out
}

fn packet(payload: &[u8]) -> Vec<u8> {
    let mut out = encode_varint(payload.len() as i64);
    out.extend_from_slice(payload);
    out
}

fn motd(desc: &Value) -> String {
    match desc {
        Value::String(s) => s.trim().chars().take(200).collect(),
        Value::Object(obj) => {
            let mut text = match obj.get("text") {
                None => String::new(),
                Some(Value::String(s)) => s.clone(),
                Some(Value::Null) => "None".into(),
                Some(other) => other.to_string(),
            };
            if let Some(extra) = obj.get("extra").and_then(Value::as_array) {
                for x in extra.iter().filter(|x| x.is_object() || x.is_string()) {
                    text.push_str(&motd(x));
                }
            }
            text.trim().chars().take(200).collect()
        }
        _ => String::new(),
    }
}

/// Inteiro como o int() do Python aceita: número, texto numérico ou booleano.
fn py_int(v: Option<&Value>) -> Result<i64, MinecraftError> {
    match v {
        None => Ok(0),
        Some(Value::Number(n)) => Ok(n.as_f64().map(|f| f.trunc() as i64).unwrap_or(0)),
        Some(Value::String(s)) => s.trim().parse::<i64>().map_err(|_| MinecraftError),
        Some(Value::Bool(b)) => Ok(*b as i64),
        _ => Err(MinecraftError),
    }
}

/// Objeto em `players` ou `version`: falsy vira {}, objeto segue, outra coisa é erro.
fn obj_or_empty(v: Option<&Value>) -> Result<serde_json::Map<String, Value>, MinecraftError> {
    match v {
        None | Some(Value::Null) => Ok(Default::default()),
        Some(Value::Object(o)) => Ok(o.clone()),
        Some(Value::Bool(false)) => Ok(Default::default()),
        Some(Value::Number(n)) if n.as_f64() == Some(0.0) => Ok(Default::default()),
        Some(Value::String(s)) if s.is_empty() => Ok(Default::default()),
        Some(Value::Array(a)) if a.is_empty() => Ok(Default::default()),
        _ => Err(MinecraftError),
    }
}

pub fn parse_status(raw: &str) -> Result<Value, MinecraftError> {
    let data: Value = serde_json::from_str(raw).map_err(|_| MinecraftError)?;
    let obj = data.as_object().ok_or(MinecraftError)?;
    let players = obj_or_empty(obj.get("players"))?;
    let version = obj_or_empty(obj.get("version"))?;
    let name = match version.get("name") {
        None => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(Value::Null) => "None".into(),
        Some(other) => other.to_string(),
    };
    let description = obj.get("description").cloned().unwrap_or(Value::String(String::new()));
    Ok(json!({
        "online": true,
        "version": name.chars().take(60).collect::<String>(),
        "players": py_int(players.get("online"))?,
        "max": py_int(players.get("max"))?,
        "motd": motd(&description),
    }))
}

/// Lê um varint em `buf` a partir de `pos`. Devolve (valor, nova posição).
fn varint_at(buf: &[u8], mut pos: usize) -> Result<(u64, usize), MinecraftError> {
    let mut result = 0u64;
    let mut shift = 0u32;
    loop {
        let byte = *buf.get(pos).ok_or(MinecraftError)?;
        pos += 1;
        result |= ((byte & 0x7F) as u64) << shift;
        if byte & 0x80 == 0 {
            return Ok((result, pos));
        }
        shift += 7;
        if shift > 35 {
            return Err(MinecraftError);
        }
    }
}

/// Corpo do pacote: id 0x00, depois o texto JSON com o tamanho na frente.
pub fn status_body(body: &[u8]) -> Result<Value, MinecraftError> {
    let (packet_id, pos) = varint_at(body, 0)?;
    if packet_id != 0 {
        return Err(MinecraftError);
    }
    let (size, pos) = varint_at(body, pos)?;
    let end = pos.saturating_add(size as usize).min(body.len());
    let text = std::str::from_utf8(&body[pos..end]).map_err(|_| MinecraftError)?;
    parse_status(text)
}

async fn read_varint(stream: &mut TcpStream) -> Result<u64, MinecraftError> {
    let mut result = 0u64;
    let mut shift = 0u32;
    loop {
        let byte = stream.read_u8().await.map_err(|_| MinecraftError)?;
        result |= ((byte & 0x7F) as u64) << shift;
        if byte & 0x80 == 0 {
            return Ok(result);
        }
        shift += 7;
        if shift > 35 {
            return Err(MinecraftError);
        }
    }
}

async fn query(host: &str, port: u16) -> Result<Value, MinecraftError> {
    let mut stream = timeout(TIMEOUT, TcpStream::connect((host, port)))
        .await
        .map_err(|_| MinecraftError)?
        .map_err(|_| MinecraftError)?;
    // Protocolo -1 significa "qualquer versão"; 1 é o estado de status.
    let mut hello = vec![0u8];
    hello.extend(encode_varint(-1));
    hello.extend(string_bytes(host));
    hello.extend_from_slice(&port.to_be_bytes());
    hello.push(0x01);
    let mut out = packet(&hello);
    out.extend(packet(&[0x00]));
    stream.write_all(&out).await.map_err(|_| MinecraftError)?;
    let length = timeout(TIMEOUT, read_varint(&mut stream)).await.map_err(|_| MinecraftError)??;
    if length > MAX_BYTES {
        return Err(MinecraftError);
    }
    let mut body = vec![0u8; length as usize];
    timeout(TIMEOUT, stream.read_exact(&mut body))
        .await
        .map_err(|_| MinecraftError)?
        .map_err(|_| MinecraftError)?;
    status_body(&body)
}

/// Endereço "host:porta" (ou só o host, com a porta padrão). Cache de 60 segundos.
pub async fn status(address: &str) -> Value {
    let (host, port_text) = match address.rsplit_once(':') {
        Some((h, p)) if !h.is_empty() => (h.to_string(), p.to_string()),
        _ => (address.to_string(), String::new()),
    };
    let port = if !port_text.is_empty() && port_text.chars().all(|c| c.is_ascii_digit()) {
        port_text.parse::<u16>().unwrap_or(DEFAULT_PORT)
    } else {
        DEFAULT_PORT
    };
    if let Some(hit) = cache_get(&host, port) {
        if now() - hit["at"].as_f64().unwrap_or(0.0) < FRESH {
            return hit;
        }
    }
    let view = query(&host, port).await.unwrap_or_else(|_| {
        json!({"online": false, "version": "", "players": 0, "max": 0, "motd": ""})
    });
    let mut stored = view;
    stored["at"] = json!(now());
    cache_put(&host, port, stored.clone());
    stored
}

fn cache_get(host: &str, port: u16) -> Option<Value> {
    CACHE.lock().unwrap().iter().find(|(h, p, _)| h == host && *p == port).map(|(_, _, v)| v.clone())
}

fn cache_put(host: &str, port: u16, value: Value) {
    let mut cache = CACHE.lock().unwrap();
    if let Some(slot) = cache.iter_mut().find(|(h, p, _)| h == host && *p == port) {
        slot.2 = value;
        return;
    }
    if cache.len() >= MAX_CACHED {
        cache.remove(0);
    }
    cache.push((host.to_string(), port, value));
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Os mesmos casos que o Python lê de tests/fixtures/minecraft_casos.json.
    #[test]
    fn casos_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/minecraft_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            match caso["tipo"].as_str().unwrap() {
                "varint" => {
                    let hex: String = encode_varint(caso["valor"].as_i64().unwrap()).iter().map(|b| format!("{b:02x}")).collect();
                    assert_eq!(hex, caso["hex"].as_str().unwrap(), "{nome}");
                }
                tipo => {
                    let result = if tipo == "status" {
                        parse_status(caso["texto"].as_str().unwrap())
                    } else {
                        status_body(&from_hex(caso["hex"].as_str().unwrap()))
                    };
                    match caso.get("esperado_erro") {
                        Some(_) => assert!(result.is_err(), "{nome}"),
                        None => assert_eq!(result.ok().unwrap(), caso["esperado"], "{nome}"),
                    }
                }
            }
        }
    }

    fn from_hex(h: &str) -> Vec<u8> {
        (0..h.len()).step_by(2).map(|i| u8::from_str_radix(&h[i..i + 2], 16).unwrap()).collect()
    }
}
