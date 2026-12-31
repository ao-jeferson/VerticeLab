//! Leitura de /srv/stacks para os restos de apps (GET /api/host/arquivos-orfaos), igual ao host_helper.run
//! do Python: um container com /srv/stacks montado só para leitura, sem rede, com DAC_READ_SEARCH.
//! Não usa o auxiliar da [R8]: a operação é outra (du por pasta). Ressalva: a configuração repete a de leitura.

use serde_json::{json, Value};
use std::collections::BTreeSet;

const STACKS: &str = "/srv/stacks";

/// Mesmo script de host_orphans._lista_bruta.
const SCRIPT_DU: &str = r#"du -sb -- "$1"/* "$1"/stacks/* 2>/dev/null; exit 0"#;

pub fn configura_du() -> Value {
    json!({
        "entrypoint": ["sh"],
        "command": ["-c", SCRIPT_DU, "sh", STACKS],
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
        "volumes": { STACKS: { "bind": STACKS, "mode": "ro" } },
        "pid_mode": null,
        "privileged": false,
    })
}

/// Nomes de containers e de projetos, em minúsculas (igual a host_orphans._instalados).
pub fn instalados(containers: &[Value]) -> BTreeSet<String> {
    let mut nomes = BTreeSet::new();
    for c in containers {
        if let Some(n) = c.get("Names").and_then(Value::as_array).and_then(|n| n.first()).and_then(Value::as_str) {
            nomes.insert(n.trim_start_matches('/').to_lowercase());
        }
        if let Some(p) = c.get("Labels").and_then(|l| l.get("com.docker.compose.project")).and_then(Value::as_str) {
            nomes.insert(p.to_lowercase());
        }
    }
    nomes
}
