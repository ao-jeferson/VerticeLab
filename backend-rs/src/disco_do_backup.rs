//! Discos físicos onde uma pasta pode estar, igual a app/app_backup.py::_disks_of. Uma união mergerfs
//! espalha os arquivos pelos discos dela: conta todos (conservador).

use crate::app_folders::inside;
use serde_json::Value;
use std::collections::BTreeSet;

/// `volumes` vem de rotas_host::install_volumes (mesmas chaves de host_disks.install_volumes).
pub fn disks_of(caminho: &str, volumes: &[Value]) -> BTreeSet<String> {
    discos_de(caminho, volumes, 0)
}

fn discos_de(caminho: &str, volumes: &[Value], profundidade: u32) -> BTreeSet<String> {
    // Python: max(..., key=len(mount)); o primeiro de maior tamanho ganha.
    let dono = volumes
        .iter()
        .filter(|v| {
            let ponto = v["mount"].as_str().unwrap_or("");
            inside(caminho, ponto) || ponto == "/"
        })
        .fold(None::<&Value>, |atual, v| match atual {
            Some(a) if a["mount"].as_str().map_or(0, str::len) >= v["mount"].as_str().map_or(0, str::len) => Some(a),
            _ => Some(v),
        });
    let Some(dono) = dono else {
        return BTreeSet::new();
    };
    if dono["fs"].as_str() == Some("mergerfs") && profundidade < 4 {
        return dono["source"]
            .as_str()
            .unwrap_or("")
            .split(':')
            .flat_map(|ramo| discos_de(ramo, volumes, profundidade + 1))
            .collect();
    }
    dono["disks"]
        .as_array()
        .map(|d| d.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn volume(ponto: &str, fs: &str, origem: &str, discos: &[&str]) -> Value {
        json!({ "mount": ponto, "fs": fs, "source": origem, "disks": discos })
    }

    #[test]
    fn volume_mais_especifico_ganha() {
        let vols = vec![volume("/", "ext4", "/dev/sda1", &["sda"]), volume("/srv/bk", "ext4", "/dev/sdb1", &["sdb"])];
        assert_eq!(disks_of("/srv/bk/app", &vols), BTreeSet::from(["sdb".to_string()]));
        assert_eq!(disks_of("/var/x", &vols), BTreeSet::from(["sda".to_string()]));
    }

    #[test]
    fn sem_volume_nenhum_sai_vazio() {
        assert!(disks_of("/x", &[]).is_empty());
    }

    #[test]
    fn mergerfs_conta_todos_os_ramos() {
        let vols = vec![
            volume("/srv/uniao", "mergerfs", "/mnt/d1:/mnt/d2", &[]),
            volume("/mnt/d1", "ext4", "/dev/sdb1", &["sdb"]),
            volume("/mnt/d2", "ext4", "/dev/sdc1", &["sdc"]),
        ];
        assert_eq!(
            disks_of("/srv/uniao/backup", &vols),
            BTreeSet::from(["sdb".to_string(), "sdc".to_string()])
        );
    }
}

#[cfg(test)]
mod fixture_python {
    use super::*;

    // Casos de scripts/gera-fixture-disco.py: o _disks_of do Python sobre o mountinfo de tests/fixtures/host_proc.
    // Os discos reais vêm do /sys; o teste põe "d:<ponto>" em cada volume para comparar só o dono e o mergerfs.
    #[test]
    fn disks_of_bate_com_o_python_sobre_o_mountinfo_do_host() {
        let mountinfo = include_str!("../../tests/fixtures/host_proc/1/mountinfo");
        let mut volumes = crate::rotas_host::install_volumes(mountinfo, std::path::Path::new("/sem/sys"));
        for v in volumes.iter_mut() {
            let ponto = v["mount"].as_str().unwrap_or("").to_string();
            let mergerfs = v["fs"].as_str() == Some("mergerfs");
            v["disks"] = if mergerfs { serde_json::json!([]) } else { serde_json::json!([format!("d:{ponto}")]) };
        }
        let casos: serde_json::Value = serde_json::from_str(include_str!("../../tests/fixtures/disco_do_backup_casos.json")).unwrap();
        for c in casos.as_array().unwrap() {
            let caminho = c["caminho"].as_str().unwrap();
            let obtido: Vec<String> = disks_of(caminho, &volumes).into_iter().collect();
            let esperado: Vec<String> = c["esperado"].as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect();
            assert_eq!(obtido, esperado, "caminho {caminho}");
        }
    }
}
