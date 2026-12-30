//! Configuração do container auxiliar de vida curta, igual a app/host_helper.py::run.
//! Só monta a configuração (sem Docker): o fixture tests/fixtures/auxiliar_host_casos.json, gerado
//! pelo Python com o Docker simulado, prova que as duas pontas pedem o mesmo container.

use serde_json::{json, Value};

pub const LABEL: &str = "verticelab.helper";

/// Mesmo texto de app/host_disks.py::USAGE_SCRIPT. Uma linha de JSON: caminho -> [total, usado, disponível].
pub const USAGE_SCRIPT: &str = r#"
import json, os, sys
out = {}
for path in sys.argv[1:]:
    try:
        s = os.statvfs("/host" + path)
    except OSError:
        continue
    out[path] = [s.f_blocks * s.f_frsize, (s.f_blocks - s.f_bfree) * s.f_frsize, s.f_bavail * s.f_frsize]
print(json.dumps(out))
"#;

/// Configuração do container da leitura de uso: `python -I -c` com os caminhos, DAC_READ_SEARCH e `/` em `/host` só leitura.
pub fn configura_uso(montagens: &[String]) -> Value {
    let mut comando = vec!["-I".to_string(), "-c".to_string(), USAGE_SCRIPT.to_string()];
    comando.extend(montagens.iter().cloned());
    json!({
        "entrypoint": ["python"],
        "command": comando,
        "labels": {LABEL: "<dono>"},
        "network_mode": "none",
        "environment": {},
        "mounts": [],
        "tmpfs": {},
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": ["DAC_READ_SEARCH"],
        "devices": [],
        "volumes": {"/": {"bind": "/host", "mode": "ro"}},
        "pid_mode": null,
        "privileged": false,
    })
}

/// Configuração de um smartctl sobre `/dev/<disco>`: SYS_ADMIN no NVMe, SYS_RAWIO nos demais, disco aberto para escrita.
pub fn configura_smartctl(disco: &str, nvme: bool, args: &[&str]) -> Value {
    let caminho = format!("/dev/{disco}");
    let cap = if nvme { "SYS_ADMIN" } else { "SYS_RAWIO" };
    let mut comando = vec!["-j".to_string()];
    comando.extend(args.iter().map(|a| a.to_string()));
    comando.push(caminho.clone());
    json!({
        "entrypoint": ["smartctl"],
        "command": comando,
        "labels": {LABEL: "<dono>"},
        "network_mode": "none",
        "environment": {},
        "mounts": [],
        "tmpfs": {},
        "read_only": true,
        "security_opt": ["no-new-privileges"],
        "cap_drop": ["ALL"],
        "cap_add": [cap],
        "devices": [format!("{caminho}:{caminho}:rw")],
        "volumes": {},
        "pid_mode": null,
        "privileged": false,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn configuracao_bate_com_o_auxiliar_do_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/auxiliar_host_casos.json")).unwrap();
        for caso in casos {
            let got: Value = match caso["chamada"].as_str().unwrap() {
                "usage" => configura_uso(&["/".to_string(), "/dados".to_string()]),
                _ => {
                    let nome = caso["nome"].as_str().unwrap();
                    if nome.contains("NVMe") {
                        configura_smartctl("nvme0n1", true, &["-a"])
                    } else {
                        configura_smartctl("sda", false, &["-a", "-n", "standby,3"])
                    }
                }
            };
            let esperado = &caso["criacao"];
            // O fixture traz também a imagem, que vem do container do painel: fora desta comparação.
            for chave in ["entrypoint", "command", "labels", "network_mode", "environment", "mounts", "tmpfs", "read_only",
                          "security_opt", "cap_drop", "cap_add", "devices", "volumes", "pid_mode", "privileged"] {
                assert_eq!(got.get(chave), esperado.get(chave), "{}: {chave}", caso["nome"]);
            }
        }
    }
}
