//! Busca de um endereço que a pessoa digitou (feed, calendário), feita pelo servidor.
//! Igual a app/feeds.py: só o servidor fala com o site, 8 s, 3 redirecionamentos, 1 MB.

use std::time::Duration;

pub const MAX_BYTES: usize = 1_000_000;
pub const NO_RESPONSE: &str = "O site do feed não respondeu. Confira o endereço e a internet do servidor.";
pub const TOO_BIG: &str = "O feed é grande demais (mais de 1 MB).";

/// Devolve (corpo, tipo de conteúdo). Erros são mensagens para a pessoa.
pub async fn fetch(url: &str) -> Result<(Vec<u8>, String), String> {
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(8))
        .redirect(reqwest::redirect::Policy::limited(3))
        .build()
        .map_err(|_| NO_RESPONSE.to_string())?;
    let mut resp = client
        .get(url)
        .header(
            reqwest::header::ACCEPT,
            "application/rss+xml, application/atom+xml, application/feed+json, */*;q=0.1",
        )
        .send()
        .await
        .and_then(|r| r.error_for_status())
        .map_err(|_| NO_RESPONSE.to_string())?;
    let kind = resp
        .headers()
        .get(reqwest::header::CONTENT_TYPE)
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
    Ok((body, kind))
}
