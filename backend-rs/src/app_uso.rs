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
}
