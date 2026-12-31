//! Leitura de credencial salva em Chaves e credenciais (Postgres, tabela
//! setup_config, chave `cred:<nome>`), igual a app/credentials.py reveal().
//! Só leitura: quem grava continua sendo o Python. O valor nunca vai para log.

use std::time::Duration;
use tokio_postgres::NoTls;

/// Valor de uma chave da configuração (setup_config), igual a setup_store.get_config.
/// None quando a chave não existe. Erro só quando o banco não responde. [R3]
pub async fn config_value(key: &str) -> Result<Option<String>, String> {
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
        .query("SELECT value FROM setup_config WHERE key = $1", &[&key])
        .await
        .map_err(|_| "Banco de configuração indisponível.".to_string())?;
    Ok(rows.first().map(|r| r.get::<_, String>(0)))
}

/// Valor salvo, sem espaços nas pontas. Vazio quando não há credencial com
/// esse nome. Erro só quando o banco não responde.
pub async fn reveal(name: &str) -> Result<String, String> {
    let url = std::env::var("VERTICELAB_DATABASE_URL").unwrap_or_default();
    if url.is_empty() {
        return Err("Não foi possível ler as credenciais agora.".into());
    }
    let (client, connection) = tokio::time::timeout(Duration::from_secs(5), tokio_postgres::connect(&url, NoTls))
        .await
        .map_err(|_| "Não foi possível ler as credenciais agora.".to_string())?
        .map_err(|_| "Não foi possível ler as credenciais agora.".to_string())?;
    tokio::spawn(async move {
        let _ = connection.await;
    });
    let rows = client
        .query("SELECT value FROM setup_config WHERE key = $1", &[&format!("cred:{name}")])
        .await
        .map_err(|_| "Não foi possível ler as credenciais agora.".to_string())?;
    Ok(rows.first().map(|r| r.get::<_, String>(0)).unwrap_or_default().trim().to_string())
}
