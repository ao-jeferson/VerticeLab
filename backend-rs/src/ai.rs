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

/// Tira do texto o que não deve sair do servidor: senhas e chaves depois de palavras como "senha" ou "token",
/// tokens longos, endereços IP, links e nomes de domínio público. Devolve o texto limpo e quantos trechos saíram.
pub fn scrub(text: &str) -> (String, usize) {
    const KEYS: [&str; 7] = ["senha", "password", "passwd", "token", "secret", "chave", "api_key"];
    const TLDS: [&str; 8] = [".com", ".com.br", ".br", ".net", ".org", ".io", ".dev", ".app"];
    let mut removed = 0usize;
    let mut out_lines = Vec::new();
    for line in text.lines() {
        let lower = line.to_lowercase();
        // Valor depois de "palavra:" ou "palavra=": tudo que vem depois na linha sai.
        let cut = KEYS.iter().filter_map(|k| {
            lower.find(k).and_then(|i| {
                let after = &line[i + k.len()..];
                let trimmed = after.trim_start_matches(|c: char| c.is_alphanumeric() || c == '_' || c == '-');
                let sep = trimmed.trim_start();
                if sep.starts_with(':') || sep.starts_with('=') {
                    let at = line.len() - sep.len() + 1;
                    Some(at)
                } else {
                    None
                }
            })
        }).min();
        let base = match cut {
            Some(at) => {
                removed += 1;
                format!("{}[removido]", &line[..at.min(line.len())])
            }
            None => line.to_string(),
        };
        let words: Vec<String> = base
            .split(' ')
            .map(|w| {
                let core = w.trim_matches(|c: char| c == ',' || c == '.' || c == ';' || c == ')' || c == '(');
                let lc = core.to_lowercase();
                let is_ip = {
                    let parts: Vec<&str> = core.split('.').collect();
                    parts.len() == 4 && parts.iter().all(|p| !p.is_empty() && p.len() <= 3 && p.chars().all(|c| c.is_ascii_digit()))
                };
                let is_url = lc.starts_with("http://") || lc.starts_with("https://");
                let is_host = !is_url && TLDS.iter().any(|t| lc.ends_with(t)) && !core.contains('/');
                let is_token = core.len() >= 24 && core.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_');
                if is_ip || is_url || is_host || is_token {
                    removed += 1;
                    w.replace(core, "[removido]")
                } else {
                    w.to_string()
                }
            })
            .collect();
        out_lines.push(words.join(" "));
    }
    (out_lines.join("\n"), removed)
}

/// Texto da resposta do chat compatível com OpenAI.
pub fn openai_text(body: &serde_json::Value) -> Result<String, String> {
    body.get("choices")
        .and_then(|c| c.get(0))
        .and_then(|c| c.get("message"))
        .and_then(|m| m.get("content"))
        .and_then(|t| t.as_str())
        .filter(|t| !t.trim().is_empty())
        .map(|t| t.to_string())
        .ok_or_else(|| "o provedor não devolveu texto".to_string())
}

/// Pede uma explicação ao provedor. Só recebe o texto que já passou por `scrub`: quem chama confere.
pub async fn explain(http: &reqwest::Client, cfg: &AiConfig, prompt: &str) -> Result<String, String> {
    if !cfg.enabled {
        return Err("a IA está desligada".into());
    }
    if cfg.model.is_empty() {
        return Err("escolha um modelo antes de pedir uma explicação".into());
    }
    if prompt.chars().count() > MAX_PROMPT_CHARS {
        return Err("o texto é grande demais para enviar; escolha um trecho menor".into());
    }
    let (url, body) = if cfg.provider == "claude" {
        (
            endpoint(&cfg.base_url, "messages")?,
            claude_message_body(&cfg.model, 600, prompt),
        )
    } else {
        (
            endpoint(&cfg.base_url, "chat/completions")?,
            serde_json::json!({"model": cfg.model, "max_tokens": 600,
                "messages": [{"role": "user", "content": prompt}]}),
        )
    };
    let mut req = http.post(url).timeout(std::time::Duration::from_secs(60)).json(&body);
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
    let json: serde_json::Value = resp.json().await.map_err(|_| "resposta do provedor fora do formato esperado".to_string())?;
    if cfg.provider == "claude" { claude_text(&json) } else { openai_text(&json) }
}

/// Limite do texto enviado ao provedor.
pub const MAX_PROMPT_CHARS: usize = 8000;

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

    #[test]
    fn tira_senha_token_ip_link_e_dominio() {
        let (limpo, n) = scrub("Senha: abc123\nlogin no 192.168.0.10 pelo https://exemplo.com.br/x\nsite www.hadestech.com.br caiu\ntoken=ABCDEFGHIJKLMNOPQRSTUVWX1234");
        assert!(!limpo.contains("abc123"));
        assert!(!limpo.contains("192.168.0.10"));
        assert!(!limpo.contains("exemplo.com.br"));
        assert!(!limpo.contains("hadestech"));
        assert!(!limpo.contains("ABCDEFGHIJKLMNOPQRSTUVWX1234"));
        assert!(n >= 4);
    }

    #[test]
    fn mantem_o_que_nao_e_segredo() {
        let (limpo, n) = scrub("O contêiner reiniciou 3 vezes em 10 minutos. Disco em 71%.");
        assert_eq!(limpo, "O contêiner reiniciou 3 vezes em 10 minutos. Disco em 71%.");
        assert_eq!(n, 0);
    }

    #[test]
    fn le_texto_da_resposta_openai() {
        let body = serde_json::json!({"choices": [{"message": {"content": "Explicação"}}]});
        assert_eq!(openai_text(&body).unwrap(), "Explicação");
        assert!(openai_text(&serde_json::json!({"choices": []})).is_err());
    }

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
