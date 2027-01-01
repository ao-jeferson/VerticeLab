//! GET /api/setup/public-address do Python: endereço do painel no domínio e se ele já abre.
//! "Abre" = o próprio endereço responde com o mesmo boot_id deste processo (ou com o login do Cloudflare Access).
//! Cache de 5 segundos por endereço, como no Python.

use serde_json::{json, Value};
use std::sync::Mutex;
use std::time::{Duration, Instant};

static CACHE: Mutex<Option<(String, Instant, Value)>> = Mutex::new(None);
const TTL: Duration = Duration::from_secs(5);

/// Endereço do painel no domínio, sem barra final.
pub fn url_do_painel(dominio: &str) -> String {
    format!("https://vertice.{dominio}")
}

/// Compara o boot_id da resposta com o deste processo. Redirecionamento só conta como aberto se for o login do Cloudflare Access.
pub fn resposta_abre(status: u16, location_host: Option<&str>, corpo: Option<&Value>, boot: &str) -> bool {
    if (300..400).contains(&status) {
        return location_host.is_some_and(|h| h.ends_with(".cloudflareaccess.com"));
    }
    status == 200 && corpo.and_then(|c| c["boot_id"].as_str()) == Some(boot)
}

async fn abre(url: &str, boot: &str) -> bool {
    let cliente = match reqwest::Client::builder()
        .timeout(Duration::from_secs(6))
        .redirect(reqwest::redirect::Policy::none())
        .build()
    {
        Ok(c) => c,
        Err(_) => return false,
    };
    let Ok(r) = cliente.get(format!("{url}/api/setup/status")).send().await else {
        return false;
    };
    let status = r.status().as_u16();
    let host = r
        .headers()
        .get(reqwest::header::LOCATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| reqwest::Url::parse(v).ok())
        .and_then(|u| u.host_str().map(String::from));
    let corpo: Option<Value> = if status == 200 { r.json().await.ok() } else { None };
    resposta_abre(status, host.as_deref(), corpo.as_ref(), boot)
}

/// Resposta completa. `dominio` e `instalado` vêm da leitura do infra/.env; sem um dos dois, não há endereço.
pub async fn endereco_publico(dominio: &str, instalado: bool, boot: &str) -> Value {
    if dominio.is_empty() || !instalado {
        return json!({"url": "", "open": false});
    }
    let url = url_do_painel(dominio);
    if let Some((chave, quando, valor)) = CACHE.lock().unwrap().as_ref() {
        if chave == &url && quando.elapsed() < TTL {
            return valor.clone();
        }
    }
    let valor = json!({"url": url, "open": abre(&url, boot).await});
    *CACHE.lock().unwrap() = Some((url, Instant::now(), valor.clone()));
    valor
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn so_abre_com_o_mesmo_boot() {
        let ok = json!({"boot_id": "abc"});
        assert!(resposta_abre(200, None, Some(&ok), "abc"));
        assert!(!resposta_abre(200, None, Some(&json!({"boot_id": "outro"})), "abc"));
        assert!(!resposta_abre(500, None, None, "abc"));
    }

    #[test]
    fn redirecionamento_so_vale_para_o_cloudflare_access() {
        assert!(resposta_abre(302, Some("time.cloudflareaccess.com"), None, "abc"));
        assert!(!resposta_abre(302, Some("outro.com"), None, "abc"));
    }

    #[test]
    fn sem_dominio_ou_sem_instalacao_nao_tem_endereco() {
        let r = futures_lite_block(endereco_publico("", true, "b"));
        assert_eq!(r, json!({"url": "", "open": false}));
        let r = futures_lite_block(endereco_publico("ex.com", false, "b"));
        assert_eq!(r, json!({"url": "", "open": false}));
    }

    fn futures_lite_block<F: std::future::Future>(f: F) -> F::Output {
        tokio::runtime::Builder::new_current_thread().build().unwrap().block_on(f)
    }
}
