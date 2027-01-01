//! Configuração do Authelia gerada pelo VerticeLab: configuration.yml e o arquivo de usuários.
//! Só monta o texto. Gravar no servidor e aplicar fica para o passo seguinte, com diff antes.

use base64::{engine::general_purpose::STANDARD_NO_PAD as B64_RAW, Engine};
use rand::{rngs::OsRng, RngCore};

/// Um usuário que entra pelo Authelia. `hash` é o go-crypt gravado em auth::authelia_scrypt_hash.
pub struct AutheliaUser {
    pub username: String,
    pub display_name: String,
    pub hash: String,
    pub is_admin: bool,
}

/// Segredos que o Authelia exige. Gerados uma vez e guardados junto da configuração.
pub struct AutheliaSecrets {
    pub session: String,
    pub jwt: String,
    pub storage_key: String,
}

impl AutheliaSecrets {
    pub fn generate() -> Self {
        Self { session: random_secret(), jwt: random_secret(), storage_key: random_secret() }
    }
}

fn random_secret() -> String {
    let mut buf = [0u8; 48];
    OsRng.fill_bytes(&mut buf);
    B64_RAW.encode(buf)
}

/// Aspas simples e escape de aspas, para valores do YAML.
fn q(value: &str) -> String {
    format!("'{}'", value.replace('\'', "''"))
}

/// configuration.yml para o domínio do VerticeLab. O Authelia fica em `auth.<domínio>`.
pub fn configuration_yaml(domain: &str, secrets: &AutheliaSecrets) -> String {
    let auth_url = format!("https://auth.{domain}");
    format!(
        "# Gerado pelo VerticeLab. Não edite: a próxima aplicação sobrescreve.\n\
server:\n  address: 'tcp://:9091/'\n\
log:\n  level: 'info'\n\
identity_validation:\n  reset_password:\n    jwt_secret: {jwt}\n\
session:\n  secret: {session}\n  cookies:\n    - name: 'authelia_session'\n      domain: {domain_q}\n      authelia_url: {auth_url_q}\n\
storage:\n  encryption_key: {storage}\n  local:\n    path: '/etc/authelia/db.sqlite3'\n\
notifier:\n  filesystem:\n    filename: '/etc/authelia/notification.txt'\n\
authentication_backend:\n  file:\n    path: '/etc/authelia/users_database.yml'\n\
access_control:\n  default_policy: 'deny'\n  rules:\n    - domain: {wildcard}\n      policy: 'one_factor'\n    - domain: {domain_q}\n      policy: 'one_factor'\n",
        jwt = q(&secrets.jwt),
        session = q(&secrets.session),
        storage = q(&secrets.storage_key),
        domain_q = q(domain),
        auth_url_q = q(&auth_url),
        wildcard = q(&format!("*.{domain}")),
    )
}

/// users_database.yml: uma entrada por usuário, com o hash no formato do Authelia.
pub fn users_yaml(users: &[AutheliaUser]) -> String {
    let mut out = String::from("# Gerado pelo VerticeLab. Não edite: a próxima aplicação sobrescreve.\nusers:\n");
    for u in users {
        let groups = if u.is_admin { "[admins]" } else { "[]" };
        out.push_str(&format!(
            "  {name}:\n    disabled: false\n    displayname: {display}\n    password: {hash}\n    groups: {groups}\n",
            name = q(&u.username),
            display = q(&u.display_name),
            hash = q(&u.hash),
        ));
    }
    out
}

/// Lê `CHAVE=valor` de um .env. Linhas em branco e comentários são ignorados.
pub fn parse_env(text: &str) -> std::collections::HashMap<String, String> {
    text.lines()
        .filter_map(|l| {
            let l = l.trim();
            if l.is_empty() || l.starts_with('#') {
                return None;
            }
            let (k, v) = l.split_once('=')?;
            Some((k.trim().to_string(), v.trim().trim_matches('"').to_string()))
        })
        .collect()
}

/// Troca ou acrescenta chaves num .env, sem mexer no resto do texto.
pub fn merge_env(text: &str, updates: &[(String, String)]) -> String {
    let mut seen = std::collections::HashSet::new();
    let mut out: Vec<String> = text
        .lines()
        .map(|line| {
            let key = line.split_once('=').map(|(k, _)| k.trim().to_string());
            match key.and_then(|k| updates.iter().find(|(u, _)| *u == k).map(|(u, v)| (u.clone(), v.clone()))) {
                Some((k, v)) => {
                    seen.insert(k.clone());
                    format!("{k}={v}")
                }
                None => line.to_string(),
            }
        })
        .collect();
    for (k, v) in updates {
        if !seen.contains(k) {
            out.push(format!("{k}={v}"));
        }
    }
    let mut joined = out.join("\n");
    joined.push('\n');
    joined
}

/// Diferença simples por linha: o que sai (-) e o que entra (+). Para mostrar antes de gravar.
pub fn line_diff(old: &str, new: &str) -> String {
    let old_set: std::collections::HashSet<&str> = old.lines().collect();
    let new_set: std::collections::HashSet<&str> = new.lines().collect();
    let mut out = String::new();
    for l in old.lines().filter(|l| !new_set.contains(l)) {
        out.push_str(&format!("- {l}\n"));
    }
    for l in new.lines().filter(|l| !old_set.contains(l)) {
        out.push_str(&format!("+ {l}\n"));
    }
    out
}

/// Tudo o que a aplicação do Authelia mudaria. `shown` só tem texto sem segredos, para mostrar.
pub struct Plan {
    pub domain: String,
    pub files: Vec<(String, String, String)>, // (caminho, atual, novo) com os segredos mascarados
    pub env_updates: Vec<(String, String)>,    // o que entra no infra/.env (inclui segredos novos)
    pub panel_middlewares: String,
    pub real_configuration: String,            // para gravar, com os segredos de verdade
    pub real_users: String,
    pub sso_on: bool,                          // VERTICELAB_SSO=1 já está no infra/.env
}

const MASK: &str = "<segredo>";

fn mask(text: &str, secrets: &[&str]) -> String {
    let masked = secrets.iter().filter(|s| !s.is_empty()).fold(text.to_string(), |acc, s| acc.replace(s, MASK));
    // Hash de senha também não vai para a tela: o diff mostra que a linha muda, não o valor.
    masked
        .lines()
        .map(|line| match line.find("$scrypt$") {
            Some(at) => format!("{}{}", &line[..at], MASK),
            None => line.to_string(),
        })
        .collect::<Vec<_>>()
        .join("\n")
        + if masked.ends_with('\n') { "\n" } else { "" }
}

/// Diretório do Authelia aceito para gravar: absoluto, sem `..`, sem ser a raiz.
/// Os nomes dos arquivos são fixos, então quem controla o diretório não escolhe outro arquivo.
pub fn validate_authelia_dir(raw: &str) -> Result<std::path::PathBuf, String> {
    let path = std::path::Path::new(raw.trim());
    let parts: Vec<_> = path.components().collect();
    if !path.is_absolute()
        || parts.iter().any(|c| matches!(c, std::path::Component::ParentDir))
        || parts.len() < 3
    {
        return Err("Diretório do Authelia inválido: use um caminho absoluto, sem '..'. Nada foi alterado.".into());
    }
    Ok(path.to_path_buf())
}

fn write_private(path: &std::path::Path, text: &str) -> Result<(), String> {
    if std::fs::symlink_metadata(path).map(|m| m.file_type().is_symlink()).unwrap_or(false) {
        return Err(format!("{} é um link simbólico: recusado por segurança. Nada foi alterado.", path.display()));
    }
    let tmp = path.with_extension("tmp");
    std::fs::write(&tmp, text).map_err(|e| e.to_string())?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o600));
    }
    std::fs::rename(&tmp, path).map_err(|e| e.to_string())
}

/// Grava só configuration.yml e users_database.yml dentro do diretório do Authelia
/// e os segredos que faltam no infra/.env. Recusa symlink no caminho ou nos arquivos.
pub fn apply_plan(dir: &str, infra: &str, plan: &Plan) -> Result<(), String> {
    let target = validate_authelia_dir(dir)?;
    if infra.is_empty() {
        return Err("VERTICELAB_HOST_INFRA ausente: não há infra/.env para gravar. Nada foi alterado.".into());
    }
    let infra_dir = validate_authelia_dir(infra)?;
    std::fs::create_dir_all(&target).map_err(|e| format!("Não consegui criar {}: {e}", target.display()))?;
    // Symlink de diretório configurado pela pessoa (ex.: /srv em outro disco) é
    // legítimo; o que se recusa é arquivo symlink, em write_private, e '..' acima.
    write_private(&target.join("configuration.yml"), &plan.real_configuration)?;
    write_private(&target.join("users_database.yml"), &plan.real_users)?;
    let env_path = infra_dir.join(".env");
    if std::fs::symlink_metadata(&env_path).map(|m| m.file_type().is_symlink()).unwrap_or(false) {
        return Err("infra/.env é um link simbólico: recusado por segurança.".into());
    }
    let env_text = std::fs::read_to_string(&env_path).unwrap_or_default();
    write_private(&env_path, &merge_env(&env_text, &plan.env_updates))
}

/// Monta o plano sem gravar nada. `env_text` é o infra/.env atual; `old_*` são os arquivos atuais.
pub fn build_plan(
    authelia_dir: &str,
    env_text: &str,
    old_configuration: &str,
    old_users: &str,
    users: &[(String, String, bool)],
) -> Option<Plan> {
    let env = parse_env(env_text);
    let domain = env.get("DOMAIN").cloned().unwrap_or_default();
    if domain.is_empty() || domain == "seudominio.com" {
        return None; // sem domínio real o Authelia não protege nada: nada muda
    }
    let mut env_updates: Vec<(String, String)> = vec![];
    let mut secret_of = |key: &str| -> String {
        match env.get(key).filter(|v| !v.is_empty()) {
            Some(v) => v.clone(),
            None => {
                let mut buf = [0u8; 48];
                OsRng.fill_bytes(&mut buf);
                let v = B64_RAW.encode(buf);
                env_updates.push((key.to_string(), v.clone()));
                v
            }
        }
    };
    let secrets = AutheliaSecrets {
        session: secret_of("AUTHELIA_SESSION_SECRET"),
        jwt: secret_of("AUTHELIA_JWT_SECRET"),
        storage_key: secret_of("AUTHELIA_STORAGE_KEY"),
    };
    // Segredo que o Traefik põe no pedido ao painel (vl-proxy): nasce aqui se faltar,
    // para o passo de ligar o SSO não travar depois. Só no infra/.env, nunca na tela.
    let _ = secret_of("VERTICELAB_PROXY_SECRET");
    let real_configuration = configuration_yaml(&domain, &secrets);
    let real_users = users_yaml(
        &users
            .iter()
            .map(|(name, hash, admin)| AutheliaUser {
                username: name.clone(),
                display_name: name.clone(),
                hash: hash.clone(),
                is_admin: *admin,
            })
            .collect::<Vec<_>>(),
    );
    let known = [secrets.session.as_str(), secrets.jwt.as_str(), secrets.storage_key.as_str()];
    let cfg_path = format!("{authelia_dir}/configuration.yml");
    let users_path = format!("{authelia_dir}/users_database.yml");
    let files = vec![
        (cfg_path, mask(old_configuration, &known), mask(&real_configuration, &known)),
        (users_path, mask(old_users, &known), mask(&real_users, &known)),
    ];
    // PANEL_MIDDLEWARES fica vazio aqui: só vai para authelia@docker depois que o Authelia
    // estiver no ar, senão o painel pelo domínio cai junto com o router.
    Some(Plan {
        domain,
        files,
        panel_middlewares: String::new(),
        env_updates,
        real_configuration,
        real_users,
        sso_on: env.get("VERTICELAB_SSO").map(String::as_str) == Some("1"),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn segredos() -> AutheliaSecrets {
        AutheliaSecrets { session: "s".into(), jwt: "j".into(), storage_key: "k".into() }
    }

    #[test]
    fn configuracao_tem_as_chaves_obrigatorias_e_o_dominio() {
        let y = configuration_yaml("exemplo.com.br", &segredos());
        for chave in ["jwt_secret:", "secret:", "encryption_key:", "filename:", "path:", "default_policy:"] {
            assert!(y.contains(chave), "falta {chave}");
        }
        assert!(y.contains("domain: 'exemplo.com.br'"));
        assert!(y.contains("authelia_url: 'https://auth.exemplo.com.br'"));
        assert!(y.contains("domain: '*.exemplo.com.br'"));
    }

    #[test]
    fn aspas_simples_nao_quebram_o_yaml() {
        assert_eq!(q("a'b"), "'a''b'");
    }

    #[test]
    fn usuarios_levam_o_hash_e_o_grupo_de_admin() {
        let users = vec![
            AutheliaUser { username: "jef".into(), display_name: "Jef".into(), hash: "$scrypt$ln=14,r=8,p=1$a$b".into(), is_admin: true },
            AutheliaUser { username: "ana".into(), display_name: "Ana".into(), hash: "$scrypt$x".into(), is_admin: false },
        ];
        let y = users_yaml(&users);
        assert!(y.contains("'jef':"));
        assert!(y.contains("password: '$scrypt$ln=14,r=8,p=1$a$b'"));
        assert!(y.contains("groups: [admins]"));
        assert!(y.contains("groups: []"));
    }

    #[test]
    fn segredos_novos_sao_diferentes_e_longos() {
        let a = AutheliaSecrets::generate();
        let b = AutheliaSecrets::generate();
        assert_ne!(a.session, b.session);
        assert!(a.storage_key.len() > 20);
    }

    #[test]
    fn merge_env_troca_e_acrescenta() {
        let novo = merge_env("A=1\nB=2\n", &[("B".into(), "9".into()), ("C".into(), "3".into())]);
        assert_eq!(novo, "A=1\nB=9\nC=3\n");
    }

    #[test]
    fn parse_env_le_chaves() {
        let m = parse_env("# c\nDOMAIN=exemplo.com.br\nX=\"y\"\n");
        assert_eq!(m.get("DOMAIN").map(String::as_str), Some("exemplo.com.br"));
        assert_eq!(m.get("X").map(String::as_str), Some("y"));
    }

    #[test]
    fn plano_mascara_hash_e_segredo_e_gera_o_segredo_do_proxy() {
        let users = vec![("jef".to_string(), "$scrypt$ln=14,r=8,p=1$c2FsdA$aGFzaA".to_string(), true)];
        let plan = build_plan("/srv/stacks/authelia/authelia", "DOMAIN=exemplo.com.br\n", "", "", &users).unwrap();
        let shown = plan.files.iter().map(|(_, old, new)| format!("{old}{new}")).collect::<String>();
        assert!(!shown.contains("$scrypt$"), "hash vazou no diff: {shown}");
        assert!(shown.contains(MASK));
        assert!(plan.env_updates.iter().any(|(k, _)| k == "VERTICELAB_PROXY_SECRET"));
        assert!(!plan.sso_on);
        assert!(build_plan("/srv/stacks/authelia/authelia", "DOMAIN=seudominio.com\n", "", "", &users).is_none());
    }

    #[test]
    fn caminho_do_apply_recusa_traversal_e_relativo() {
        for bad in ["", "relativo/authelia", "/srv/../etc/authelia", "/", "/authelia"] {
            assert!(validate_authelia_dir(bad).is_err(), "aceitou {bad}");
        }
        assert!(validate_authelia_dir("/srv/stacks/authelia/authelia").is_ok());
    }

    #[test]
    fn apply_grava_so_dentro_do_diretorio_do_authelia() {
        let base = std::env::temp_dir().join(format!("vl-authelia-{}", std::process::id()));
        let dir = base.join("authelia/authelia");
        let infra = base.join("infra");
        std::fs::create_dir_all(&infra).unwrap();
        std::fs::write(infra.join(".env"), "DOMAIN=exemplo.com.br\n").unwrap();
        let users = vec![("jef".to_string(), "$scrypt$x".to_string(), true)];
        let plan = build_plan(dir.to_str().unwrap(), "DOMAIN=exemplo.com.br\n", "", "", &users).unwrap();
        apply_plan(dir.to_str().unwrap(), infra.to_str().unwrap(), &plan).unwrap();
        assert!(dir.join("configuration.yml").is_file());
        assert!(dir.join("users_database.yml").is_file());
        let env = std::fs::read_to_string(infra.join(".env")).unwrap();
        assert!(env.contains("VERTICELAB_PROXY_SECRET="));
        assert!(!base.join("configuration.yml").exists());
        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn line_diff_mostra_so_o_que_muda() {
        let d = line_diff("a\nb\n", "a\nc\n");
        assert!(d.contains("- b") && d.contains("+ c") && !d.contains("- a"));
    }
}
