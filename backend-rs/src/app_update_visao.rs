//! Visão das atualizações de cada app (app/app_update.py::overview e _view): parte pura.
//! Lê o estado salvo e a lista de apps; não grava nada e não fala com o registro.

use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};

fn texto<'a>(v: &'a Value, chave: &str) -> &'a str {
    v.get(chave).and_then(Value::as_str).unwrap_or("")
}

/// Destino de um serviço: a principal (se pedida e existir) ou a menor. Como _target no Python.
fn alvo(servico: &Value, maior: bool) -> Option<&Value> {
    let principal = if maior { servico.get("major").filter(|v| !v.is_null()) } else { None };
    principal.or(servico.get("minor").filter(|v| !v.is_null()))
}

fn chave(servico: &Value, alvo: &Value) -> String {
    format!("{}:{}@{}", texto(servico, "image"), texto(alvo, "tag"), texto(alvo, "digest"))
}

fn servicos(salvo: &Value) -> Vec<Value> {
    salvo.get("services").and_then(Value::as_array).cloned().unwrap_or_default()
}

/// Serviços com versão nova: {serviço: destino}. Como _pending.
fn pendentes(salvo: &Value, maior: bool) -> BTreeMap<String, Value> {
    let lista = servicos(salvo);
    if maior && !lista.iter().any(|s| s.get("major").is_some_and(|v| !v.is_null())) {
        return BTreeMap::new();
    }
    lista
        .iter()
        .filter_map(|s| alvo(s, maior).map(|t| (texto(s, "service").to_string(), t.clone())))
        .collect()
}

/// Chaves imagem:tag@digest dos destinos pendentes. Como _refs.
fn referencias(salvo: &Value, pend: &BTreeMap<String, Value>) -> BTreeSet<String> {
    let lista = servicos(salvo);
    pend.iter()
        .filter_map(|(nome, t)| lista.iter().find(|s| texto(s, "service") == nome).map(|s| chave(s, t)))
        .collect()
}

fn conjunto_do(salvo: &Value, campo: &str) -> BTreeSet<String> {
    salvo
        .get(campo)
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(Value::as_str).map(String::from).collect())
        .unwrap_or_default()
}

/// Visão completa de um app. Como _view no Python.
pub fn visao_do_app(salvo: &Value) -> Value {
    let pend = pendentes(salvo, false);
    let maior = pendentes(salvo, true);
    let ignorados = conjunto_do(salvo, "ignored");
    let falhas = conjunto_do(salvo, "failed");
    let refs = referencias(salvo, &pend);
    let refs_maior = referencias(salvo, &maior);

    let disponivel = refs.difference(&ignorados).next().is_some()
        || (!maior.is_empty() && refs.is_empty() && refs_maior.difference(&ignorados).next().is_some());
    // Python: (refs or maior) e nada sobra depois de tirar as ignoradas do conjunto de refs (ou de maior, se não há refs).
    let base = if refs.is_empty() { &refs_maior } else { &refs };
    let ignorado = (!refs.is_empty() || !maior.is_empty()) && base.difference(&ignorados).next().is_none();

    json!({
        "available": disponivel,
        "ignored": ignorado,
        "failed_before": refs.intersection(&falhas).next().is_some(),
        "auto": salvo.get("auto").and_then(Value::as_bool).unwrap_or(false),
        "checked_at": salvo.get("checked_at").cloned().unwrap_or(Value::Null),
        "last": salvo.get("last").cloned().unwrap_or(Value::Null),
    })
}

/// Visão geral: um item por app (em ordem), com só os campos que a lista mostra. Como overview.
pub fn visao_geral(estado: &Value, apps: &[String]) -> Value {
    let mut ordenados: Vec<&String> = apps.iter().collect();
    ordenados.sort();
    let salvos = estado.get("apps").cloned().unwrap_or(Value::Null);
    let itens: Vec<Value> = ordenados
        .into_iter()
        .map(|app| {
            let salvo = salvos.get(app.as_str()).cloned().unwrap_or(json!({}));
            let v = visao_do_app(&salvo);
            json!({"app": app, "available": v["available"], "auto": v["auto"]})
        })
        .collect();
    json!({"apps": itens})
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn visao_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_update_visao_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in f["casos"].as_array().unwrap() {
            let apps: Vec<String> = caso["apps"].as_array().unwrap().iter().map(|a| a.as_str().unwrap().to_string()).collect();
            let obtido = visao_geral(&caso["estado"], &apps);
            if obtido != caso["resultado"] {
                falhas.push(format!("{} (geral):\n  obtido {obtido}\n  esperado {}", caso["titulo"], caso["resultado"]));
            }
            for app in &apps {
                let salvo = caso["estado"]["apps"].get(app.as_str()).cloned().unwrap_or(json!({}));
                let completa = visao_do_app(&salvo);
                if completa != caso["visao_completa"][app.as_str()] {
                    falhas.push(format!("{} ({app}):\n  obtido {completa}\n  esperado {}", caso["titulo"], caso["visao_completa"][app.as_str()]));
                }
            }
        }
        assert!(falhas.is_empty(), "visão diferente do Python:\n{}", falhas.join("\n"));
    }
}
