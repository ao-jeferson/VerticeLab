//! Leitura de uma chave simples da tabela setup_config (Postgres), igual a setupdb.get_config() do Python.
//! Só leitura. Usada para `exposure`: o Python compara com "direct" e escolhe o roteador.

use std::time::Duration;
use tokio_postgres::NoTls;

/// Valor salvo para a chave, ou None quando não há linha. Erro só quando o banco não responde.
pub async fn valor(chave: &str) -> Result<Option<String>, String> {
    let url = std::env::var("VERTICELAB_DATABASE_URL").unwrap_or_default();
    if url.is_empty() {
        return Err("Banco de configuração indisponível.".into());
    }
    let (client, connection) = tokio::time::timeout(Duration::from_secs(5), tokio_postgres::connect(&url, NoTls))
        .await
        .map_err(|_| "Banco de configuração indisponível.".to_string())?
        .map_err(|_| "Banco de configuração indisponível.".to_string())?;
    tokio::spawn(async move {
        let _ = connection.await;
    });
    let rows = client
        .query("SELECT value FROM setup_config WHERE key = $1", &[&chave])
        .await
        .map_err(|_| "Banco de configuração indisponível.".to_string())?;
    Ok(rows.first().map(|r| r.get::<_, String>(0)))
}

/// Mesma regra de `cfg.get("exposure") == "direct"` no Python: só o texto exato conta.
pub fn direta(exposure: Option<&str>) -> bool {
    exposure == Some("direct")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn so_direct_exato_e_direta() {
        assert!(direta(Some("direct")));
        assert!(!direta(Some("local")));
        assert!(!direta(Some(" direct")));
        assert!(!direta(None));
    }
}
