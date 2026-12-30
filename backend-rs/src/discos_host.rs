//! Descoberta de discos e volumes do host, igual a app/host_disks.py (physical_disks, host_volumes).
//! Recebe a raiz do sysfs e o texto do mountinfo: assim roda sobre a árvore do fixture e sobre /sys de verdade.
//! Fixture: tests/fixtures/volumes_fisicos_casos.json (tests/gerar_volumes_fisicos.py).

use crate::alertas_host::round1;
use serde_json::{json, Value};
use std::{
    collections::BTreeSet,
    fs,
    path::{Path, PathBuf},
};

const GIB: f64 = 1024.0 * 1024.0 * 1024.0;

/// Conteúdo de um arquivo do sysfs, sem espaços das bordas; "" se não der para ler (igual a _text).
fn texto(p: &Path) -> String {
    fs::read_to_string(p).map(|s| s.trim().to_string()).unwrap_or_default()
}

fn nomes(dir: &Path) -> Vec<String> {
    let mut v: Vec<String> = fs::read_dir(dir)
        .map(|rd| rd.filter_map(|e| e.ok()).map(|e| e.file_name().to_string_lossy().into_owned()).collect())
        .unwrap_or_default();
    v.sort();
    v
}

fn nome_do_pai_real(p: &Path) -> Option<String> {
    let real = fs::canonicalize(p).ok()?;
    real.parent()?.file_name().map(|n| n.to_string_lossy().into_owned())
}

/// Igual ao `re.match(r"sr|fd|nbd|mmcblk\d+(boot|rpmb)", name)`: a partir do começo do nome.
fn ignorado(name: &str) -> bool {
    if name.starts_with("sr") || name.starts_with("fd") || name.starts_with("nbd") {
        return true;
    }
    match name.strip_prefix("mmcblk") {
        Some(resto) => {
            let digitos = resto.chars().take_while(|c| c.is_ascii_digit()).count();
            digitos > 0 && (resto[digitos..].starts_with("boot") || resto[digitos..].starts_with("rpmb"))
        }
        None => false,
    }
}

fn tipo_do_disco(name: &str, bloco: &Path) -> &'static str {
    if name.starts_with("nvme") {
        return "NVMe";
    }
    if name.starts_with("mmcblk") {
        return "Cartão SD ou eMMC";
    }
    if name.starts_with("vd") || name.starts_with("xvd") {
        return "Disco virtual";
    }
    if texto(&bloco.join("queue/rotational")) == "1" { "HD" } else { "SSD" }
}

/// Discos com dispositivo por trás (sem loop, zram, LVM, RAID, CD nem partições da eMMC). Igual a physical_disks.
pub fn physical_disks(sys: &Path) -> Vec<Value> {
    let mut discos = Vec::new();
    for name in nomes(&sys.join("block")) {
        let bloco = sys.join("block").join(&name);
        if !bloco.join("device").exists() || ignorado(&name) {
            continue;
        }
        let setores: i64 = texto(&bloco.join("size")).parse().unwrap_or(0);
        let tamanho = setores * 512;
        if tamanho != 0 && texto(&bloco.join("hidden")) != "1" {
            discos.push(json!({
                "device": name,
                "model": texto(&bloco.join("device/model")),
                "type": tipo_do_disco(&name, &bloco),
                "size_gb": round1(tamanho as f64 / GIB),
            }));
        }
    }
    discos
}

/// Discos físicos sob um dispositivo de bloco, passando por partição, LVM, RAID e criptografia. Igual a _base_disks.
fn discos_base(sys: &Path, name: &str) -> BTreeSet<String> {
    let no = sys.join("class/block").join(name);
    if no.join("partition").exists() {
        return nome_do_pai_real(&no).map(|pai| discos_base(sys, &pai)).unwrap_or_default();
    }
    let escravos = nomes(&no.join("slaves"));
    if escravos.is_empty() {
        return BTreeSet::from([name.to_string()]);
    }
    escravos.iter().flat_map(|s| discos_base(sys, s)).collect()
}

/// Dispositivos de bloco de um volume montado. Igual a _block_names.
fn nomes_de_bloco(sys: &Path, majmin: &str, origem: &str) -> Vec<String> {
    let link = sys.join("dev/block").join(majmin);
    if link.exists() {
        if let Ok(real) = fs::canonicalize(&link) {
            if let Some(n) = real.file_name() {
                return vec![n.to_string_lossy().into_owned()];
            }
        }
    }
    let base = origem.rsplit('/').next().unwrap_or(origem).to_string();
    let mut nome = base.clone();
    if origem.starts_with("/dev/mapper/") {
        for dm in nomes(&sys.join("block")).into_iter().filter(|n| n.starts_with("dm-")) {
            if texto(&sys.join("block").join(&dm).join("dm/name")) == base {
                nome = dm;
                break;
            }
        }
    }
    for fs_btrfs in nomes(&sys.join("fs/btrfs")) {
        let membros = nomes(&sys.join("fs/btrfs").join(&fs_btrfs).join("devices"));
        if membros.contains(&nome) {
            return membros;
        }
    }
    vec![nome]
}

/// Como `re.sub(r"\\(\d{3})", ...)` do mountinfo: \040 vira espaço. Trabalha em caracteres, para não cortar acentos.
pub(crate) fn desescapa(s: &str) -> String {
    let cs: Vec<char> = s.chars().collect();
    let mut out = String::new();
    let mut i = 0;
    while i < cs.len() {
        let octal = |c: char| ('0'..='7').contains(&c);
        if cs[i] == '\\' && i + 3 < cs.len() && octal(cs[i + 1]) && octal(cs[i + 2]) && octal(cs[i + 3]) {
            let codigo = (cs[i + 1] as u32 - '0' as u32) * 64 + (cs[i + 2] as u32 - '0' as u32) * 8 + (cs[i + 3] as u32 - '0' as u32);
            out.push(char::from_u32(codigo).unwrap_or('?'));
            i += 4;
        } else {
            out.push(cs[i]);
            i += 1;
        }
    }
    out
}

#[cfg(test)]
mod escape_tests {
    use super::desescapa;

    #[test]
    fn desescapa_octal_e_preserva_acentos() {
        assert_eq!(desescapa("/mnt/ro\\040copia"), "/mnt/ro copia");
        assert_eq!(desescapa("/mídia/São\\040Paulo"), "/mídia/São Paulo");
        assert_eq!(desescapa("/sem\\barra"), "/sem\\barra");
    }
}

/// Volumes montados em disco, um por sistema de arquivos (o ponto de montagem mais curto). Igual a host_volumes.
pub fn host_volumes(mountinfo: &str, sys: &Path) -> Vec<Value> {
    let mut ordem: Vec<String> = Vec::new();
    let mut volumes: Vec<(String, Value)> = Vec::new();
    for linha in mountinfo.lines() {
        let Some((esquerda, direita)) = linha.split_once(" - ") else { continue };
        let campos: Vec<&str> = esquerda.split_whitespace().collect();
        let cauda: Vec<&str> = direita.split_whitespace().collect();
        if campos.len() < 5 || cauda.len() < 2 {
            continue;
        }
        let (tipo_fs, origem) = (cauda[0], cauda[1]);
        if tipo_fs != "zfs"
            && (!origem.starts_with("/dev/") || matches!(tipo_fs, "devtmpfs" | "squashfs" | "iso9660"))
        {
            continue;
        }
        let ponto = desescapa(campos[4]);
        let chave = if matches!(tipo_fs, "zfs" | "btrfs") { origem.to_string() } else { campos[2].to_string() };
        if let Some(pos) = ordem.iter().position(|k| *k == chave) {
            let atual = volumes[pos].1["mount"].as_str().unwrap_or("").chars().count();
            if atual <= ponto.chars().count() {
                continue;
            }
        }
        let discos: Vec<String> = if tipo_fs == "zfs" {
            Vec::new()
        } else {
            let mut base = BTreeSet::new();
            for n in nomes_de_bloco(sys, campos[2], origem) {
                base.extend(discos_base(sys, &n));
            }
            base.into_iter().collect()
        };
        let somente_leitura = cauda.len() > 2 && cauda[2].split(',').next() == Some("ro");
        let valor = json!({
            "mount": ponto,
            "source": origem,
            "fs": tipo_fs,
            "disks": discos,
            "read_only": somente_leitura,
        });
        match ordem.iter().position(|k| *k == chave) {
            Some(pos) => volumes[pos].1 = valor,
            None => {
                ordem.push(chave.clone());
                volumes.push((chave, valor));
            }
        }
    }
    volumes.into_iter().map(|(_, v)| v).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Monta a árvore do fixture numa pasta temporária e confere a descoberta com a saída do Python.
    #[test]
    fn descoberta_bate_com_o_fixture_do_python() {
        let casos: Value = serde_json::from_str(include_str!("../../tests/fixtures/volumes_fisicos_casos.json")).unwrap();
        let raiz = std::env::temp_dir().join(format!("vl-discos-{}", std::process::id()));
        let _ = fs::remove_dir_all(&raiz);
        for entrada in casos["arvore"].as_array().unwrap() {
            let caminho: PathBuf = raiz.join(entrada["caminho"].as_str().unwrap());
            match entrada["tipo"].as_str().unwrap() {
                "dir" => fs::create_dir_all(&caminho).unwrap(),
                "arquivo" => {
                    fs::create_dir_all(caminho.parent().unwrap()).unwrap();
                    fs::write(&caminho, entrada["valor"].as_str().unwrap()).unwrap();
                }
                _ => {
                    fs::create_dir_all(caminho.parent().unwrap()).unwrap();
                    std::os::unix::fs::symlink(entrada["valor"].as_str().unwrap(), &caminho).unwrap();
                }
            }
        }
        let sys = raiz.join("sys");
        let mountinfo = fs::read_to_string(raiz.join("proc/1/mountinfo")).unwrap();
        let discos = physical_disks(&sys);
        let volumes = host_volumes(&mountinfo, &sys);
        let _ = fs::remove_dir_all(&raiz);
        assert_eq!(Value::Array(discos), casos["discos"]);
        assert_eq!(Value::Array(volumes), casos["volumes"]);
    }
}

#[cfg(test)]
mod ao_vivo_tests {
    //! Lê o /sys e o mountinfo desta máquina (HOST_PROC aponta para uma cópia no CI). Escreve em COMPARA_DISCOS.
    use super::*;

    #[test]
    #[ignore]
    fn discos_e_volumes_ao_vivo() {
        let proc_ = std::env::var("HOST_PROC").unwrap_or_else(|_| "/proc".to_string());
        let mountinfo = fs::read_to_string(Path::new(&proc_).join("1/mountinfo")).unwrap();
        let saida = json!({
            "discos": physical_disks(Path::new("/sys")),
            "volumes": host_volumes(&mountinfo, Path::new("/sys")),
            "instalaveis": crate::rotas_host::install_volumes(&mountinfo, Path::new("/sys")),
        });
        if let Ok(caminho) = std::env::var("COMPARA_DISCOS") {
            fs::write(caminho, saida.to_string()).unwrap();
        }
    }
}
