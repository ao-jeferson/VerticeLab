//! Commit da versão do app que está no Git, igual a app/main.py::_git_version, _app_versions e _app_position.
//! O caminho do clone é parâmetro (no painel, /tmp/verticelab-gitops; no CI, o clone que a [R9] montar).
//! Qualquer falha de git vira "", como no Python (que pega HTTPException e OSError).

use regex::Regex;
use std::path::Path;
use std::process::Command;

pub const APPS_DIR: &str = "App";

#[derive(Debug, Clone, PartialEq)]
pub struct Versao {
    pub sha: String,
    pub at: String,
    pub subject: String,
    pub blob: String,
    pub author: String,
    pub body: String,
}

fn git(repo: &Path, args: &[&str]) -> Result<String, String> {
    let saida = Command::new("git")
        .args(args)
        .current_dir(repo)
        .output()
        .map_err(|e| e.to_string())?;
    if !saida.status.success() {
        return Err(String::from_utf8_lossy(&saida.stderr).trim().to_string());
    }
    Ok(String::from_utf8_lossy(&saida.stdout).trim().to_string())
}

/// Versões distintas do compose do app (só publicações), da mais nova para a mais antiga.
pub fn app_versions(repo: &Path, caminho: &str) -> Result<Vec<Versao>, String> {
    let raw = git(repo, &["log", "--format=%H%x1f%cI%x1f%s%x1f%an%x1f%b%x1f.%x1e", "--", caminho])?;
    let mut versoes: Vec<Versao> = Vec::new();
    let mut ultimo_blob: Option<String> = None;
    for registro in raw.split('\u{1e}').map(|r| r.trim_matches('\n')).filter(|r| !r.is_empty()) {
        let partes: Vec<&str> = registro.split('\u{1f}').collect();
        if partes.len() != 6 {
            continue;
        }
        let (sha, quando, assunto, autor, corpo) = (partes[0], partes[1], partes[2], partes[3], partes[4]);
        if assunto.contains(" aplica versão ") {
            continue;
        }
        let Ok(blob) = git(repo, &["rev-parse", &format!("{sha}:{caminho}")]) else {
            continue; // commit que removeu o arquivo
        };
        if ultimo_blob.as_deref() == Some(blob.as_str()) {
            continue;
        }
        ultimo_blob = Some(blob.clone());
        versoes.push(Versao {
            sha: sha.to_string(),
            at: quando.to_string(),
            subject: assunto.to_string(),
            blob,
            author: autor.to_string(),
            body: corpo.to_string(),
        });
    }
    Ok(versoes)
}

/// Índice da versão que está no HEAD (ou 0). Igual a _app_position: segue os commits de restauração.
pub fn app_position(repo: &Path, caminho: &str, versoes: &[Versao]) -> Result<usize, String> {
    let head = git(repo, &["rev-parse", &format!("HEAD:{caminho}")])?;
    if let Some(i) = versoes.iter().position(|v| v.blob == head) {
        return Ok(i);
    }
    let aplica = Regex::new(r" aplica versão ([0-9a-f]{7})").expect("regex válida");
    let mut assunto = git(repo, &["log", "-1", "--format=%s", "--", caminho])?;
    let mut vistos: Vec<String> = Vec::new();
    while let Some(c) = aplica.captures(&assunto) {
        let curto = c[1].to_string();
        if vistos.contains(&curto) {
            break;
        }
        vistos.push(curto.clone());
        if let Some(i) = versoes.iter().position(|v| v.sha.starts_with(&curto)) {
            return Ok(i);
        }
        match git(repo, &["log", "-1", "--format=%s", &curto]) {
            Ok(a) => assunto = a,
            Err(_) => break,
        }
    }
    Ok(0)
}

/// Commit da versão do app que está no Git. Vazio se o app não tem compose no clone ou se o git falhar.
pub fn git_version(repo: &Path, app: &str) -> String {
    let caminho = format!("{APPS_DIR}/{app}/docker-compose.yml");
    if !repo.join(&caminho).exists() {
        return String::new();
    }
    let Ok(versoes) = app_versions(repo, &caminho) else {
        return String::new();
    };
    if versoes.is_empty() {
        return String::new();
    }
    match app_position(repo, &caminho, &versoes) {
        Ok(i) => versoes[i].sha.clone(),
        Err(_) => String::new(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rodar(repo: &Path, args: &[&str]) {
        let st = Command::new("git")
            .args(["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"])
            .args(args)
            .current_dir(repo)
            .status()
            .unwrap();
        assert!(st.success(), "git {args:?} falhou");
    }

    fn repo_de_teste(nome: &str) -> std::path::PathBuf {
        let dir = std::env::temp_dir().join(format!("vl-versao-{nome}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join("App/blog")).unwrap();
        rodar(&dir, &["init", "-q"]);
        dir
    }

    fn publica(repo: &Path, conteudo: &str, assunto: &str) {
        std::fs::write(repo.join("App/blog/docker-compose.yml"), conteudo).unwrap();
        rodar(repo, &["add", "."]);
        rodar(repo, &["commit", "-q", "-m", assunto]);
    }

    #[test]
    fn sem_compose_no_clone_sai_vazio() {
        let repo = repo_de_teste("sem");
        assert_eq!(git_version(&repo, "blog"), "");
        assert_eq!(git_version(&repo, "outro"), "");
        let _ = std::fs::remove_dir_all(&repo);
    }

    #[test]
    fn versao_do_head_e_a_publicacao_mais_nova_sem_repetir_blob() {
        let repo = repo_de_teste("head");
        publica(&repo, "image: nginx:1\n", "primeira");
        publica(&repo, "image: nginx:2\n", "segunda");
        // Commit que não muda o compose (outro arquivo): o blob continua o mesmo e não conta de novo.
        std::fs::write(repo.join("README.md"), "x\n").unwrap();
        rodar(&repo, &["add", "."]);
        rodar(&repo, &["commit", "-q", "-m", "so o readme"]);
        let versoes = app_versions(&repo, "App/blog/docker-compose.yml").unwrap();
        assert_eq!(versoes.len(), 2, "blob igual ao anterior não conta de novo");
        assert_eq!(versoes[0].subject, "segunda");
        assert_eq!(git_version(&repo, "blog"), versoes[0].sha);
        let _ = std::fs::remove_dir_all(&repo);
    }

    #[test]
    fn commit_de_aplicacao_nao_entra_na_lista() {
        let repo = repo_de_teste("aplica");
        publica(&repo, "image: nginx:1\n", "primeira");
        publica(&repo, "image: nginx:2\n", "segunda");
        publica(&repo, "image: nginx:1\n", "blog aplica versão abcdef0");
        let versoes = app_versions(&repo, "App/blog/docker-compose.yml").unwrap();
        assert!(versoes.iter().all(|v| !v.subject.contains(" aplica versão ")));
        let _ = std::fs::remove_dir_all(&repo);
    }
}
