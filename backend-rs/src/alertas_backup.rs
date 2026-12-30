//! Alertas do backup por app, igual a app/app_backup.py::alerts e paused_apps.
//! Funções puras: quem lê o app-backups.json e o job em memória chama aqui. Fixture: tests/fixtures/backup_alertas_casos.json.

use serde_json::{json, Value};
use std::collections::BTreeSet;

/// Alerta por backup falho ou com aviso. `estado` é o texto do app-backups.json (None = arquivo ainda não existe).
pub fn alertas(estado: Option<&str>) -> Vec<Value> {
    let Some(texto) = estado else { return vec![] };
    let Ok(dados) = serde_json::from_str::<Value>(texto) else {
        return vec![json!({"key": "backup:", "kind": "backup", "app": "", "text": "Não foi possível ler a agenda de backups"})];
    };
    let Some(apps) = dados.get("apps").and_then(Value::as_object) else { return vec![] };
    let mut achados = Vec::new();
    for (app, a) in apps {
        let frequencia = a.get("frequency").and_then(Value::as_str).unwrap_or("off");
        if !matches!(frequencia, "daily" | "weekly") {
            continue;
        }
        let ultimo = a.get("last").cloned().unwrap_or(json!({}));
        let estado_ultimo = ultimo.get("state").and_then(Value::as_str).unwrap_or("");
        if estado_ultimo != "failed" && estado_ultimo != "warning" {
            continue;
        }
        let verbo = if estado_ultimo == "failed" { "falhou" } else { "saiu com aviso" };
        let mensagem = ultimo.get("message").and_then(Value::as_str).unwrap_or("");
        achados.push(json!({
            "key": format!("backup:{app}"),
            "kind": "backup",
            "app": app,
            "text": format!("Backup de {app} {verbo}: {mensagem}"),
        }));
    }
    achados
}

/// Apps que a operação em andamento parou ou vai parar: o app do job e a lista de pausas.
pub fn pausados(job: Option<&Value>) -> Vec<String> {
    let Some(job) = job else { return vec![] };
    let mut nomes = BTreeSet::new();
    if let Some(app) = job.get("app").and_then(Value::as_str) {
        nomes.insert(app.to_string());
    }
    if let Some(pausas) = job.get("pauses").and_then(Value::as_array) {
        nomes.extend(pausas.iter().filter_map(Value::as_str).map(String::from));
    }
    nomes.into_iter().collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn alertas_e_pausados_batem_com_o_fixture_do_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/backup_alertas_casos.json")).unwrap();
        for caso in casos {
            let texto = caso["texto"].as_str().map(String::from).or_else(|| {
                (!caso["estado"].is_null()).then(|| caso["estado"].to_string())
            });
            let job = (!caso["job"].is_null()).then(|| caso["job"].clone());
            let got = json!({
                "alertas": alertas(texto.as_deref()),
                "pausados": pausados(job.as_ref()),
            });
            assert_eq!(got, caso["esperado"], "{}", caso["nome"]);
        }
    }
}

#[cfg(test)]
mod ao_vivo_tests {
    //! Lê o app-backups.json de verdade (BACKUP_ESTADO; sem a variável, o caminho padrão do app) e escreve os alertas
    //! em COMPARA_BACKUP para o job comparar com tests/comparar_backup_ao_vivo.py.
    use super::*;

    #[test]
    #[ignore]
    fn backup_estado_ao_vivo() {
        let caminho = std::env::var("BACKUP_ESTADO").unwrap_or_else(|_| "/var/lib/verticelab/app-backups.json".to_string());
        let texto = std::fs::read_to_string(&caminho).ok();
        let mut alertas: Vec<Value> = alertas(texto.as_deref())
            .iter()
            .map(|a| json!({"key": a["key"], "app": a["app"], "text": a["text"]}))
            .collect();
        alertas.sort_by(|a, b| a["key"].as_str().cmp(&b["key"].as_str()));
        if let Ok(saida) = std::env::var("COMPARA_BACKUP") {
            std::fs::write(saida, Value::Array(alertas).to_string()).unwrap();
        }
    }
}
