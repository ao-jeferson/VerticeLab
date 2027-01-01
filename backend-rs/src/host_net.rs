//! Rede do host vista de dentro do container, lida do /proc do host (HOST_PROC), como app/host_net.py.

use std::net::Ipv4Addr;
use std::path::Path;

fn le_arquivo_rede(proc_dir: &Path, nome: &str) -> Vec<String> {
    std::fs::read_to_string(proc_dir.join("1/net").join(nome))
        .map(|t| t.lines().map(String::from).collect())
        .unwrap_or_default()
}

/// O /proc grava o endereço em hexadecimal, com os bytes invertidos.
fn hex_ip(valor: &str) -> Option<u32> {
    let bytes = u32::from_str_radix(valor, 16).ok()?;
    Some(bytes.swap_bytes())
}

/// IPv4 do servidor na interface da rota padrão; vazio se não der para descobrir.
pub fn lan_ip(proc_dir: &Path) -> String {
    lan_ip_de(&le_arquivo_rede(proc_dir, "route"), &le_arquivo_rede(proc_dir, "fib_trie"))
}

pub fn lan_ip_de(rotas: &[String], fib: &[String]) -> String {
    let linhas: Vec<Vec<&str>> = rotas.iter().skip(1).map(|l| l.split_whitespace().collect()).collect();
    let Some(padrao) = linhas.iter().find(|r| r.len() > 7 && r[1] == "00000000" && r[7] == "00000000") else {
        return String::new();
    };
    let sub: Vec<(u32, u32)> = linhas
        .iter()
        .filter(|r| r.len() > 7 && r[0] == padrao[0] && r[7] != "00000000")
        .filter_map(|r| Some((hex_ip(r[1])?, hex_ip(r[7])?)))
        .collect();
    let mut anterior = String::new();
    for linha in fib {
        if linha.contains("/32 host LOCAL") {
            if let Ok(ip) = anterior.parse::<Ipv4Addr>() {
                let endereco = u32::from(ip);
                if sub.iter().any(|(rede, mascara)| endereco & mascara == *rede) {
                    return anterior;
                }
            }
        } else if let Some((_, resto)) = linha.split_once("|--") {
            anterior = resto.trim().to_string();
        }
    }
    String::new()
}

pub fn is_private_ipv4(host: &str) -> bool {
    match host.parse::<Ipv4Addr>() {
        Ok(ip) => ip.is_private() && !ip.is_loopback(),
        Err(_) => false,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn privado_e_loopback() {
        assert!(is_private_ipv4("192.168.1.10"));
        assert!(!is_private_ipv4("127.0.0.1"));
        assert!(!is_private_ipv4("example.com"));
        assert!(!is_private_ipv4("8.8.8.8"));
    }

    #[test]
    fn acha_o_ip_da_rota_padrao() {
        let rotas = vec![
            "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask".to_string(),
            "eth0\t00000000\t0101A8C0\t0003\t0\t0\t0\t00000000".to_string(),
            "eth0\t0001A8C0\t00000000\t0001\t0\t0\t0\t00FFFFFF".to_string(),
        ];
        let fib = vec![
            " |-- 192.168.1.0".to_string(),
            "  |-- 192.168.1.10".to_string(),
            "     /32 host LOCAL".to_string(),
        ];
        assert_eq!(lan_ip_de(&rotas, &fib), "192.168.1.10");
    }
}
