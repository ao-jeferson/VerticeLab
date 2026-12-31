//! Leitura do clone do Git de apps (o repositório GitOps), só leitura, como o Python lê em REPO_DIR.
//! O caminho vem de VERTICELAB_CLONE_APPS. Este módulo não clona nem atualiza o repositório.

use std::path::{Path, PathBuf};

/// Caminho do clone: VERTICELAB_CLONE_APPS, ou /tmp/verticelab-gitops (o mesmo padrão do Python).
pub fn caminho() -> PathBuf {
    std::env::var("VERTICELAB_CLONE_APPS")
        .ok()
        .filter(|v| !v.trim().is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/tmp/verticelab-gitops"))
}

/// O clone está sincronizado quando tem a pasta .git (igual ao Python).
pub fn pronto(dir: &Path) -> bool {
    dir.join(".git").exists()
}

/// Conteúdo do docker-compose.yml de um app no clone, ou None se faltar.
pub fn compose_do_app(dir: &Path, app: &str, apps_dir: &str) -> Option<String> {
    std::fs::read_to_string(dir.join(apps_dir).join(app).join("docker-compose.yml")).ok()
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn caminho_padrao_e_o_do_python() {
        std::env::remove_var("VERTICELAB_CLONE_APPS");
        assert_eq!(caminho(), PathBuf::from("/tmp/verticelab-gitops"));
    }

    #[test]
    fn le_compose_so_com_clone_pronto() {
        let dir = std::env::temp_dir().join(format!("vl-clone-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        assert!(!pronto(&dir));
        std::fs::create_dir_all(dir.join(".git")).unwrap();
        std::fs::create_dir_all(dir.join("apps/meuapp")).unwrap();
        std::fs::write(dir.join("apps/meuapp/docker-compose.yml"), "services: {}\n").unwrap();
        assert!(pronto(&dir));
        assert_eq!(compose_do_app(&dir, "meuapp", "apps").as_deref(), Some("services: {}\n"));
        assert_eq!(compose_do_app(&dir, "outro", "apps"), None);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
