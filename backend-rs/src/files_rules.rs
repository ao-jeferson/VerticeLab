//! Regras de caminho de Arquivos do servidor, em Rust. Espelha app/host_files.py:
//! clean(), is_protected(), protected_name() e allowed(). Ainda não há rota ligada:
//! a leitura (GET /api/files*) só entra quando houver paridade HTTP provada.
//!
//! Nada aqui abre arquivo. Como no Python, as regras valem sobre o texto do caminho,
//! e a leitura real só segue links simbólicos se o agente auxiliar os recusar.

#![allow(dead_code)]

pub const PROTECTED_DIRS: &[&str] = &["/srv/backups", "/srv/stacks/komodo", "/srv/stacks/kopia", "/opt/containerd"];
pub const PROTECTED_NAMES: &[&str] = &[
    ".env", "htpasswd", ".env.*", "*.env", ".git", ".git-credentials", ".ssh", ".gnupg", ".docker", ".netrc",
    "id_rsa*", "id_ed25519*", "id_ecdsa*", "*.pem", "*.key", "*.p12", "*.pfx", "acme.json",
];
pub const ALLOWED_NAMES: &[&str] = &[".env.example", ".env.sample", ".env.template"];
pub const BASES: &[&str] = &["/srv", "/opt", "/mnt", "/media"];

#[derive(Debug, PartialEq, Eq)]
pub enum RuleError {
    BadPath,
    Outside,
    Protected,
}

/// Normaliza um caminho absoluto. Recusa "..", controle e caminho longo, como clean().
pub fn clean(path: &str) -> Result<String, RuleError> {
    let parts: Vec<&str> = path.split('/').collect();
    if !path.starts_with('/')
        || parts.contains(&"..")
        || path.chars().count() > 4000
        || path.chars().any(|c| (c as u32) < 32 || c as u32 == 127)
    {
        return Err(RuleError::BadPath);
    }
    let kept: Vec<&str> = parts.into_iter().filter(|p| !p.is_empty() && *p != ".").collect();
    Ok(format!("/{}", kept.join("/")))
}

/// Compara componentes inteiros, como PurePosixPath.is_relative_to.
fn is_within(path: &str, dir: &str) -> bool {
    path == dir || path.starts_with(&format!("{}/", dir.trim_end_matches('/')))
}

/// Casamento de padrão com * (como fnmatch), sem diferenciar maiúsculas.
fn wildcard(name: &str, pattern: &str) -> bool {
    fn go(n: &[char], p: &[char]) -> bool {
        match (p.first(), n.first()) {
            (None, None) => true,
            (Some('*'), _) => go(n, &p[1..]) || (!n.is_empty() && go(&n[1..], p)),
            (Some(pc), Some(nc)) if pc == nc => go(&n[1..], &p[1..]),
            _ => false,
        }
    }
    let n: Vec<char> = name.to_lowercase().chars().collect();
    let p: Vec<char> = pattern.to_lowercase().chars().collect();
    go(&n, &p)
}

pub fn protected_name(name: &str) -> bool {
    let lower = name.to_lowercase();
    !ALLOWED_NAMES.contains(&lower.as_str()) && PROTECTED_NAMES.iter().any(|p| wildcard(name, p))
}

pub fn is_protected(path: &str, extra_dirs: &[String]) -> bool {
    PROTECTED_DIRS.iter().any(|d| is_within(path, d))
        || extra_dirs.iter().any(|d| is_within(path, d))
        || path.split('/').any(protected_name)
}

/// Conferido contra as pastas liberadas. Com `inside`, a própria pasta liberada não serve.
pub fn allowed(path: &str, roots: &[String], extra_dirs: &[String], inside: bool) -> Result<String, RuleError> {
    let target = clean(path)?;
    let ok = roots.iter().any(|r| is_within(&target, r) && !(inside && target == *r));
    if !ok {
        return Err(RuleError::Outside);
    }
    if is_protected(&target, extra_dirs) {
        return Err(RuleError::Protected);
    }
    Ok(target)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn roots() -> Vec<String> {
        vec!["/srv/stacks".into()]
    }

    #[test]
    fn clean_normaliza_barras_e_pontos() {
        assert_eq!(clean("/srv//stacks/./app/").unwrap(), "/srv/stacks/app");
        assert_eq!(clean("/").unwrap(), "/");
    }

    #[test]
    fn clean_recusa_relativo_travessia_e_controle() {
        assert_eq!(clean("srv/stacks"), Err(RuleError::BadPath));
        assert_eq!(clean("/srv/stacks/../etc"), Err(RuleError::BadPath));
        assert_eq!(clean("/srv/a\nb"), Err(RuleError::BadPath));
        assert_eq!(clean(&format!("/{}", "a".repeat(4000))), Err(RuleError::BadPath));
    }

    #[test]
    fn allowed_so_dentro_da_raiz_liberada() {
        assert_eq!(allowed("/srv/stacks/app/x.yml", &roots(), &[], false).unwrap(), "/srv/stacks/app/x.yml");
        assert_eq!(allowed("/srv/stacks", &roots(), &[], false).unwrap(), "/srv/stacks");
        assert_eq!(allowed("/srv/stacks", &roots(), &[], true), Err(RuleError::Outside));
        assert_eq!(allowed("/srv/stacksx/a", &roots(), &[], false), Err(RuleError::Outside));
        assert_eq!(allowed("/etc/passwd", &roots(), &[], false), Err(RuleError::Outside));
    }

    #[test]
    fn travessia_nao_escapa_da_raiz() {
        assert_eq!(allowed("/srv/stacks/../../etc/shadow", &roots(), &[], false), Err(RuleError::BadPath));
    }

    #[test]
    fn segredos_e_dados_da_plataforma_bloqueados() {
        assert_eq!(allowed("/srv/stacks/app/.env", &roots(), &[], false), Err(RuleError::Protected));
        assert_eq!(allowed("/srv/stacks/app/.ENV", &roots(), &[], false), Err(RuleError::Protected));
        assert_eq!(allowed("/srv/stacks/app/.env.prod", &roots(), &[], false), Err(RuleError::Protected));
        assert_eq!(allowed("/srv/stacks/app/.env.example", &roots(), &[], false).is_ok(), true);
        assert_eq!(allowed("/srv/stacks/app/id_ed25519_old", &roots(), &[], false), Err(RuleError::Protected));
        assert_eq!(allowed("/srv/stacks/komodo/data.db", &roots(), &[], false), Err(RuleError::Protected));
        assert_eq!(allowed("/srv/stacks/a/.git/config", &roots(), &[], false), Err(RuleError::Protected));
    }

    #[test]
    fn pasta_de_instalacao_extra_protegida() {
        let extra = vec!["/srv/stacks/verticelab".to_string()];
        assert_eq!(allowed("/srv/stacks/verticelab/main.py", &roots(), &extra, false), Err(RuleError::Protected));
    }
}
