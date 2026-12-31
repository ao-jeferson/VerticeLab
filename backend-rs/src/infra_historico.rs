//! Histórico do infra/.env (leitura), igual a app/config_history.py view().
//! Lê o mesmo índice gravado pelo Python em <dados>/env-history/index.json.
//! Só leitura: gravar e voltar/avançar continuam no Python.

use serde_json::{json, Value};
use std::path::PathBuf;

fn indice() -> PathBuf {
    let dados = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    PathBuf::from(dados).join("env-history").join("index.json")
}

/// Índice como o Python carrega: arquivo ausente ou JSON inválido vira histórico vazio.
pub fn carrega(texto: Option<&str>) -> (Vec<Value>, Option<String>) {
    let Some(texto) = texto else { return (Vec::new(), None) };
    let Ok(valor) = serde_json::from_str::<Value>(texto) else { return (Vec::new(), None) };
    let versoes = valor.get("versions").and_then(Value::as_array).cloned().unwrap_or_default();
    let atual = valor.get("current").and_then(Value::as_str).map(str::to_string);
    (versoes, atual)
}

/// Mesma forma de config_history.view().
pub fn visao(versoes: &[Value], atual: Option<&str>) -> Value {
    let pos = atual
        .and_then(|a| versoes.iter().position(|v| v.get("id").and_then(Value::as_str) == Some(a)))
        .map(|i| i as i64)
        .unwrap_or(-1);
    let lista: Vec<Value> = versoes
        .iter()
        .rev()
        .map(|v| {
            let mut item = serde_json::Map::new();
            for campo in ["id", "at", "actor", "note"] {
                item.insert(campo.into(), v.get(campo).cloned().unwrap_or(Value::Null));
            }
            let id = v.get("id").and_then(Value::as_str);
            item.insert("current".into(), json!(id.is_some() && id == atual));
            Value::Object(item)
        })
        .collect();
    let n = versoes.len() as i64;
    json!({
        "versions": lista,
        "can_back": pos > 0,
        "can_forward": 0 <= pos && pos < n - 1,
    })
}

/// Lê o índice do disco e devolve a visão. Erro de leitura que não seja "não existe" fica de fora.
pub fn ler() -> Result<Value, String> {
    let texto = match std::fs::read_to_string(indice()) {
        Ok(t) => Some(t),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => None,
        Err(_) => return Err("Não foi possível ler o histórico do infra/.env.".into()),
    };
    let (versoes, atual) = carrega(texto.as_deref());
    Ok(visao(&versoes, atual.as_deref()))
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn sem_indice_fica_vazio_e_sem_navegacao() {
        let (v, a) = carrega(None);
        assert_eq!(visao(&v, a.as_deref()), json!({"versions": [], "can_back": false, "can_forward": false}));
    }

    #[test]
    fn ponteiro_no_meio_libera_voltar_e_avancar() {
        let texto = r#"{"current":"b","versions":[{"id":"a","at":"1","actor":"x","note":"n1"},{"id":"b","at":"2","actor":"x","note":"n2"},{"id":"c","at":"3","actor":"y","note":"n3"}]}"#;
        let (v, a) = carrega(Some(texto));
        let out = visao(&v, a.as_deref());
        assert_eq!(out["can_back"], true);
        assert_eq!(out["can_forward"], true);
        assert_eq!(out["versions"][0]["id"], "c");
        assert_eq!(out["versions"][1]["current"], true);
    }
}
