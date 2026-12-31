//! /usage do app (app/app_control.py::usage e app_containers): parte pura.
//! Escolhe os containers do app e monta o estado de cada um (status, StartedAt e restarts).
//! A leitura de CPU e memória (stats) é outra parte, nesta mesma tela.

use serde_json::{json, Value};

const ROTULO_PROJETO: &str = "com.docker.compose.project";

fn texto<'a>(v: &'a Value, chave: &str) -> &'a str {
    v.get(chave).and_then(Value::as_str).unwrap_or("")
}

/// Rótulo do container, como Config.Labels do Docker.
fn rotulo<'a>(c: &'a Value, chave: &str) -> Option<&'a str> {
    c.get("attrs").and_then(|a| a.get("Config")).and_then(|f| f.get("Labels")).and_then(|l| l.get(chave)).and_then(Value::as_str)
}

/// Containers do app: os do projeto do Compose ou, sem projeto, o container com esse nome.
/// Erro 404 com a mesma frase do Python quando não acha nada.
pub fn containers_do_app(todos: &[Value], nome: &str) -> Result<Vec<Value>, (u16, String)> {
    let do_projeto: Vec<Value> = todos.iter().filter(|c| rotulo(c, ROTULO_PROJETO) == Some(nome)).cloned().collect();
    if !do_projeto.is_empty() {
        return Ok(do_projeto);
    }
    match todos.iter().find(|c| texto(c, "name") == nome) {
        Some(c) => Ok(vec![c.clone()]),
        None => Err((404, format!("Nenhum container de {nome} foi encontrado."))),
    }
}

/// Estado de um container no /usage: status, horário de início (só se roda), restarts e o uso dele.
pub fn item(c: &Value, uso: Value) -> Value {
    let attrs = c.get("attrs").cloned().unwrap_or(Value::Null);
    let estado = attrs.get("State").cloned().unwrap_or(Value::Null);
    let rodando = texto(c, "status") == "running";
    let iniciado = if rodando { estado.get("StartedAt").cloned().unwrap_or(Value::Null) } else { Value::Null };
    json!({
        "name": texto(c, "name"),
        "status": texto(c, "status"),
        "started_at": iniciado,
        "restarts": attrs.get("RestartCount").cloned().unwrap_or(json!(0)),
        "usage": uso,
    })
}

fn r1(x: f64) -> f64 {
    (x * 10.0).round() / 10.0
}

fn inteiro(v: &Value, chave: &str) -> i64 {
    v.get(chave).and_then(Value::as_i64).unwrap_or(0)
}

fn sub<'a>(v: &'a Value, chave: &str) -> &'a Value {
    v.get(chave).unwrap_or(&Value::Null)
}

/// Uso em uma leitura do Docker. CPU é a parte do servidor inteiro, de 0 a 100%.
/// Como usage_from_stats: a CPU sai da diferença entre stats e precpu, e a memória desconta o cache de arquivo.
pub fn uso_de_stats(stats: &Value) -> Value {
    let cpu = sub(stats, "cpu_stats");
    let antes = sub(stats, "precpu_stats");
    let uso_cpu = |v: &Value| sub(v, "cpu_usage").get("total_usage").and_then(Value::as_i64).unwrap_or(0);
    let usado = uso_cpu(cpu) - uso_cpu(antes);
    let total = inteiro(cpu, "system_cpu_usage") - inteiro(antes, "system_cpu_usage");
    let memoria = sub(stats, "memory_stats");
    let detalhe = sub(memoria, "stats");
    let cache = detalhe
        .get("inactive_file")
        .or(detalhe.get("total_inactive_file"))
        .and_then(Value::as_i64)
        .unwrap_or(0);
    let redes: Vec<&Value> = sub(stats, "networks").as_object().map(|m| m.values().collect()).unwrap_or_default();
    let soma = |campo: &str| redes.iter().map(|n| n.get(campo).and_then(Value::as_i64).unwrap_or(0)).sum::<i64>();
    json!({
        "cpu_percent": if total > 0 && usado > 0 { r1(100.0 * usado as f64 / total as f64) } else { 0.0 },
        "memory_bytes": (inteiro(memoria, "usage") - cache).max(0),
        "rx_bytes": soma("rx_bytes"),
        "tx_bytes": soma("tx_bytes"),
    })
}

/// Total do app: soma de cada campo das leituras que existem. Tipo como no Python: inteiro se for inteiro.
pub fn total(itens: &[Value]) -> Value {
    let leituras: Vec<&Value> = itens.iter().filter_map(|i| i.get("usage").filter(|u| !u.is_null())).collect();
    let Some(primeira) = leituras.first().and_then(|l| l.as_object()) else {
        return Value::Null;
    };
    let mut saida = serde_json::Map::new();
    for chave in primeira.keys() {
        let valores: Vec<&Value> = leituras.iter().filter_map(|l| l.get(chave)).collect();
        let inteiros: Option<Vec<i64>> = valores.iter().map(|v| v.as_i64()).collect();
        let valor = match inteiros {
            Some(ns) => json!(ns.iter().sum::<i64>()),
            None => json!(r1(valores.iter().map(|v| v.as_f64().unwrap_or(0.0)).sum::<f64>())),
        };
        saida.insert(chave.clone(), valor);
    }
    Value::Object(saida)
}

/// /usage completo: um item por container e o total. Leitura de stats só nos containers que rodam.
pub fn monta(containers: &[Value]) -> Value {
    let itens: Vec<Value> = containers
        .iter()
        .map(|c| {
            let uso = match c.get("stats") {
                Some(s) if texto(c, "status") == "running" && !s.is_null() => uso_de_stats(s),
                _ => Value::Null,
            };
            item(c, uso)
        })
        .collect();
    let total_do_app = total(&itens);
    json!({"containers": itens, "total": total_do_app})
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn estado_e_restarts_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_uso_estado_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in f["casos"].as_array().unwrap() {
            let nome = caso["nome"].as_str().unwrap();
            let todos = caso["containers"].as_array().unwrap();
            match containers_do_app(todos, nome) {
                Ok(lista) => {
                    let itens: Vec<Value> = lista.iter().map(|c| item(c, Value::Null)).collect();
                    let esperado = &caso["resultado"]["containers"];
                    if !caso["erro"].is_null() || Value::Array(itens.clone()) != *esperado || !caso["resultado"]["total"].is_null() {
                        falhas.push(format!("{}: obtido {itens:?}, esperado {esperado}", caso["titulo"]));
                    }
                }
                Err((status, detalhe)) => {
                    let esperado = &caso["erro"];
                    if esperado["status"] != status || esperado["detail"] != detalhe {
                        falhas.push(format!("{}: erro {status} {detalhe}, esperado {esperado}", caso["titulo"]));
                    }
                }
            }
        }
        assert!(falhas.is_empty(), "/usage (estado) diferente do Python:\n{}", falhas.join("\n"));
    }

    #[test]
    fn uso_de_stats_e_total_batem_com_o_python_no_formato() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_uso_stats_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in f["stats"].as_array().unwrap() {
            let obtido = uso_de_stats(&caso["stats"]);
            // Igualdade de Value também confere o tipo: 5 e 5.0 são diferentes.
            if obtido != caso["resultado"] {
                falhas.push(format!("{}: obtido {obtido}, esperado {}", caso["titulo"], caso["resultado"]));
            }
        }
        for caso in f["completos"].as_array().unwrap() {
            let containers = caso["containers"].as_array().unwrap();
            let obtido = monta(containers);
            if obtido != caso["resultado"] {
                falhas.push(format!("{} (completo): obtido {obtido}, esperado {}", caso["titulo"], caso["resultado"]));
            }
        }
        assert!(falhas.is_empty(), "/usage (stats) diferente do Python:\n{}", falhas.join("\n"));
    }
}
