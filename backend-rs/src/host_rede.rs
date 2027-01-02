//! Portas em escuta e donos, igual a host_net (parte de sockets) e host_certs.identificar/donos.
//! Lê /proc do host (HOST_PROC, montado ro no serviço Rust), como o Python.
//! Fixture: tests/fixtures/host_portas_casos.json, gerada por scripts/gera-fixture-orfas.py com /proc/net falso.

use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::net::{Ipv4Addr, Ipv6Addr};

/// Estado de escuta: TCP LISTEN = 0A; UDP sem conexão = 07.
fn estado_de_escuta(nome: &str) -> Option<&'static str> {
    match nome {
        "tcp" | "tcp6" => Some("0A"),
        "udp" | "udp6" => Some("07"),
        _ => None,
    }
}

/// Igual a _decode_address: 8 hex por palavra, bytes invertidos; vazio se não for IPv4 nem IPv6.
pub fn decodifica_endereco(hex_ip: &str) -> String {
    if hex_ip.len() % 8 != 0 {
        return String::new();
    }
    let mut bruto: Vec<u8> = Vec::new();
    for i in (0..hex_ip.len()).step_by(8) {
        let palavra = &hex_ip[i..i + 8];
        let mut bytes = Vec::with_capacity(4);
        for j in (0..8).step_by(2) {
            match u8::from_str_radix(&palavra[j..j + 2], 16) {
                Ok(b) => bytes.push(b),
                Err(_) => return String::new(),
            }
        }
        bytes.reverse();
        bruto.extend(bytes);
    }
    match bruto.len() {
        4 => Ipv4Addr::new(bruto[0], bruto[1], bruto[2], bruto[3]).to_string(),
        16 => {
            let mut a = [0u8; 16];
            a.copy_from_slice(&bruto);
            Ipv6Addr::from(a).to_string()
        }
        _ => String::new(),
    }
}

/// Igual a exposicao(): onde a porta escuta.
pub fn exposicao(endereco: &str) -> &'static str {
    match endereco {
        "0.0.0.0" | "::" | "" => "todas",
        "127.0.0.1" | "::1" => "local",
        e if e.starts_with("127.") => "local",
        _ => "endereco",
    }
}

/// Igual a parse_sockets: `arquivos` é nome -> linhas do /proc/net (a primeira é cabeçalho).
pub fn parse_sockets(arquivos: &BTreeMap<String, Vec<String>>) -> Vec<Value> {
    let mut vistos: BTreeSet<(String, String, u32)> = BTreeSet::new();
    let mut saida: Vec<(u32, String, String, Value)> = Vec::new();
    for (nome, linhas) in arquivos {
        let Some(estado) = estado_de_escuta(nome) else { continue };
        let protocolo = if nome.starts_with("udp") { "udp" } else { "tcp" };
        for linha in linhas.iter().skip(1) {
            let campos: Vec<&str> = linha.split_whitespace().collect();
            if campos.len() < 10 || campos[3] != estado {
                continue;
            }
            let Some((hex_ip, hex_porta)) = campos[1].rsplit_once(':') else { continue };
            let Ok(porta) = u32::from_str_radix(hex_porta, 16) else { continue };
            let endereco = decodifica_endereco(hex_ip);
            if !vistos.insert((protocolo.to_string(), endereco.clone(), porta)) {
                continue;
            }
            let inode = campos[9].to_string();
            saida.push((porta, protocolo.to_string(), endereco.clone(), json!({
                "porta": porta, "protocolo": protocolo, "endereco": endereco, "inode": inode,
            })));
        }
    }
    saida.sort_by(|a, b| (a.0, &a.1, &a.2).cmp(&(b.0, &b.1, &b.2)));
    saida.into_iter().map(|(_, _, _, v)| v).collect()
}

/// Igual a SERVICOS_CONHECIDOS: pista de serviço por (porta, protocolo). Só pista, nunca o dono.
pub fn servico_conhecido(porta: u32, protocolo: &str) -> &'static str {
    match (porta, protocolo) {
        (22, "tcp") => "SSH",
        (53, _) => "DNS",
        (80, "tcp") => "HTTP",
        (139, "tcp") => "NetBIOS/SMB",
        (443, "tcp") => "HTTPS",
        (445, "tcp") => "SMB",
        (631, _) => "CUPS (impressão)",
        (1883, "tcp") => "MQTT",
        (3389, "tcp") => "RDP",
        (3702, "udp") => "WS-Discovery",
        (5353, "udp") => "mDNS",
        (5355, _) => "LLMNR",
        (5432, "tcp") => "PostgreSQL",
        (6379, "tcp") => "Redis",
        (8080, "tcp") => "HTTP (alternativo)",
        (9100, "tcp") => "Impressão (JetDirect)",
        (11434, "tcp") => "Ollama",
        (27017, "tcp") => "MongoDB",
        _ => "",
    }
}

/// Publicada: (porta, protocolo) -> (container, porta interna).
pub type Publicadas = HashMap<(u32, String), (String, Option<u32>)>;

/// Igual a identificar(): cada socket com o dono pela evidência (porta publicada, depois processo).
/// `processos`: inode -> {processo, pid, container_id}; `por_id`: id do container -> nome.
pub fn identificar(sockets: &[Value], publicadas: &Publicadas, processos: &HashMap<String, Value>, por_id: &HashMap<String, String>) -> Vec<Value> {
    let mut itens: Vec<(u64, String, String, Value)> = Vec::new();
    for s in sockets {
        let porta = s["porta"].as_u64().unwrap_or(0) as u32;
        let protocolo = s["protocolo"].as_str().unwrap_or("").to_string();
        let endereco = s["endereco"].as_str().unwrap_or("").to_string();
        let inode = s["inode"].as_str().unwrap_or("").to_string();
        let processo = processos.get(&inode).cloned().unwrap_or(json!({}));
        let (mut container, mut dono_tipo, mut fonte) = (String::new(), "", "");
        let mut porta_interna: Value = Value::Null;
        if let Some((nome, interna)) = publicadas.get(&(porta, protocolo.clone())) {
            container = nome.clone();
            dono_tipo = "container";
            fonte = "docker";
            porta_interna = interna.map(|p| json!(p)).unwrap_or(Value::Null);
        } else if processo.get("processo").and_then(Value::as_str).unwrap_or("") != "" {
            dono_tipo = "processo";
            fonte = "proc";
            let id = processo["container_id"].as_str().unwrap_or("");
            container = por_id.get(id).cloned().unwrap_or_default();
        }
        itens.push((porta as u64, protocolo.clone(), endereco.clone(), json!({
            "porta": porta,
            "protocolo": protocolo,
            "endereco": endereco,
            "exposicao": exposicao(s["endereco"].as_str().unwrap_or("")),
            "dono_tipo": dono_tipo,
            "container": container,
            "porta_interna": porta_interna,
            "processo": processo.get("processo").cloned().unwrap_or(json!("")),
            "pid": processo.get("pid").cloned().unwrap_or(Value::Null),
            "servico_conhecido": servico_conhecido(porta, &protocolo),
            "fonte": fonte,
        })));
    }
    itens.sort_by(|a, b| (a.0, &a.1, &a.2).cmp(&(b.0, &b.1, &b.2)));
    itens.into_iter().map(|(_, _, _, v)| v).collect()
}

/// Igual a donos_das_portas: porta -> container que a publica, ou vazio.
pub fn donos(escuta: &BTreeSet<u32>, publicadas: &HashMap<u32, String>) -> Vec<Value> {
    escuta.iter().map(|p| json!({"porta": p, "dono": publicadas.get(p).cloned().unwrap_or_default()})).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rede_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_portas_casos.json")).unwrap();
        let arquivos: BTreeMap<String, Vec<String>> = serde_json::from_value(f["proc_net"].clone()).unwrap();
        let sockets = parse_sockets(&arquivos);
        assert_eq!(Value::Array(sockets.clone()), f["sockets"]);

        let mut publicadas: Publicadas = HashMap::new();
        for p in f["publicadas"].as_array().unwrap() {
            publicadas.insert(
                (p["porta"].as_u64().unwrap() as u32, p["protocolo"].as_str().unwrap().to_string()),
                (p["container"].as_str().unwrap().to_string(), p["porta_interna"].as_u64().map(|v| v as u32)),
            );
        }
        let processos: HashMap<String, Value> = f["processos"].as_object().unwrap().iter().map(|(k, v)| (k.clone(), v.clone())).collect();
        let por_id: HashMap<String, String> = f["containers_por_id"].as_object().unwrap().iter().map(|(k, v)| (k.clone(), v.as_str().unwrap().to_string())).collect();
        assert_eq!(Value::Array(identificar(&sockets, &publicadas, &processos, &por_id)), f["escuta"]);

        let tcp: BTreeSet<u32> = sockets.iter().filter(|s| s["protocolo"] == "tcp").map(|s| s["porta"].as_u64().unwrap() as u32).collect();
        assert_eq!(tcp.iter().map(|p| json!(p)).collect::<Vec<_>>(), f["portas"].as_array().unwrap().clone());
        let pub_portas: HashMap<u32, String> = publicadas.iter().map(|((p, _), (c, _))| (*p, c.clone())).collect();
        assert_eq!(Value::Array(donos(&tcp, &pub_portas)), f["donos"]);
    }
}

/// Igual a socket_owners: inode -> processo dono, varrendo <root>/<pid>/fd (o /proc do host, ro).
/// Sem permissão para um fd, o inode fica de fora: "não identificado", nunca um dono inventado.
pub fn socket_owners(inodes: &BTreeSet<String>, root: &std::path::Path) -> HashMap<String, Value> {
    let mut donos: HashMap<String, Value> = HashMap::new();
    let querem: BTreeSet<&String> = inodes.iter().filter(|i| !i.is_empty() && i.as_str() != "0").collect();
    if querem.is_empty() {
        return donos;
    }
    let Ok(entradas) = std::fs::read_dir(root) else { return donos };
    let mut pids: Vec<std::path::PathBuf> = entradas
        .filter_map(|e| e.ok().map(|e| e.path()))
        .filter(|p| p.file_name().and_then(|n| n.to_str()).is_some_and(|n| !n.is_empty() && n.chars().all(|c| c.is_ascii_digit())))
        .collect();
    pids.sort();
    for pid_dir in pids {
        if donos.len() >= querem.len() {
            break;
        }
        let Ok(fds) = std::fs::read_dir(pid_dir.join("fd")) else { continue };
        for fd in fds.flatten() {
            let Ok(alvo) = std::fs::read_link(fd.path()) else { continue };
            let alvo = alvo.to_string_lossy().to_string();
            let Some(inode) = alvo.strip_prefix("socket:[").and_then(|s| s.strip_suffix(']')) else { continue };
            if !querem.iter().any(|q| q.as_str() == inode) || donos.contains_key(inode) {
                continue;
            }
            let info = info_do_processo(&pid_dir);
            donos.insert(inode.to_string(), info);
        }
    }
    donos
}

/// Igual a _process_info: nome do processo, pid e o id do container (64 hex) do cgroup.
fn info_do_processo(pid_dir: &std::path::Path) -> Value {
    let ler = |nome: &str| std::fs::read(pid_dir.join(nome)).map(|b| String::from_utf8_lossy(&b).to_string()).unwrap_or_default();
    let comm = ler("comm").trim().to_string();
    let cmdline_bruto = ler("cmdline");
    let cmdline = cmdline_bruto.split('\0').next().unwrap_or("").trim().to_string();
    let processo = if !comm.is_empty() {
        comm
    } else if !cmdline.is_empty() {
        cmdline.rsplit('/').next().unwrap_or("").to_string()
    } else {
        String::new()
    };
    let mut container_id = String::new();
    for linha in ler("cgroup").lines() {
        for parte in linha.replace('-', "/").split('/') {
            if parte.len() == 64 && parte.chars().all(|c| matches!(c, '0'..='9' | 'a'..='f')) {
                container_id = parte.to_string();
            }
        }
    }
    let pid: u64 = pid_dir.file_name().and_then(|n| n.to_str()).and_then(|n| n.parse().ok()).unwrap_or(0);
    json!({"processo": processo, "pid": pid, "container_id": container_id})
}
