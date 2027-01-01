//! GET /api/setup/status do Python, montado a partir de dados já lidos. Pendente: a rota ainda não está no
//! roteador. Liberar só depois da prova de paridade no CI. A ponta a ponta do endereço público (boot_id
//! compartilhado) ainda não foi provada.

use serde_json::{json, Map, Value};
use std::collections::HashMap;

/// Chave da marca de instalação no infra/.env (igual a INSTALLED_AT_KEY do Python).
pub const CHAVE_INSTALADO: &str = "VERTICELAB_INSTALLED_AT";

/// Dados já lidos pela rota: o banco (ou o erro dele), a marca de instalação e a sessão de quem pede.
pub struct Entrada<'a> {
    pub installed_at: Option<String>,
    pub config: Result<&'a HashMap<String, String>, String>,
    pub precisa_conta: bool,
    pub boot_id: &'a str,
    /// (usuário, é administrador) da sessão válida, se houver.
    pub sessao: Option<(&'a str, bool)>,
}

/// `_setup_status()` do Python: banco, conclusão e etapas. Base da resposta do status e das etapas do assistente.
pub fn base(installed_at: Option<String>, config: Result<&HashMap<String, String>, &String>) -> Map<String, Value> {
    let concluido = installed_at.is_some();
    let mut out = Map::new();
    match config {
        Err(erro) => {
            let motivo = if erro.contains("password authentication failed") { "password" } else { "unavailable" };
            out.insert("db_ok".into(), json!(false));
            out.insert("db_error".into(), json!(motivo));
            out.insert("complete".into(), json!(concluido));
            out.insert("installed_at".into(), json!(installed_at));
            out.insert("steps".into(), json!({}));
        }
        Ok(cfg) => {
            let get = |k: &str| cfg.get(k).map(String::as_str).unwrap_or("");
            out.insert("db_ok".into(), json!(true));
            out.insert("complete".into(), json!(concluido));
            out.insert("installed_at".into(), json!(installed_at));
            out.insert(
                "steps".into(),
                json!({
                    "domain": !get("exposure").is_empty() || !get("domain").is_empty(),
                    "repo": !get("repo_url").is_empty(),
                    "github_token": !get("github_token").is_empty(),
                }),
            );
        }
    }
    out
}

pub fn resposta(e: Entrada) -> Value {
    let concluido = e.installed_at.is_some();
    let mut out = base(e.installed_at.clone(), e.config.as_ref().map(|c| *c));
    out.insert("needs_account".into(), json!(e.precisa_conta));
    out.insert("boot_id".into(), json!(e.boot_id));
    out.insert("authenticated".into(), json!(e.sessao.is_some()));
    if let (Some((usuario, admin)), Ok(cfg)) = (e.sessao, e.config.as_ref()) {
        if admin && !concluido {
            let get = |k: &str| cfg.get(k).cloned().unwrap_or_default();
            out.insert(
                "saved".into(),
                json!({
                    "domain": get("domain"),
                    "exposure": get("exposure"),
                    "acme_email": get("acme_email"),
                    "repo_url": get("repo_url"),
                    "branch": get("branch"),
                    "git_user_email": get("git_user_email"),
                    "username": usuario,
                    "tunnel_token": !get("cloudflare_tunnel_token").is_empty(),
                }),
            );
        }
    }
    Value::Object(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cfg() -> HashMap<String, String> {
        [("exposure", "direct"), ("domain", "ex.com"), ("repo_url", "r"), ("cloudflare_tunnel_token", "t")]
            .iter()
            .map(|(k, v)| (k.to_string(), v.to_string()))
            .collect()
    }

    #[test]
    fn sem_sessao_nao_mostra_saved() {
        let c = cfg();
        let v = resposta(Entrada { installed_at: None, config: Ok(&c), precisa_conta: true, boot_id: "b", sessao: None });
        assert_eq!(v["authenticated"], json!(false));
        assert!(v.get("saved").is_none());
        assert_eq!(v["steps"]["domain"], json!(true));
        assert_eq!(v["steps"]["github_token"], json!(false));
    }

    #[test]
    fn admin_com_setup_pendente_ve_saved_sem_valor_do_token() {
        let c = cfg();
        let v = resposta(Entrada { installed_at: None, config: Ok(&c), precisa_conta: false, boot_id: "b", sessao: Some(("admin", true)) });
        assert_eq!(v["saved"]["tunnel_token"], json!(true));
        assert_eq!(v["saved"]["username"], json!("admin"));
        assert!(!v.to_string().contains("\"t\""));
    }

    #[test]
    fn concluido_nao_mostra_saved() {
        let c = cfg();
        let v = resposta(Entrada { installed_at: Some("2026".into()), config: Ok(&c), precisa_conta: false, boot_id: "b", sessao: Some(("admin", true)) });
        assert_eq!(v["complete"], json!(true));
        assert!(v.get("saved").is_none());
    }

    #[test]
    fn banco_fora_do_ar_marca_erro_e_steps_vazios() {
        let v = resposta(Entrada { installed_at: None, config: Err("password authentication failed".into()), precisa_conta: false, boot_id: "b", sessao: None });
        assert_eq!(v["db_ok"], json!(false));
        assert_eq!(v["db_error"], json!("password"));
        assert_eq!(v["steps"], json!({}));
    }
}
