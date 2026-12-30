//! Busca de um endereço que a pessoa digitou (feed, calendário), feita pelo servidor, igual a app/safe_fetch.py.
//! Recusa loopback, link-local (metadados de nuvem), não especificado, multicast, reservado e a rede do Docker
//! (172.16.0.0/12). Permite a rede local da casa e o CGNAT (Tailscale). Conecta no IP checado, sem nova consulta de DNS,
//! e repete a checagem em cada redirecionamento. Limite de tempo: 8 s, 3 redirecionamentos.

use reqwest::header;
use std::{
    net::{IpAddr, Ipv4Addr, Ipv6Addr, SocketAddr},
    time::Duration,
};
use url::{Host, Url};

pub const MAX_REDIRECTS: usize = 3;
pub const NO_RESPONSE: &str = "O site do feed não respondeu. Confira o endereço e a internet do servidor.";
pub const TOO_BIG: &str = "O feed é grande demais (mais de 1 MB).";
pub const MAX_BYTES: usize = 1_000_000;
pub const REFUSED: &str = "Esse endereço aponta para a rede interna do servidor, e isso não é permitido.";
const SCHEME: &str = "Use um endereço que comece com http:// ou https://.";
const CREDENTIALS: &str = "Endereços com usuário e senha não são aceitos.";
const NOT_FOUND: &str = "Não encontrei esse endereço na internet.";
const TOO_MANY_REDIRECTS: &str = "Redirecionamentos demais.";

/// Endereço IP permitido para o servidor buscar.
pub fn allowed(ip: IpAddr) -> bool {
    let ip = match ip {
        IpAddr::V6(v6) => v6.to_ipv4_mapped().map(IpAddr::V4).unwrap_or(IpAddr::V6(v6)),
        v4 => v4,
    };
    match ip {
        IpAddr::V4(v4) => {
            let o = v4.octets();
            let docker = o[0] == 172 && (o[1] & 0xF0) == 16;
            !(v4.is_loopback() || v4.is_link_local() || v4.is_multicast() || v4.is_unspecified() || docker || o[0] >= 240)
        }
        IpAddr::V6(v6) => {
            let first = v6.segments()[0];
            let link_local = (first & 0xFFC0) == 0xFE80;
            !(v6.is_loopback() || v6.is_unspecified() || v6.is_multicast() || link_local)
        }
    }
}

/// Esquema, credenciais e formato. Devolve a URL já analisada.
fn syntax(raw: &str) -> Result<Url, String> {
    let url = Url::parse(raw.trim()).map_err(|_| SCHEME.to_string())?;
    if !matches!(url.scheme(), "http" | "https") || url.host().is_none() {
        return Err(SCHEME.into());
    }
    if !url.username().is_empty() || url.password().is_some() {
        return Err(CREDENTIALS.into());
    }
    Ok(url)
}

/// Checagem sem rede: formato e, se o host for IP literal, o IP. Nomes não são consultados aqui.
pub fn check_literal(raw: &str) -> Result<String, String> {
    let url = syntax(raw)?;
    let literal = match url.host() {
        Some(Host::Ipv4(ip)) => Some(IpAddr::V4(ip)),
        Some(Host::Ipv6(ip)) => Some(IpAddr::V6(ip)),
        _ => None,
    };
    if let Some(ip) = literal {
        if !allowed(ip) {
            return Err(REFUSED.into());
        }
    }
    Ok(raw.trim().to_string())
}

/// Resolve o host e confere todos os IPs. Devolve o primeiro, que será usado para conectar.
async fn resolve_checked(url: &Url) -> Result<(Option<String>, SocketAddr), String> {
    let port = url.port_or_known_default().unwrap_or(80);
    match url.host() {
        Some(Host::Ipv4(ip)) => check_one(IpAddr::V4(ip), port).map(|a| (None, a)),
        Some(Host::Ipv6(ip)) => check_one(IpAddr::V6(ip), port).map(|a| (None, a)),
        Some(Host::Domain(domain)) => {
            let addrs: Vec<SocketAddr> = tokio::net::lookup_host((domain, port))
                .await
                .map_err(|_| NOT_FOUND.to_string())?
                .collect();
            if addrs.is_empty() {
                return Err(NOT_FOUND.into());
            }
            for a in &addrs {
                if !allowed(a.ip()) {
                    return Err(REFUSED.into());
                }
            }
            Ok((Some(domain.to_string()), addrs[0]))
        }
        None => Err(SCHEME.into()),
    }
}

fn check_one(ip: IpAddr, port: u16) -> Result<SocketAddr, String> {
    if allowed(ip) {
        Ok(SocketAddr::new(ip, port))
    } else {
        Err(REFUSED.into())
    }
}

/// Devolve (corpo, tipo de conteúdo). Erros são mensagens para a pessoa.
pub async fn fetch(raw: &str) -> Result<(Vec<u8>, String), String> {
    let mut current = raw.trim().to_string();
    for _ in 0..=MAX_REDIRECTS {
        let url = syntax(&current)?;
        let (domain, addr) = resolve_checked(&url).await?;
        let mut builder = reqwest::Client::builder()
            .timeout(Duration::from_secs(8))
            .redirect(reqwest::redirect::Policy::none());
        if let Some(domain) = domain {
            builder = builder.resolve(&domain, addr);
        }
        let client = builder.build().map_err(|_| NO_RESPONSE.to_string())?;
        let resp = client
            .get(url.clone())
            .header(header::ACCEPT, "application/rss+xml, application/atom+xml, application/feed+json, */*;q=0.1")
            .send()
            .await
            .map_err(|_| NO_RESPONSE.to_string())?;
        let code = resp.status().as_u16();
        if matches!(code, 301 | 302 | 303 | 307 | 308) {
            let location = resp
                .headers()
                .get(header::LOCATION)
                .and_then(|v| v.to_str().ok())
                .unwrap_or("")
                .to_string();
            current = url.join(&location).map_err(|_| SCHEME.to_string())?.to_string();
            continue;
        }
        if resp.error_for_status_ref().is_err() {
            return Err(NO_RESPONSE.to_string());
        }
        let mut resp = resp;
        let kind = resp
            .headers()
            .get(header::CONTENT_TYPE)
            .and_then(|v| v.to_str().ok())
            .unwrap_or("")
            .to_string();
        let mut body: Vec<u8> = Vec::new();
        while let Some(chunk) = resp.chunk().await.map_err(|_| NO_RESPONSE.to_string())? {
            if body.len() + chunk.len() > MAX_BYTES {
                return Err(TOO_BIG.to_string());
            }
            body.extend_from_slice(&chunk);
        }
        return Ok((body, kind));
    }
    Err(TOO_MANY_REDIRECTS.into())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Os mesmos casos que o Python lê de tests/fixtures/endereco_casos.json.
    #[test]
    fn casos_batem_com_o_python() {
        let casos: Vec<serde_json::Value> =
            serde_json::from_str(include_str!("../../tests/fixtures/endereco_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            let url = caso["url"].as_str().unwrap();
            match caso.get("erro") {
                Some(erro) => assert_eq!(check_literal(url).unwrap_err(), erro.as_str().unwrap(), "{nome}"),
                None => assert_eq!(check_literal(url).unwrap(), url, "{nome}"),
            }
        }
    }

    #[test]
    fn rede_do_docker_e_metadados_sao_recusados_por_ip() {
        assert!(!allowed("172.31.255.1".parse().unwrap()));
        assert!(allowed("172.32.0.1".parse().unwrap()));
        assert!(!allowed("::ffff:169.254.169.254".parse().unwrap()));
        assert!(!allowed("fe80::1".parse().unwrap()));
    }
}
