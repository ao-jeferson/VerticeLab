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

/// Configuração do find de /srv (como host_helper.run no Python): /srv montado só para leitura.
pub fn configura_gravaveis() -> Value {
    json!({
        "entrypoint": ["sh"],
        "command": ["-c", SCRIPT_GRAVAVEIS, "sh", "/srv/stacks", "/srv/backups"],
        "labels": {},
        "network_mode": "none",
        "environment": {},
        "mounts": [],
        "tmpfs": {},
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": ["DAC_READ_SEARCH"],
        "devices": [],
        "volumes": { "/srv": { "bind": "/srv", "mode": "ro" } },
        "pid_mode": null,
        "privileged": false,
    })
}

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

use std::os::unix::fs::PermissionsExt;

/// Igual a _env_info: modo do infra/.env pelo caminho de VERTICELAB_HOST_INFRA (infra_env::caminho).
/// Sem caminho, ou sem arquivo, não há conferência: quem chama não responde "ok".
pub fn env_do_caminho(caminho: &std::path::Path) -> Value {
    match std::fs::metadata(caminho) {
        Ok(m) => {
            let modo = m.permissions().mode() & 0o777;
            let ok = modo & 0o077 == 0;
            json!({
                "caminho": caminho.display().to_string(),
                "existe": true,
                "modo": format!("{modo:o}"),
                "ok": ok,
                "aviso": if ok { "" } else { "segredos legíveis por outros usuários: deveria ser 600" },
            })
        }
        Err(_) => json!({"caminho": caminho.display().to_string(), "existe": false, "ok": false, "aviso": "arquivo não encontrado"}),
    }
}
