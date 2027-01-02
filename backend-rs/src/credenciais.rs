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
    let chave = if embutida(name) { name.to_string() } else { format!("cred:{name}") };
    let rows = client
        .query("SELECT value FROM setup_config WHERE key = $1", &[&chave])
        .await
        .map_err(|_| "Não foi possível ler as credenciais agora.".to_string())?;
    Ok(rows.first().map(|r| r.get::<_, String>(0)).unwrap_or_default().trim().to_string())
}

/// Reveal com validação de nome e verificação de NUNCA_MOSTRADAS, igual a app/credentials.py.
pub async fn revela_com_validacao(name: &str) -> Result<String, Falha> {
    verifica_nome(name)?;
    if NUNCA_MOSTRADAS.contains(&name) {
        return Err(Falha(
            axum::http::StatusCode::BAD_REQUEST,
            "Esta chave não é mostrada depois de salva. Troque o valor se precisar.".into(),
        ));
    }
    reveal(name).await.map_err(|_| {
        Falha(
            axum::http::StatusCode::SERVICE_UNAVAILABLE,
            "Não foi possível ler as credenciais agora.".into(),
        )
    })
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

    #[tokio::test]
    async fn reveal_recusa_chave_da_ia_e_nome_invalido_sem_banco() {
        for nome in ["ia_openai", "ia_claude"] {
            let Falha(status, motivo) = revela_com_validacao(nome).await.unwrap_err();
            assert_eq!(status, axum::http::StatusCode::BAD_REQUEST);
            assert_eq!(motivo, "Esta chave não é mostrada depois de salva. Troque o valor se precisar.");
        }
        let Falha(status, _) = revela_com_validacao("INVALIDO").await.unwrap_err();
        assert_eq!(status, axum::http::StatusCode::BAD_REQUEST);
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

/// Falha de uma escrita: status HTTP e mensagem que vai para o painel. Nunca carrega o valor.
#[derive(Debug)]
pub struct Falha(pub axum::http::StatusCode, pub String);

const LABEL_MAX: usize = 80;
const VALOR_MAX: usize = 4096;

/// Mesmo padrão de app/credentials.py: ^[a-z][a-z0-9_]{2,40}$, para credenciais criadas pelo painel.
fn nome_valido(name: &str) -> bool {
    let b = name.as_bytes();
    (3..=41).contains(&b.len())
        && b[0].is_ascii_lowercase()
        && b.iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'_')
}

/// Nome aceito: embutida, ou nome novo no padrão. Igual a check_name() do Python.
pub fn verifica_nome(name: &str) -> Result<(), Falha> {
    if embutida(name) || nome_valido(name) {
        return Ok(());
    }
    Err(Falha(
        axum::http::StatusCode::BAD_REQUEST,
        "Nome inválido: use letras minúsculas, números e _ (3 a 41 caracteres).".into(),
    ))
}

/// Valida rótulo e valor, igual a validate() do Python. Devolve o valor sem espaços nas pontas.
pub fn valida(name: &str, value: &str, label: &str) -> Result<String, Falha> {
    verifica_nome(name)?;
    if label.chars().count() > LABEL_MAX {
        return Err(Falha(
            axum::http::StatusCode::BAD_REQUEST,
            format!("Rótulo com mais de {LABEL_MAX} caracteres."),
        ));
    }
    let limpo = value.trim();
    if limpo.chars().count() > VALOR_MAX || limpo.contains('\n') || limpo.contains('\r') {
        return Err(Falha(
            axum::http::StatusCode::BAD_REQUEST,
            "Valor inválido: uma linha só, até 4096 caracteres.".into(),
        ));
    }
    Ok(limpo.to_string())
}

/// Conexão curta com o banco de configuração, como as leituras acima.
async fn conecta() -> Result<tokio_postgres::Client, String> {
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
    Ok(client)
}

/// Grava (Some) ou apaga (None) uma chave de setup_config, igual a setup_store.set_config/delete_key.
async fn escreve_chave(client: &tokio_postgres::Client, chave: &str, valor: Option<&str>) -> Result<(), Falha> {
    let resultado = match valor {
        Some(v) => client
            .execute(
                "INSERT INTO setup_config (key, value) VALUES ($1, $2) \
                 ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
                &[&chave, &v],
            )
            .await,
        None => client.execute("DELETE FROM setup_config WHERE key = $1", &[&chave]).await,
    };
    resultado
        .map(|_| ())
        .map_err(|_| Falha(axum::http::StatusCode::SERVICE_UNAVAILABLE, "Banco de configuração indisponível.".into()))
}

/// Grava ou troca o valor; valor vazio apaga o valor e mantém a credencial na lista.
/// Para `github_token`, também escreve GITHUB_TOKEN no infra/.env (como o Python). Nunca loga o valor.
pub async fn gravar(name: &str, value: &str, label: &str, actor: &str) -> Result<Value, Falha> {
    let valor = valida(name, value, label)?;
    let cfg = ler_config().await.map_err(|m| Falha(axum::http::StatusCode::SERVICE_UNAVAILABLE, m))?;
    let mut meta = meta_de(&cfg, name);
    if !embutida(name) {
        let novo = label.trim();
        let rotulo = if novo.is_empty() {
            meta.get("label").and_then(Value::as_str).filter(|l| !l.is_empty()).unwrap_or(name).to_string()
        } else {
            novo.to_string()
        };
        meta.insert("label".into(), Value::String(rotulo));
    }
    let agora = chrono::Local::now().format("%Y-%m-%dT%H:%M:%S%z").to_string();
    meta.insert("updated_at".into(), Value::String(agora.clone()));
    meta.insert("updated_by".into(), Value::String(actor.to_string()));
    let client = conecta().await.map_err(|m| Falha(axum::http::StatusCode::SERVICE_UNAVAILABLE, m))?;
    let texto_meta = serde_json::to_string(&Value::Object(meta)).unwrap_or_else(|_| "{}".into());
    escreve_chave(&client, &format!("credmeta:{name}"), Some(&texto_meta)).await?;
    let chave_valor = if embutida(name) { name.to_string() } else { format!("cred:{name}") };
    if valor.is_empty() {
        escreve_chave(&client, &chave_valor, None).await?;
    } else {
        escreve_chave(&client, &chave_valor, Some(&valor)).await?;
    }
    if name == "github_token" {
        crate::infra_env::grava_chaves(&[("GITHUB_TOKEN", valor.as_str())]).map_err(|_| {
            Falha(
                axum::http::StatusCode::INTERNAL_SERVER_ERROR,
                "Não foi possível gravar o infra/.env.".into(),
            )
        })?;
    }
    Ok(json!({
        "name": name,
        "has_value": !valor.is_empty(),
        "updated_by": actor,
        "updated_at": agora,
    }))
}

/// Apaga uma credencial criada pelo painel. As embutidas só se limpam, não somem.
pub async fn apagar(name: &str) -> Result<(), Falha> {
    if embutida(name) {
        return Err(Falha(
            axum::http::StatusCode::BAD_REQUEST,
            "Credencial embutida: só é possível limpar o valor.".into(),
        ));
    }
    verifica_nome(name)?;
    let client = conecta().await.map_err(|m| Falha(axum::http::StatusCode::SERVICE_UNAVAILABLE, m))?;
    escreve_chave(&client, &format!("cred:{name}"), None).await?;
    escreve_chave(&client, &format!("credmeta:{name}"), None).await?;
    Ok(())
}

#[cfg(test)]
mod testes_escrita {
    use super::*;

    #[test]
    fn nome_segue_o_padrao_do_python() {
        assert!(nome_valido("teste_ok"));
        assert!(nome_valido("abc"));
        assert!(!nome_valido("ab"));
        assert!(!nome_valido("1abc"));
        assert!(!nome_valido("Abc"));
        assert!(!nome_valido(&"a".repeat(42)));
    }

    #[test]
    fn valida_rejeita_rotulo_grande_e_valor_com_quebra() {
        assert!(valida("github_token", "  v  ", "").is_ok());
        assert_eq!(valida("github_token", "  v  ", "").unwrap(), "v");
        assert!(valida("teste_ok", "v", &"x".repeat(81)).is_err());
        assert!(valida("teste_ok", "linha\num", "").is_err());
        assert!(valida("teste_ok", &"v".repeat(4097), "").is_err());
    }
}
