//! Leitura só-leitura de /srv/stacks (configuração dos apps), com proteção de caminho.
//! Regras: nome de pasta simples; nada de `..` nem caminho absoluto vindo de fora;
//! link simbólico que aponte para fora da raiz é recusado; erro nunca mostra o caminho
//! nem o conteúdo. Não há escrita aqui: o mount do compose também é `:ro`.

use std::fs;
use std::path::{Component, Path, PathBuf};

/// Raiz padrão dentro do container (montada `:ro` pelo compose).
pub const RAIZ_STACKS: &str = "/srv/stacks";
/// Tamanho máximo de um arquivo lido daqui (256 KiB).
const LIMITE_ARQUIVO: u64 = 256 * 1024;

/// Nome de app ou pasta: letras, dígitos, `-`, `_` e `.`; não começa com `.` e não passa de 64 caracteres.
pub fn nome_seguro(nome: &str) -> bool {
    !nome.is_empty()
        && nome.len() <= 64
        && !nome.starts_with('.')
        && nome
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_' || c == '.')
}

/// Resolve um caminho relativo dentro da raiz. Recusa absoluto, `..`, nomes fora do padrão
/// e qualquer destino (após seguir links) que saia da raiz.
pub fn resolve_dentro(raiz: &Path, rel: &str) -> Result<PathBuf, String> {
    let rel_path = Path::new(rel);
    let limpo = !rel.is_empty()
        && !rel_path.is_absolute()
        && rel_path.components().all(|c| match c {
            Component::Normal(n) => n.to_str().map(nome_seguro).unwrap_or(false),
            _ => false,
        });
    if !limpo {
        return Err("caminho recusado".into());
    }
    let raiz_real = fs::canonicalize(raiz).map_err(|_| "raiz indisponível".to_string())?;
    let alvo = fs::canonicalize(raiz_real.join(rel_path)).map_err(|_| "não encontrado".to_string())?;
    if !alvo.starts_with(&raiz_real) {
        return Err("caminho recusado".into());
    }
    Ok(alvo)
}

/// Pastas diretas de apps em `raiz`, em ordem alfabética. Entradas com nome fora do padrão
/// ou que apontem para fora da raiz são ignoradas em silêncio.
pub fn lista_apps(raiz: &Path) -> Result<Vec<String>, String> {
    let raiz_real = fs::canonicalize(raiz).map_err(|_| "raiz indisponível".to_string())?;
    let entradas = fs::read_dir(&raiz_real).map_err(|_| "não foi possível listar".to_string())?;
    let mut apps: Vec<String> = entradas
        .filter_map(|e| e.ok())
        .filter_map(|e| {
            let nome = e.file_name().to_str()?.to_string();
            if !nome_seguro(&nome) {
                return None;
            }
            let alvo = fs::canonicalize(e.path()).ok()?;
            (alvo.is_dir() && alvo.starts_with(&raiz_real)).then_some(nome)
        })
        .collect();
    apps.sort();
    Ok(apps)
}

/// Lê um arquivo de configuração dentro da raiz, com limite de tamanho.
pub fn le_arquivo(raiz: &Path, rel: &str) -> Result<String, String> {
    let caminho = resolve_dentro(raiz, rel)?;
    let meta = fs::metadata(&caminho).map_err(|_| "não encontrado".to_string())?;
    if !meta.is_file() {
        return Err("não é arquivo".into());
    }
    if meta.len() > LIMITE_ARQUIVO {
        return Err("arquivo grande demais".into());
    }
    fs::read_to_string(&caminho).map_err(|_| "não foi possível ler".to_string())
}

#[cfg(test)]
mod testes {
    use super::*;
    use std::os::unix::fs as unix_fs;

    fn tmp(nome: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("vl-stacks-{}-{}", nome, std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn nomes() {
        assert!(nome_seguro("kopia"));
        assert!(nome_seguro("app-1_x.v2"));
        assert!(!nome_seguro(".."));
        assert!(!nome_seguro(".oculto"));
        assert!(!nome_seguro("a/b"));
        assert!(!nome_seguro(""));
    }

    #[test]
    fn recusa_escape() {
        let raiz = tmp("escape");
        fs::create_dir_all(raiz.join("app")).unwrap();
        fs::write(raiz.join("app/compose.yml"), "ok").unwrap();
        assert!(resolve_dentro(&raiz, "../etc").is_err());
        assert!(resolve_dentro(&raiz, "/etc/passwd").is_err());
        assert!(resolve_dentro(&raiz, "app/../app").is_err());
        assert!(resolve_dentro(&raiz, "app/compose.yml").is_ok());
        assert_eq!(le_arquivo(&raiz, "app/compose.yml").unwrap(), "ok");
    }

    #[test]
    fn recusa_link_para_fora() {
        let raiz = tmp("link");
        let fora = tmp("fora");
        fs::write(fora.join("segredo.env"), "TOKEN=x").unwrap();
        unix_fs::symlink(&fora, raiz.join("evil")).unwrap();
        unix_fs::symlink(fora.join("segredo.env"), raiz.join("arq")).unwrap();
        assert!(resolve_dentro(&raiz, "evil").is_err());
        assert!(le_arquivo(&raiz, "arq").is_err());
        assert!(!lista_apps(&raiz).unwrap().contains(&"evil".to_string()));
    }

    #[test]
    fn lista_so_apps_validos() {
        let raiz = tmp("lista");
        fs::create_dir_all(raiz.join("zeta")).unwrap();
        fs::create_dir_all(raiz.join("alfa")).unwrap();
        fs::create_dir_all(raiz.join(".lixo")).unwrap();
        fs::write(raiz.join("arquivo.txt"), "x").unwrap();
        assert_eq!(lista_apps(&raiz).unwrap(), vec!["alfa", "zeta"]);
    }
}
