//! Lê todas as linhas de setup_config (Postgres), igual a setup_store.get_config(). Só leitura.
//! Usa VERTICELAB_DATABASE_URL. Erro genérico: nunca mostra a URL nem valores.

use std::collections::HashMap;
use std::time::Duration;
use tokio_postgres::NoTls;

pub async fn todas() -> Result<HashMap<String, String>, String> {
    const ERRO: &str = "Não foi possível ler a configuração agora.";
    let url = std::env::var("VERTICELAB_DATABASE_URL").unwrap_or_default();
    if url.is_empty() {
        return Err(ERRO.into());
    }
    let (client, conexao) = tokio::time::timeout(Duration::from_secs(5), tokio_postgres::connect(&url, NoTls))
        .await
        .map_err(|_| ERRO.to_string())?
        .map_err(|_| ERRO.to_string())?;
    tokio::spawn(async move {
        let _ = conexao.await;
    });
    let linhas = client
        .query("SELECT key, value FROM setup_config", &[])
        .await
        .map_err(|_| ERRO.to_string())?;
    Ok(linhas.iter().map(|r| (r.get::<_, String>(0), r.get::<_, String>(1))).collect())
}
