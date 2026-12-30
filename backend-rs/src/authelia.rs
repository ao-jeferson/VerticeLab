#![allow(dead_code)] // ligado ao aplicar a configuração no servidor (passo seguinte)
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
access_control:\n  default_policy: 'deny'\n  rules:\n    - domain: {wildcard}\n      policy: 'one_factor'\n",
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
}

