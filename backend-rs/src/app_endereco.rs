//! Endereço do app no domínio (app_address no Python). Parte pura: o domínio de uma rota e o
//! motivo de o Traefik não atender. O teste de alcance pela rede (reach) fica no Python por enquanto.

use regex::Regex;
use std::sync::OnceLock;

fn host_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"Host\(`([^`]+)`\)").unwrap())
}

/// Domínio da primeira rota do Traefik nos rótulos do app (host_of). Os rótulos vêm como "chave=valor", em ordem.
pub fn host_de(labels: &[String]) -> String {
    // Igual ao dict do Python: a última ocorrência de uma chave vale, na posição da primeira.
    let mut pares: Vec<(String, String)> = Vec::new();
    for x in labels {
        let (k, v) = x.split_once('=').unwrap_or((x.as_str(), ""));
        match pares.iter_mut().find(|(pk, _)| pk == k) {
            Some(par) => par.1 = v.to_string(),
            None => pares.push((k.to_string(), v.to_string())),
        }
    }
    for (k, v) in &pares {
        if k.starts_with("traefik.http.routers.") && k.ends_with(".rule") {
            if let Some(c) = host_re().captures(v) {
                return c[1].to_string();
            }
        }
    }
    String::new()
}

/// Motivo de o Traefik não atender o domínio (route_problem), ou None se a rota está ativa.
pub fn problema_de_rota(roteadores: &[serde_json::Value], host: &str) -> Option<String> {
    let alvo = format!("`{host}`");
    let Some(rota) = roteadores.iter().find(|r| r["rule"].as_str().is_some_and(|s| s.contains(&alvo))) else {
        return Some("O Traefik ainda não tem a rota deste app.".into());
    };
    if rota["status"].as_str() != Some("enabled") {
        let erros: Vec<&str> = rota["error"].as_array().map(|a| a.iter().filter_map(|x| x.as_str()).collect()).unwrap_or_default();
        let motivo = if erros.is_empty() { "motivo não informado".to_string() } else { erros.join("; ") };
        return Some(format!("O Traefik recusou a rota deste app: {motivo}."));
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn host_sai_da_primeira_regra_de_roteador() {
        let labels = vec![
            "traefik.enable=true".to_string(),
            "traefik.http.routers.meuapp.rule=Host(`meuapp.exemplo.com`)".to_string(),
            "traefik.http.routers.meuapp-2.rule=Host(`outro.exemplo.com`)".to_string(),
        ];
        assert_eq!(host_de(&labels), "meuapp.exemplo.com");
        assert_eq!(host_de(&["x=y".to_string()]), "");
    }
}
