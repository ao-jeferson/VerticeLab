//! Conexão com provedores de IA que falam a API compatível com OpenAI (LM Studio, Ollama, OpenAI, Gemini...).
//! Primeiro corte: só a configuração e a checagem de conexão. Desligado por padrão, sem rota no painel ainda.
//! Não guarda a chave em log nem na resposta. Ver docs/ia-primeiro-corte.md.

use std::collections::HashMap;

#[derive(Debug, Clone, PartialEq)]
pub struct AiConfig {
    pub enabled: bool,
    /// "openai" (padrão: API compatível com OpenAI) ou "claude" (API nativa da Anthropic).
    pub provider: String,
    pub base_url: String,
    pub api_key: String,
    pub model: String,
}

/// Versão da API nativa da Anthropic, enviada em todo pedido (exigida pela API).
pub const CLAUDE_API_VERSION: &str = "2026-10-21";

impl AiConfig {
    /// Lê AI_ENABLED, AI_BASE_URL, AI_API_KEY e AI_MODEL. Sem AI_ENABLED=1, fica desligada.
    pub fn from_map(vars: &HashMap<String, String>) -> Self {
        let get = |k: &str| vars.get(k).map(|v| v.trim().to_string()).unwrap_or_default();
        let provider = match get("AI_PROVIDER").as_str() {
            "claude" => "claude".to_string(),
            _ => "openai".to_string(),
        };
        Self {
            enabled: get("AI_ENABLED") == "1",
            provider,
            base_url: get("AI_BASE_URL"),
            api_key: get("AI_API_KEY"),
            model: get("AI_MODEL"),
        }
    }

    pub fn from_env() -> Self {
        let vars: HashMap<String, String> = std::env::vars().collect();
        Self::from_map(&vars)
    }
}

/// Endereço de um recurso da API, com a URL base sem barra no fim. Só aceita http e https.
pub fn endpoint(base_url: &str, resource: &str) -> Result<String, String> {
    let base = base_url.trim().trim_end_matches('/');
    if !(base.starts_with("http://") || base.starts_with("https://")) {
        return Err("a URL do provedor precisa começar com http:// ou https://".into());
    }
    Ok(format!("{base}/{}", resource.trim_start_matches('/')))
}

/// Checa a conexão listando os modelos. Não envia dados do painel. Erros são mensagens para o usuário.
pub async fn check(http: &reqwest::Client, cfg: &AiConfig) -> Result<usize, String> {
    if !cfg.enabled {
        return Err("a IA está desligada".into());
    }
    if cfg.model.is_empty() {
        return Err("escolha um modelo antes de testar a conexão".into());
    }
    let url = endpoint(&cfg.base_url, "models")?;
    let mut req = http.get(url).timeout(std::time::Duration::from_secs(10));
    if !cfg.api_key.is_empty() {
        req = req.bearer_auth(&cfg.api_key);
    }
    if cfg.provider == "claude" {
        req = req.header("anthropic-version", CLAUDE_API_VERSION);
    }
    let resp = req.send().await.map_err(|_| "não deu para falar com o provedor".to_string())?;
    if !resp.status().is_success() {
        return Err(format!("o provedor respondeu {}", resp.status().as_u16()));
    }
    let body: serde_json::Value = resp.json().await.map_err(|_| "resposta do provedor fora do formato esperado".to_string())?;
    Ok(body.get("data").and_then(|d| d.as_array()).map(|a| a.len()).unwrap_or(0))
}

/// Corpo do pedido de mensagem na API nativa da Anthropic. Sem temperature, top_p nem top_k (a versão atual rejeita).
pub fn claude_message_body(model: &str, max_tokens: u32, prompt: &str) -> serde_json::Value {
    serde_json::json!({
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{ "role": "user", "content": prompt }],
    })
}

/// Texto da resposta da API nativa: junta os blocos de tipo "text". Erro se não houver texto.
pub fn claude_text(body: &serde_json::Value) -> Result<String, String> {
    let blocks = body.get("content").and_then(|c| c.as_array()).ok_or("resposta do provedor fora do formato esperado")?;
    let text: String = blocks
        .iter()
        .filter(|b| b.get("type").and_then(|t| t.as_str()) == Some("text"))
        .filter_map(|b| b.get("text").and_then(|t| t.as_str()))
        .collect();
    if text.is_empty() {
        return Err("o provedor não devolveu texto".into());
    }
    Ok(text)
}

/// Situação da conexão para a tela. Nunca devolve a chave: só diz se ela existe.
pub fn status_json(cfg: &AiConfig) -> serde_json::Value {
    serde_json::json!({
        "enabled": cfg.enabled,
        "provider": cfg.provider,
        "base_url": cfg.base_url,
        "model": cfg.model,
        "has_key": !cfg.api_key.is_empty(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn vars(pairs: &[(&str, &str)]) -> HashMap<String, String> {
        pairs.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect()
    }

    #[test]
    fn desligada_por_padrao() {
        assert!(!AiConfig::from_map(&vars(&[("AI_BASE_URL", "http://x/v1")])).enabled);
        assert!(!AiConfig::from_map(&vars(&[("AI_ENABLED", "0")])).enabled);
        assert!(AiConfig::from_map(&vars(&[("AI_ENABLED", "1")])).enabled);
    }

    #[test]
    fn monta_o_endereco_sem_barra_dupla() {
        assert_eq!(endpoint("http://x/v1/", "/models").unwrap(), "http://x/v1/models");
        assert_eq!(endpoint("https://api.exemplo.com/v1", "models").unwrap(), "https://api.exemplo.com/v1/models");
    }

    #[test]
    fn recusa_outro_esquema() {
        assert!(endpoint("file:///etc/passwd", "models").is_err());
        assert!(endpoint("ftp://x", "models").is_err());
    }

    #[test]
    fn provedor_padrao_e_openai_e_claude_e_opcional() {
        assert_eq!(AiConfig::from_map(&vars(&[])).provider, "openai");
        assert_eq!(AiConfig::from_map(&vars(&[("AI_PROVIDER", "claude")])).provider, "claude");
        assert_eq!(AiConfig::from_map(&vars(&[("AI_PROVIDER", "outro")])).provider, "openai");
    }

    #[test]
    fn corpo_claude_sem_parametros_removidos() {
        let body = claude_message_body("modelo-x", 256, "oi");
        assert_eq!(body["model"], "modelo-x");
        assert_eq!(body["max_tokens"], 256);
        assert_eq!(body["messages"][0]["role"], "user");
        assert_eq!(body["messages"][0]["content"], "oi");
        assert!(body.get("temperature").is_none() && body.get("top_p").is_none() && body.get("top_k").is_none());
    }

    #[test]
    fn le_so_os_blocos_de_texto() {
        let body = serde_json::json!({"content": [
            {"type": "thinking", "thinking": "segredo interno"},
            {"type": "text", "text": "Olá "},
            {"type": "text", "text": "mundo"}
        ]});
        assert_eq!(claude_text(&body).unwrap(), "Olá mundo");
    }

    #[test]
    fn resposta_sem_texto_e_erro() {
        assert!(claude_text(&serde_json::json!({"content": []})).is_err());
        assert!(claude_text(&serde_json::json!({})).is_err());
    }

    #[test]
    fn status_nunca_mostra_a_chave() {
        let cfg = AiConfig { enabled: true, provider: "openai".into(), base_url: "http://x/v1".into(), api_key: "segredo-123".into(), model: "m".into() };
        let texto = status_json(&cfg).to_string();
        assert!(!texto.contains("segredo-123"));
        assert!(texto.contains("\"has_key\":true"));
    }

    #[tokio::test]
    async fn desligada_nao_chama_nada() {
        let cfg = AiConfig { enabled: false, provider: "openai".into(), base_url: "http://127.0.0.1:9".into(), api_key: "k".into(), model: "m".into() };
        let http = reqwest::Client::new();
        assert_eq!(check(&http, &cfg).await.unwrap_err(), "a IA está desligada");
    }

    #[tokio::test]
    async fn sem_modelo_nao_testa() {
        let cfg = AiConfig { enabled: true, provider: "openai".into(), base_url: "http://127.0.0.1:9/v1".into(), api_key: String::new(), model: String::new() };
        let http = reqwest::Client::new();
        assert!(check(&http, &cfg).await.unwrap_err().contains("modelo"));
    }
}
