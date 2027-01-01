//! Pastas do host que cada app usa, igual a disk_usage.folders (parte pura, sem leitura do disco).
//! Fixture: tests/fixtures/disco_pastas_casos.json, gerada pelo Python com containers fixos.
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};

const RAIZES_COMPARTILHADAS: [&str; 11] = [
    "/", "/home", "/mnt", "/media", "/opt", "/root", "/srv", "/srv/stacks", "/var", "/var/lib", "/var/log",
];
const PREFIXOS_DE_SISTEMA: [&str; 8] = ["/proc/", "/sys/", "/dev/", "/run/", "/var/run/", "/etc/", "/usr/", "/boot/"];
// "/var/lib/docker" e "/var/lib/docker/volumes" também são compartilhadas (ver SHARED_ROOTS).

/// Igual a disk_usage.folders. Retorna caminho do host -> apps que o usam (ordenados).
pub fn pastas(containers: &[Value]) -> BTreeMap<String, BTreeSet<String>> {
    let mut donos: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    for c in containers {
        let rotulos = c.get("Labels").cloned().unwrap_or(json!({}));
        let app = rotulos
            .get("com.docker.compose.project")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .map(String::from)
            .unwrap_or_else(|| {
                c["Names"][0].as_str().unwrap_or("").trim_start_matches('/').to_string()
            });
        for montagem in c.get("Mounts").and_then(|m| m.as_array()).map(|a| a.as_slice()).unwrap_or(&[]) {
            let tipo = montagem["Type"].as_str().unwrap_or("");
            let origem = montagem["Source"].as_str().unwrap_or("").trim_end_matches('/');
            let origem = if origem.is_empty() { "/" } else { origem };
            if tipo != "bind" && tipo != "volume" || !origem.starts_with('/') {
                continue;
            }
            if RAIZES_COMPARTILHADAS.contains(&origem)
                || origem == "/var/lib/docker"
                || origem == "/var/lib/docker/volumes"
            {
                continue;
            }
            let com_barra = format!("{origem}/");
            if PREFIXOS_DE_SISTEMA.iter().any(|p| com_barra.starts_with(p)) || com_barra.starts_with("/tmp/") {
                continue;
            }
            donos.entry(origem.to_string()).or_default().insert(app.clone());
        }
    }
    // Uma pasta dentro de outra conta só na de fora, como no Python (sorted por caminho).
    let mut raizes: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    for (caminho, apps) in &donos {
        let externa = raizes.keys().find(|r| caminho.starts_with(&format!("{r}/"))).cloned();
        raizes.entry(externa.unwrap_or_else(|| caminho.clone())).or_default().extend(apps.iter().cloned());
    }
    raizes
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pastas_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/disco_pastas_casos.json")).unwrap();
        let rust = pastas(f["containers"].as_array().unwrap());
        let convertido: BTreeMap<String, Vec<String>> = rust.into_iter().map(|(k, v)| (k, v.into_iter().collect())).collect();
        let esperado: BTreeMap<String, Vec<String>> = serde_json::from_value(f["saida"].clone()).unwrap();
        assert_eq!(convertido, esperado);
    }
}
