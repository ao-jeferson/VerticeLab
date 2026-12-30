//! Rotas de leitura do host, iguais a app/main.py: /api/host/volumes e /api/disks/smart.
//! As mudanças do SMART batem com alerts.smart_with_changes (fixture tests/fixtures/smart_mudancas_casos.json).
use crate::alertas;
use crate::alertas_laco::unioes_mergerfs;
use crate::discos_host;
use serde_json::{json, Value};
use std::path::Path;

/// Volumes instaláveis: os do host e as uniões mergerfs, por ponto de montagem, como host_disks.install_volumes.
/// O volume do host ganha de uma união com o mesmo ponto.
pub fn install_volumes(mountinfo: &str, sys: &Path) -> Vec<Value> {
    let mut achados: Vec<Value> = discos_host::host_volumes(mountinfo, sys);
    for uniao in unioes_mergerfs(mountinfo) {
        let ponto = uniao["mount"].as_str().unwrap_or("").to_string();
        if !achados.iter().any(|v| v["mount"].as_str() == Some(ponto.as_str())) {
            achados.push(uniao);
        }
    }
    achados.sort_by(|a, b| a["mount"].as_str().cmp(&b["mount"].as_str()));
    achados
}

/// Igual a time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)) do history.iso.
pub fn iso(ts: i64) -> String {
    chrono::DateTime::from_timestamp(ts, 0)
        .map(|d| d.format("%Y-%m-%dT%H:%M:%SZ").to_string())
        .unwrap_or_default()
}

/// Igual a alerts.smart_with_changes: cada disco com as 10 mudanças mais recentes dele (o log vem do mais novo).
pub fn smart_com_mudancas(discos: &[Value], log: &[Value]) -> Vec<Value> {
    discos
        .iter()
        .map(|d| {
            let id = alertas::disk_id(d);
            let mudancas: Vec<Value> = log
                .iter()
                .filter(|e| e["disk"].as_str() == Some(id.as_str()))
                .take(10)
                .map(|e| {
                    json!({
                        "time": iso(e["ts"].as_i64().unwrap_or(0)),
                        "text": e["text"],
                        "worse": e["worse"].as_i64().unwrap_or(0) != 0,
                    })
                })
                .collect();
            let mut saida = d.as_object().cloned().unwrap_or_default();
            saida.insert("changes".into(), Value::Array(mudancas));
            Value::Object(saida)
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mudancas_do_smart_batem_com_o_fixture_do_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/smart_mudancas_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            let discos = caso["discos"].as_array().unwrap();
            let log = caso["log"].as_array().unwrap();
            assert_eq!(smart_com_mudancas(discos, log), caso["esperado"].as_array().unwrap().clone(), "{nome}");
        }
    }

    #[test]
    fn volumes_do_host_ganham_de_uniao_no_mesmo_ponto() {
        let mountinfo = "35 1 0:33 / /dados rw - fuse.mergerfs /disco1 rw\n\
                         36 1 8:1 / / rw - ext4 /dev/sda1 rw\n";
        let volumes = install_volumes(mountinfo, Path::new("/sem-sys"));
        let pontos: Vec<&str> = volumes.iter().filter_map(|v| v["mount"].as_str()).collect();
        assert_eq!(pontos, vec!["/", "/dados"]);
        assert_eq!(volumes[1]["fs"], "mergerfs");
    }
}
