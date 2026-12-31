//! Validação do diagrama de rede (app/network_diagram.py.validate): mesmas regras, limites e
//! mensagens. Sem rota ligada nesta etapa: a gravação em setup_config e o harness vêm depois.

use rand::Rng;
use serde_json::{json, Value};
use std::{collections::HashSet, net::IpAddr};

pub const KINDS: &[&str] = &[
    "internet", "modem", "router", "switch", "wifi", "server", "computer", "vm", "container", "devboard", "other",
];
pub const MAX_DEVICES: usize = 60;
pub const MAX_NAME: usize = 40;
pub const MAX_NOTE: usize = 120;
pub const MAX_GROUP: usize = 20;
pub const MAX_PORT: i64 = 96;
pub const MAX_COORD: f64 = 5000.0;
pub const SPEEDS: &[&str] = &["", "100M", "1G", "2.5G", "10G"];

fn is_id(value: &str) -> bool {
    (6..=32).contains(&value.len()) && value.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit())
}

/// Python str(value or ""): texto limpo, colapsando espaços.
fn texto(value: Option<&Value>) -> String {
    let raw = match value {
        None | Some(Value::Null) | Some(Value::Bool(false)) => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(other) => other.to_string(),
    };
    raw.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn limitado(value: Option<&Value>, limite: usize, campo: &str) -> Result<String, String> {
    let t = texto(value);
    if t.chars().count() > limite {
        return Err(format!("{campo} passa de {limite} caracteres."));
    }
    Ok(t)
}

fn ip(value: Option<&Value>) -> Result<String, String> {
    let t = match value {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.trim().to_string(),
        Some(other) => other.to_string(),
    };
    if t.is_empty() {
        return Ok(String::new());
    }
    t.parse::<IpAddr>().map(|a| a.to_string()).map_err(|_| format!("IP inválido: {t}."))
}

fn velocidade(value: Option<&Value>) -> Result<String, String> {
    let t = match value {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.trim().to_string(),
        Some(other) => other.to_string(),
    };
    if SPEEDS.contains(&t.as_str()) {
        Ok(t)
    } else {
        Err(format!("Velocidade desconhecida: {t}."))
    }
}

fn vazio(value: Option<&Value>) -> bool {
    matches!(value, None | Some(Value::Null)) || matches!(value, Some(Value::String(s)) if s.is_empty())
}

/// Posição guardada quando o administrador arrasta o aparelho; vazia = automática.
fn coordenada(value: Option<&Value>) -> Result<Option<f64>, String> {
    if vazio(value) {
        return Ok(None);
    }
    let n = match value {
        Some(Value::Number(n)) => n.as_f64(),
        Some(Value::String(s)) => s.trim().parse::<f64>().ok(),
        _ => None,
    };
    let Some(n) = n.filter(|n| n.is_finite()) else {
        return Err("Posição precisa ser um número.".into());
    };
    if !(-MAX_COORD..=MAX_COORD).contains(&n) {
        return Err("Posição fora da área do mapa.".into());
    }
    Ok(Some((n * 10.0).round() / 10.0))
}

/// Porta do switch onde o aparelho está ligado; vazia quando não se sabe.
fn porta(value: Option<&Value>) -> Result<Option<i64>, String> {
    if vazio(value) {
        return Ok(None);
    }
    let n = match value {
        Some(Value::Number(n)) => n.as_i64(),
        Some(Value::String(s)) => s.trim().parse::<i64>().ok(),
        _ => None,
    };
    let Some(n) = n else {
        return Err("Porta precisa ser um número.".into());
    };
    if !(1..=MAX_PORT).contains(&n) {
        return Err(format!("Porta fora do intervalo (1 a {MAX_PORT})."));
    }
    Ok(Some(n))
}

/// Python bool(value): zero, vazio e nulo são falsos.
fn verdadeiro(value: Option<&Value>) -> bool {
    match value {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|f| f != 0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

fn novo_id() -> String {
    let mut rng = rand::thread_rng();
    (0..12).map(|_| char::from_digit(rng.gen_range(0..16), 16).unwrap()).collect()
}

/// Confere a lista inteira e devolve só os campos conhecidos, com texto limpo.
pub fn validate(devices: &Value) -> Result<Vec<Value>, String> {
    let Some(lista) = devices.as_array() else {
        return Err("A lista de dispositivos precisa ser uma lista.".into());
    };
    if lista.len() > MAX_DEVICES {
        return Err(format!("O diagrama aceita no máximo {MAX_DEVICES} dispositivos."));
    }
    let mut limpos: Vec<Value> = Vec::new();
    let mut vistos: HashSet<String> = HashSet::new();
    for raw in lista {
        let Some(obj) = raw.as_object() else {
            return Err("Cada dispositivo precisa ser um objeto.".into());
        };
        let id = if vazio(obj.get("id")) { novo_id() } else { texto(obj.get("id")) };
        if !is_id(&id) {
            return Err("Identificador de dispositivo inválido.".into());
        }
        if !vistos.insert(id.clone()) {
            return Err("Dois dispositivos com o mesmo identificador.".into());
        }
        let nome = limitado(obj.get("name"), MAX_NAME, "Nome")?;
        if nome.is_empty() {
            return Err("Todo dispositivo precisa de nome.".into());
        }
        let tipo = if vazio(obj.get("kind")) { "other".to_string() } else { texto(obj.get("kind")) };
        if !KINDS.contains(&tipo.as_str()) {
            return Err(format!("Tipo desconhecido: {tipo}."));
        }
        limpos.push(json!({
            "id": id,
            "name": nome,
            "kind": tipo,
            "ip": ip(obj.get("ip"))?,
            "parent": texto(obj.get("parent")),
            "note": limitado(obj.get("note"), MAX_NOTE, "Observação")?,
            "group": limitado(obj.get("group"), MAX_GROUP, "Grupo")?,
            "speed": velocidade(obj.get("speed"))?,
            "port": porta(obj.get("port"))?,
            "trunk": verdadeiro(obj.get("trunk")),
            "x": coordenada(obj.get("x"))?,
            "y": coordenada(obj.get("y"))?,
        }));
    }
    // Pais: precisam existir, não podem ser o próprio aparelho, e não pode haver ciclo.
    let pais: Vec<(String, String)> = limpos
        .iter()
        .map(|d| (d["id"].as_str().unwrap().to_string(), d["parent"].as_str().unwrap().to_string()))
        .collect();
    let mapa: std::collections::HashMap<&str, &str> = pais.iter().map(|(i, p)| (i.as_str(), p.as_str())).collect();
    for (id, pai) in &pais {
        if !pai.is_empty() && !mapa.contains_key(pai.as_str()) {
            return Err("Um dispositivo aponta para outro que não existe.".into());
        }
        if pai == id {
            return Err("Um dispositivo não pode depender de si mesmo.".into());
        }
    }
    for (id, _) in &pais {
        let mut atual = id.as_str();
        let mut achou_topo = false;
        for _ in 0..mapa.len() {
            let p = mapa[atual];
            if p.is_empty() {
                achou_topo = true;
                break;
            }
            atual = p;
        }
        if !achou_topo {
            return Err("Há um ciclo: dois dispositivos dependem um do outro.".into());
        }
    }
    Ok(limpos)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn aceita_arvore_e_limpa_texto() {
        let v = validate(&json!([
            {"id": "modem01", "name": "  Modem   fibra ", "kind": "modem", "ip": "192.168.0.1", "x": "12.34"},
            {"id": "roteador1", "name": "Roteador", "kind": "router", "parent": "modem01", "port": "3", "trunk": 1}
        ]))
        .unwrap();
        assert_eq!(v[0]["name"], "Modem fibra");
        assert_eq!(v[0]["x"], json!(12.3));
        assert_eq!(v[1]["port"], json!(3));
        assert_eq!(v[1]["trunk"], json!(true));
        assert_eq!(v[1]["speed"], json!(""));
    }

    #[test]
    fn recusa_o_que_o_python_recusa() {
        assert!(validate(&json!({})).is_err());
        assert!(validate(&json!([{"name": ""}])).is_err());
        assert!(validate(&json!([{"id": "ABC", "name": "x"}])).is_err());
        assert!(validate(&json!([{"id": "aaaaaa", "name": "x"}, {"id": "aaaaaa", "name": "y"}])).is_err());
        assert!(validate(&json!([{"name": "x", "kind": "robo"}])).is_err());
        assert!(validate(&json!([{"name": "x", "ip": "999.1.1.1"}])).is_err());
        assert!(validate(&json!([{"name": "x", "speed": "40G"}])).is_err());
        assert!(validate(&json!([{"name": "x", "port": 97}])).is_err());
        assert!(validate(&json!([{"name": "x", "x": 6000}])).is_err());
        assert!(validate(&json!([{"name": "x".repeat(41)}])).is_err());
    }

    #[test]
    fn recusa_pai_inexistente_proprio_e_ciclo() {
        assert!(validate(&json!([{"id": "aaaaaa", "name": "x", "parent": "nope01"}])).is_err());
        assert!(validate(&json!([{"id": "aaaaaa", "name": "x", "parent": "aaaaaa"}])).is_err());
        assert!(validate(&json!([
            {"id": "aaaaaa", "name": "x", "parent": "bbbbbb"},
            {"id": "bbbbbb", "name": "y", "parent": "aaaaaa"}
        ]))
        .is_err());
    }
}
