//! Leitura de credencial salva em Chaves e credenciais (Postgres, tabela
//! setup_config, chave `cred:<nome>`), igual a app/credentials.py reveal().
//! Só leitura: quem grava continua sendo o Python. O valor nunca vai para log.

use serde_json::{json, Value};
use std::collections::{BTreeSet, HashMap};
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

/// Credenciais embutidas, na ordem do Python (app/credentials.py BUILTIN): nome, rótulo e dica.
const EMBUTIDAS: [(&str, &str, &str); 3] = [
    (
        "github_token",
        "Token do GitHub",
        "Acesso ao repositório de apps e à GitOps. Também vai para o infra/.env.",
    ),
    (
        "ia_openai",
        "Chave da IA (provedor compatível com OpenAI)",
        "Usada pelo assistente de IA, desligado por padrão. Não é mostrada depois de salva.",
    ),
    (
        "ia_claude",
        "Chave da IA (Anthropic Claude)",
        "Usada pelo assistente de IA, desligado por padrão. Não é mostrada depois de salva.",
    ),
];

/// Nunca saem pela API, nem depois de confirmar a senha (app/credentials.py NEVER_REVEAL).
const NUNCA_MOSTRADAS: [&str; 2] = ["ia_openai", "ia_claude"];

fn embutida(name: &str) -> bool {
    EMBUTIDAS.iter().any(|(n, _, _)| *n == name)
}

fn meta_de(cfg: &HashMap<String, String>, name: &str) -> serde_json::Map<String, Value> {
    cfg.get(&format!("credmeta:{name}"))
        .and_then(|texto| serde_json::from_str::<Value>(texto).ok())
        .and_then(|valor| match valor {
            Value::Object(mapa) => Some(mapa),
            _ => None,
        })
        .unwrap_or_default()
}

/// Lista de nomes, rótulos e situação, igual a app/credentials.py list_items(). Nunca tem valor.
/// Recebe as linhas de setup_config já lidas do banco.
pub fn monta_itens(cfg: &HashMap<String, String>) -> Vec<Value> {
    let mut itens = Vec::new();
    for (name, label, hint) in EMBUTIDAS {
        itens.push(item(cfg, name, label, hint, false));
    }
    let personalizadas: BTreeSet<&str> = cfg
        .keys()
        .filter_map(|k| k.strip_prefix("credmeta:"))
        .filter(|n| !embutida(n))
        .collect();
    for name in personalizadas {
        let meta = meta_de(cfg, name);
        let label = meta
            .get("label")
            .and_then(Value::as_str)
            .filter(|l| !l.is_empty())
            .unwrap_or(name)
            .to_string();
        itens.push(item(cfg, name, &label, "", true));
    }
    itens
}

fn item(cfg: &HashMap<String, String>, name: &str, label: &str, hint: &str, custom: bool) -> Value {
    let meta = meta_de(cfg, name);
    let chave_valor = if embutida(name) { name.to_string() } else { format!("cred:{name}") };
    let tem_valor = cfg.get(&chave_valor).is_some_and(|v| !v.trim().is_empty());
    json!({
        "name": name,
        "label": label,
        "hint": hint,
        "custom": custom,
        "has_value": tem_valor,
        "reveal_allowed": !NUNCA_MOSTRADAS.contains(&name),
        "updated_at": meta.get("updated_at").and_then(Value::as_str).unwrap_or(""),
        "updated_by": meta.get("updated_by").and_then(Value::as_str).unwrap_or(""),
    })
}

/// Lê todas as linhas de setup_config, como o Python faz em get_config().
pub async fn ler_config() -> Result<HashMap<String, String>, String> {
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
    let linhas = client
        .query("SELECT key, value FROM setup_config", &[])
        .await
        .map_err(|_| "Banco de configuração indisponível.".to_string())?;
    Ok(linhas.iter().map(|r| (r.get::<_, String>(0), r.get::<_, String>(1))).collect())
}

#[cfg(test)]
mod testes {
    use super::*;

    fn cfg(pares: &[(&str, &str)]) -> HashMap<String, String> {
        pares.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect()
    }

    #[test]
    fn lista_embutidas_primeiro_e_sem_valor() {
        let c = cfg(&[("github_token", " segredo-falso-1 "), ("cred:teste_x", "segredo-falso-2"), ("credmeta:teste_x", r#"{"label":"Teste X","updated_at":"2026-12-31T10:00:00+0000","updated_by":"admin"}"#)]);
        let itens = monta_itens(&c);
        assert_eq!(itens[0]["name"], "github_token");
        assert_eq!(itens[0]["has_value"], true);
        assert_eq!(itens[1]["reveal_allowed"], false);
        assert_eq!(itens[3]["name"], "teste_x");
        assert_eq!(itens[3]["label"], "Teste X");
        assert_eq!(itens[3]["custom"], true);
        assert!(!serde_json::to_string(&itens).unwrap().contains("segredo-falso"));
    }

    #[test]
    fn meta_invalida_vira_padrao_e_valor_vazio_nao_conta() {
        let c = cfg(&[("credmeta:ruim", "{nao-json"), ("cred:ruim", "   ")]);
        let itens = monta_itens(&c);
        let ruim = itens.iter().find(|i| i["name"] == "ruim").unwrap();
        assert_eq!(ruim["label"], "ruim");
        assert_eq!(ruim["has_value"], false);
        assert_eq!(ruim["updated_at"], "");
    }
}
