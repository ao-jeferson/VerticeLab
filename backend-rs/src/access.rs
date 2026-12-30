//! Quem pode chamar cada rota da API. Porta de app/access.py.
//!
//! Regra: administrador pode tudo; usuário comum, só o que está em `user_routes`.
//! As regras vêm de app/access_rules.json, o mesmo arquivo que o Python lê, para as duas
//! versões não divergirem enquanto convivem. O caminho é o da requisição (`uri`), nunca o Host.

use serde::Deserialize;
use std::collections::HashMap;
use std::sync::OnceLock;

const RULES_JSON: &str = include_str!("../../app/access_rules.json");

#[derive(Deserialize)]
struct Rules {
    public_paths: Vec<String>,
    password_change_paths: Vec<String>,
    user_routes: HashMap<String, Vec<String>>,
}

pub struct Access {
    public: Vec<String>,
    password_change: Vec<String>,
    user_routes: HashMap<String, Vec<String>>,
}

fn load() -> &'static Access {
    static ACCESS: OnceLock<Access> = OnceLock::new();
    ACCESS.get_or_init(|| {
        let r: Rules = serde_json::from_str(RULES_JSON).expect("app/access_rules.json inválido");
        Access { public: r.public_paths, password_change: r.password_change_paths, user_routes: r.user_routes }
    })
}

/// Rotas sem login.
pub fn is_public(path: &str) -> bool {
    load().public.iter().any(|p| p == path)
}

/// Rotas que um usuário com senha pendente de troca pode chamar.
pub fn is_password_change_path(path: &str) -> bool {
    load().password_change.iter().any(|p| p == path)
}

/// Um padrão com `{}` casa exatamente um segmento não vazio (como `[^/]+` no Python).
fn segment_pattern_matches(pattern: &str, path: &str) -> bool {
    let p: Vec<&str> = pattern.split('/').collect();
    let s: Vec<&str> = path.split('/').collect();
    p.len() == s.len()
        && p.iter().zip(s.iter()).all(|(pp, ss)| if *pp == "{}" { !ss.is_empty() } else { pp == ss })
}

/// Usuário comum pode chamar este método e caminho?
pub fn user_allowed(method: &str, path: &str) -> bool {
    load()
        .user_routes
        .get(method)
        .map(|patterns| patterns.iter().any(|p| segment_pattern_matches(p, path)))
        .unwrap_or(false)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rotas_publicas_e_troca_de_senha_vem_do_arquivo() {
        assert!(is_public("/api/health"));
        assert!(is_public("/api/setup/status"));
        assert!(!is_public("/api/apps"));
        assert!(is_password_change_path("/api/setup/status"));
        assert!(!is_password_change_path("/api/apps"));
    }

    #[test]
    fn usuario_comum_so_o_que_esta_na_lista() {
        assert!(user_allowed("GET", "/api/apps"));
        assert!(user_allowed("GET", "/api/widgets/abc123/weather"));
        assert!(user_allowed("PUT", "/api/widgets/abc123/place"));
        assert!(user_allowed("DELETE", "/api/widgets/abc123"));
        // Fechado por padrão: loja, arquivos e usuários são só de administrador.
        assert!(!user_allowed("GET", "/api/users"));
        assert!(!user_allowed("POST", "/api/apps"));
        assert!(!user_allowed("GET", "/api/terminal"));
    }

    #[test]
    fn segmento_vazio_nao_casa_com_coringa() {
        assert!(!user_allowed("GET", "/api/widgets//weather"));
        assert!(!user_allowed("GET", "/api/widgets/abc/weather/extra"));
    }
}

#[cfg(test)]
mod parity {
    use super::*;
    use serde_json::Value;

    /// Mesmo conjunto que tests/test_access.py confere no Python: a decisão tem que bater.
    #[test]
    fn decisoes_batem_com_o_python() {
        let raw: Value = serde_json::from_str(include_str!("../../tests/fixtures/access_cases.json")).unwrap();
        let cases = raw["cases"].as_array().unwrap();
        assert!(cases.len() > 200, "fixture pequeno demais");
        for c in cases {
            let (m, p) = (c["method"].as_str().unwrap(), c["path"].as_str().unwrap());
            let expected = c["user_allowed"].as_bool().unwrap();
            assert_eq!(user_allowed(m, p), expected, "{m} {p}");
        }
    }
}
