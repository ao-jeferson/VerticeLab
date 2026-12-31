//! Conferências de metadados do host, igual a host_checks.conferencias (parte pura).
//! O modo do infra/.env e a lista de pastas graváveis por todos vêm de fora: a leitura do
//! infra/.env ainda depende de decisão pendente (caminho do host no serviço Rust).
//! Fixture: tests/fixtures/host_conferencias_casos.json, gerada por scripts/gera-fixture-orfas.py.

use serde_json::{json, Value};

/// Igual a conferencias(): ok só se o env estiver ok e nenhuma pasta for gravável por todos.
pub fn conferencias(env: &Value, gravaveis: &[String]) -> Value {
    let env_ok = env.get("ok").and_then(Value::as_bool).unwrap_or(false);
    json!({"env": env, "gravaveis_por_todos": gravaveis, "ok": env_ok && gravaveis.is_empty()})
}

/// Mesmo script de host_checks._gravaveis_por_todos.
pub const SCRIPT_GRAVAVEIS: &str = r#"find "$1" "$2" -maxdepth 2 -perm -0002 2>/dev/null | head -50; exit 0"#;

/// Linhas não vazias da saída do find.
pub fn gravaveis_de(saida: &str) -> Vec<String> {
    saida.lines().filter(|l| !l.trim().is_empty()).map(String::from).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn conferencias_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_conferencias_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let gravaveis: Vec<String> = serde_json::from_value(caso["gravaveis"].clone()).unwrap();
            assert_eq!(conferencias(&caso["env"], &gravaveis), caso["resultado"], "caso: {}", caso["nome"]);
        }
    }
}
