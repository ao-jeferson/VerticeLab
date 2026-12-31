//! Leitura do clone do Git de apps (o repositório GitOps), só leitura, como o Python lê em REPO_DIR.
//! O caminho vem de VERTICELAB_CLONE_APPS. Este módulo não clona nem atualiza o repositório.

/// Pasta do repositório GitOps com um diretório por app. Igual a APPS_DIR do Python (produção): "App", com maiúscula.
pub const APPS_DIR: &str = "App";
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

/// Conteúdo do compose do app no commit HEAD do clone (git show HEAD:...), ou None se faltar.
/// Usa o Git, não o arquivo da árvore de trabalho: o Python grava no clone antes do commit.
pub fn compose_do_head(dir: &Path, app: &str, apps_dir: &str) -> Option<String> {
    let caminho = format!("{apps_dir}/{app}/docker-compose.yml");
    let saida = std::process::Command::new("git")
        .arg("-C")
        .arg(dir)
        .arg("show")
        .arg(format!("HEAD:{caminho}"))
        .output()
        .ok()?;
    if !saida.status.success() {
        return None;
    }
    String::from_utf8(saida.stdout).ok()
}

/// Saída do `git log` dos últimos commits que mexem na pasta do app (só leitura), como _repo_commits no Python.
/// Erro: o stderr do Git, para formata_erro_git.
pub fn log_do_app(dir: &Path, app: &str, apps_dir: &str, limite: usize) -> Result<String, String> {
    let saida = std::process::Command::new("git")
        .arg("-C")
        .arg(dir)
        .args(["log", &format!("-n{limite}"), "--pretty=format:%h|%cI|%an|%s", "--", &format!("{apps_dir}/{app}")])
        .output()
        .map_err(|e| e.to_string())?;
    if !saida.status.success() {
        return Err(String::from_utf8_lossy(&saida.stderr).to_string());
    }
    // A data sai como o Python no CI: UTC com "Z", não com "+00:00" (o Git de uma imagem escreve de um jeito, o da outra, de outro).
    let texto = String::from_utf8_lossy(&saida.stdout);
    let normalizada: Vec<String> = texto
        .lines()
        .map(|l| {
            let mut partes: Vec<&str> = l.splitn(4, '|').collect();
            if partes.len() == 4 && partes[1].ends_with("+00:00") {
                let data = format!("{}Z", &partes[1][..partes[1].len() - 6]);
                partes[1] = &data;
                return partes.join("|");
            }
            l.to_string()
        })
        .collect();
    return Ok(normalizada.join("\n"));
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
    fn head_difere_da_arvore_de_trabalho() {
        let dir = std::env::temp_dir().join(format!("vl-clone-head-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join(format!("{APPS_DIR}/") + "meuapp")).unwrap();
        let rodar = |args: &[&str]| {
            assert!(std::process::Command::new("git").arg("-C").arg(&dir).args(args).status().unwrap().success());
        };
        rodar(&["init", "-q", "-b", "main"]);
        rodar(&["config", "user.name", "ci"]);
        rodar(&["config", "user.email", "ci@example.invalid"]);
        std::fs::write(dir.join(format!("{APPS_DIR}/") + "meuapp/docker-compose.yml"), "services: {a: {}}\n").unwrap();
        rodar(&["add", "-A"]);
        rodar(&["commit", "-q", "-m", "inicial"]);
        // Mudança não gravada na árvore de trabalho: o HEAD não pode mudar com ela.
        std::fs::write(dir.join(format!("{APPS_DIR}/") + "meuapp/docker-compose.yml"), "services: {b: {}}\n").unwrap();
        assert_eq!(compose_do_head(&dir, "meuapp", APPS_DIR).as_deref(), Some("services: {a: {}}\n"));
        assert_eq!(compose_do_app(&dir, "meuapp", APPS_DIR).as_deref(), Some("services: {b: {}}\n"));
        assert_eq!(compose_do_head(&dir, "outro", APPS_DIR), None);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn log_do_app_le_so_a_pasta_do_app() {
        let dir = std::env::temp_dir().join(format!("vl-clone-log-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join(format!("{APPS_DIR}/") + "meuapp")).unwrap();
        std::fs::create_dir_all(dir.join(format!("{APPS_DIR}/") + "outro")).unwrap();
        let rodar = |args: &[&str]| {
            assert!(std::process::Command::new("git").arg("-C").arg(&dir).args(args).status().unwrap().success());
        };
        rodar(&["init", "-q", "-b", "main"]);
        rodar(&["config", "user.name", "ci"]);
        rodar(&["config", "user.email", "ci@example.invalid"]);
        std::fs::write(dir.join(format!("{APPS_DIR}/") + "meuapp/docker-compose.yml"), "a\n").unwrap();
        rodar(&["add", "-A"]);
        rodar(&["commit", "-q", "-m", "publicar meuapp"]);
        std::fs::write(dir.join(format!("{APPS_DIR}/") + "outro/docker-compose.yml"), "b\n").unwrap();
        rodar(&["add", "-A"]);
        rodar(&["commit", "-q", "-m", "publicar outro"]);
        let saida = log_do_app(&dir, "meuapp", APPS_DIR, 10).unwrap();
        let linhas: Vec<&str> = saida.lines().collect();
        assert_eq!(linhas.len(), 1);
        assert!(linhas[0].ends_with("|ci|publicar meuapp"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn le_compose_so_com_clone_pronto() {
        let dir = std::env::temp_dir().join(format!("vl-clone-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        assert!(!pronto(&dir));
        std::fs::create_dir_all(dir.join(".git")).unwrap();
        std::fs::create_dir_all(dir.join(format!("{APPS_DIR}/") + "meuapp")).unwrap();
        std::fs::write(dir.join(format!("{APPS_DIR}/") + "meuapp/docker-compose.yml"), "services: {}\n").unwrap();
        assert!(pronto(&dir));
        assert_eq!(compose_do_app(&dir, "meuapp", APPS_DIR).as_deref(), Some("services: {}\n"));
        assert_eq!(compose_do_app(&dir, "outro", APPS_DIR), None);
        let _ = std::fs::remove_dir_all(&dir);
    }
}

/// Texto do erro do Git como _run_git no Python: o token do remoto (//usuario:senha@) sai antes de mostrar.
pub fn formata_erro_git(stderr: &str) -> String {
    let re = regex::Regex::new(r"//[^@/\s]+@").expect("regex fixa");
    format!("Erro Git: {}", re.replace_all(stderr.trim(), "//"))
}

#[cfg(test)]
mod paridade_erro_git {
    use super::*;

    // Casos gerados por tests/gerar_git_casos.py a partir de app/git_log.py (erro_git).
    #[test]
    fn erro_git_bate_com_o_python() {
        let casos: Vec<serde_json::Value> = serde_json::from_str(include_str!("../../tests/fixtures/erro_git_casos.json")).unwrap();
        for caso in casos {
            let obtido = formata_erro_git(caso["entrada"].as_str().unwrap());
            assert_eq!(obtido, caso["saida"].as_str().unwrap(), "{}", caso["titulo"]);
        }
    }
}
