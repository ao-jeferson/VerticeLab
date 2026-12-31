//! Partes puras de komodo_setup.py: uso do servidor, visão geral e containers remotos.
//! Cada função recebe as respostas já lidas do Komodo; a chamada à API fica fora daqui.
//! Fixture: tests/fixtures/komodo_visao_casos.json (gerada pelo Python com respostas fixas).
use crate::komodo_servidores::PERIPHERY_ADDRESS;
use serde_json::{json, Map, Value};
use std::collections::HashMap;

/// float() do Python sobre o campo: número ou texto numérico; o resto vira 0 (como `or 0`).
fn como_f64(v: &Value) -> f64 {
    match v {
        Value::Number(n) => n.as_f64().unwrap_or(0.0),
        Value::String(s) => s.trim().parse::<f64>().unwrap_or(0.0),
        _ => 0.0,
    }
}

/// Igual a komodo_setup._server_stats sobre a resposta de GetSystemStats. None se não for um objeto.
pub fn uso_do_servidor(bruto: &Value) -> Option<Value> {
    let obj = bruto.as_object()?;
    let discos: Vec<Value> = match obj.get("disks") {
        Some(Value::Array(a)) => a.clone(),
        _ => Vec::new(),
    };
    let total: f64 = discos.iter().map(|d| como_f64(&d["total_gb"])).sum();
    let usado: f64 = discos.iter().map(|d| como_f64(&d["used_gb"])).sum();
    Some(json!({
        "cpu_perc": como_f64(bruto.get("cpu_perc").unwrap_or(&Value::Null)),
        "mem_used_gb": como_f64(bruto.get("mem_used_gb").unwrap_or(&Value::Null)),
        "mem_total_gb": como_f64(bruto.get("mem_total_gb").unwrap_or(&Value::Null)),
        "disk_used_gb": usado,
        "disk_total_gb": total,
    }))
}

/// Igual a servers_overview: contagem de containers por servidor (total e rodando). `itens` None = a leitura falhou.
pub fn visao_geral(servidores: &[Value], itens: Option<&Value>) -> Vec<Value> {
    let mut contagens: Option<HashMap<String, (i64, i64)>> = Some(HashMap::new());
    match itens {
        Some(Value::Array(lista)) => {
            let mapa = contagens.as_mut().unwrap();
            for item in lista.iter().filter(|i| i.is_object()) {
                let servidor = texto(item.get("server_id"));
                let e = mapa.entry(servidor).or_insert((0, 0));
                e.0 += 1;
                if item.get("state").and_then(|s| s.as_str()) == Some("running") {
                    e.1 += 1;
                }
            }
        }
        Some(_) => {}
        None => contagens = None,
    }
    servidores
        .iter()
        .map(|s| {
            let estado = s["state"].as_str().unwrap_or("").to_string();
            let online = estado == "Ok";
            let stats = if online { s.get("stats").filter(|v| !v.is_null()) } else { None };
            let campo = |k: &str| -> Value { stats.and_then(|st| st.get(k).cloned()).unwrap_or(Value::Null) };
            let id = s["id"].as_str().unwrap_or("").to_string();
            let containers = match &contagens {
                Some(mapa) => {
                    let (t, r) = mapa.get(&id).copied().unwrap_or((0, 0));
                    json!({"total": t, "running": r})
                }
                None => Value::Null,
            };
            json!({
                "id": id,
                "name": s["name"],
                "local": s["local"],
                "state": estado,
                "online": online,
                "cpu_perc": campo("cpu_perc"),
                "mem_used_gb": campo("mem_used_gb"),
                "mem_total_gb": campo("mem_total_gb"),
                "disk_used_gb": campo("disk_used_gb"),
                "disk_total_gb": campo("disk_total_gb"),
                "address": s.get("address").cloned().unwrap_or(json!("")),
                "apps": s.get("apps").and_then(|a| a.as_array()).map(|a| a.len()).unwrap_or(0),
                "containers": containers,
            })
        })
        .collect()
}

/// str(x or "") do Python sobre um campo.
fn texto(v: Option<&Value>) -> String {
    match v {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.clone(),
        Some(Value::Bool(false)) => String::new(),
        Some(Value::Bool(true)) => "True".into(),
        Some(Value::Number(n)) => n.to_string(),
        Some(other) => other.to_string(),
    }
}

/// Igual a multihost.normalize: só servidores conhecidos, nomes sem espaço, ordenados por servidor e nome.
pub fn normaliza_containers(itens: &[Value], nomes: &Map<String, Value>) -> Vec<Value> {
    let mut saida: Vec<(String, String, Value)> = Vec::new();
    for item in itens.iter().filter(|i| i.is_object()) {
        let id = texto(item.get("server_id"));
        let Some(host) = nomes.get(&id).and_then(|n| n.as_str()) else { continue };
        let nome = texto(item.get("name")).trim().to_string();
        if nome.is_empty() {
            continue;
        }
        let registro = json!({
            "host": host,
            "server_id": id,
            "name": nome,
            "image": texto(item.get("image")),
            "state": texto(item.get("state")),
            "status": texto(item.get("status")),
        });
        saida.push((host.to_lowercase(), nome.to_lowercase(), registro));
    }
    saida.sort_by(|a, b| (a.0.as_str(), a.1.as_str()).cmp(&(b.0.as_str(), b.1.as_str())));
    saida.into_iter().map(|(_, _, r)| r).collect()
}

/// Igual a list_remote_containers: os servidores que não são deste host, depois os containers deles.
pub fn containers_remotos(servidores: &[Value], itens: &[Value]) -> Vec<Value> {
    let mut remotos = Map::new();
    for s in servidores {
        let id = texto(s.get("id"));
        if id.is_empty() {
            continue;
        }
        let endereco = texto(s.get("info").and_then(|i| i.get("address"))).trim_end_matches('/').to_string();
        if endereco != PERIPHERY_ADDRESS {
            remotos.insert(id, json!(texto(s.get("name"))));
        }
    }
    if remotos.is_empty() {
        return Vec::new();
    }
    normaliza_containers(itens, &remotos)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Troca todo número por f64, porque o Python grava 0 e 0.0 do mesmo jeito.
    fn normaliza(v: &Value) -> Value {
        match v {
            Value::Number(n) => json!(n.as_f64().unwrap_or(0.0)),
            Value::Array(a) => Value::Array(a.iter().map(normaliza).collect()),
            Value::Object(o) => Value::Object(o.iter().map(|(k, x)| (k.clone(), normaliza(x))).collect()),
            outro => outro.clone(),
        }
    }

    #[test]
    fn casos_do_python_batem() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/komodo_visao_casos.json")).unwrap();
        for c in f["stats"].as_array().unwrap() {
            let entrada = &c["entrada"];
            let esperado = &c["saida"];
            let rust = if entrada.is_null() { None } else { uso_do_servidor(entrada) };
            let rust_json = rust.map(|v| normaliza(&v)).unwrap_or(Value::Null);
            assert_eq!(rust_json, normaliza(esperado), "estatística {entrada}");
        }
        let v = &f["visao"];
        let servidores = v["servidores"].as_array().unwrap().clone();
        let rust = visao_geral(&servidores, Some(&v["contagens"]));
        assert_eq!(normaliza(&Value::Array(rust)), normaliza(&v["saida"]));
        let r = &f["remotos"];
        let rust = containers_remotos(r["servers"].as_array().unwrap(), r["containers"].as_array().unwrap());
        assert_eq!(normaliza(&Value::Array(rust)), normaliza(&r["saida"]));
    }
}
