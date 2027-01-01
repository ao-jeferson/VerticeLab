//! Alvos de teste para a escrita do publish: um repositório git local (bare) no lugar do GitHub e um
//! Komodo falso em HTTP local que grava as chamadas. Nada sai da máquina; os testes não usam rede externa.
//! Os testes que usam estes alvos estão em publicar_escrita.rs.
//! Só compilado nos testes.

use serde_json::{json, Value};
use std::{
    path::{Path, PathBuf},
    process::Command,
    sync::{Arc, Mutex},
};
use tokio::{io::{AsyncReadExt, AsyncWriteExt}, net::TcpListener};

/// Pasta única sob o diretório temporário do sistema, apagada pelo chamador quando quiser.
fn pasta_unica(nome: &str) -> PathBuf {
    let agora = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos();
    let dir = std::env::temp_dir().join(format!("verticelab-{nome}-{}-{agora}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn git(args: &[&str], cwd: &Path) {
    let ok = Command::new("git").args(args).current_dir(cwd).status().unwrap().success();
    assert!(ok, "git {args:?} falhou");
}

/// Repositório bare com uma confirmação inicial na branch `main`. Devolve o caminho do bare.
pub fn repo_git_local() -> PathBuf {
    let base = pasta_unica("git");
    let bare = base.join("remoto.git");
    let semeadura = base.join("semeadura");
    std::fs::create_dir_all(&semeadura).unwrap();
    git(&["init", "--bare", "-q", "-b", "main", bare.to_str().unwrap()], &base);
    git(&["init", "-q", "-b", "main"], &semeadura);
    git(&["config", "user.name", "teste"], &semeadura);
    git(&["config", "user.email", "teste@exemplo.test"], &semeadura);
    std::fs::write(semeadura.join("README.md"), "semente\n").unwrap();
    git(&["add", "README.md"], &semeadura);
    git(&["commit", "-q", "-m", "semente"], &semeadura);
    git(&["remote", "add", "origin", bare.to_str().unwrap()], &semeadura);
    git(&["push", "-q", "origin", "main"], &semeadura);
    bare
}

/// Arquivo de um commit no bare, lido com `git show` (sem clonar).
pub fn arquivo_no_remoto(bare: &Path, caminho: &str) -> Option<String> {
    let saida = Command::new("git")
        .args(["--git-dir", bare.to_str().unwrap(), "show", &format!("main:{caminho}")])
        .output()
        .unwrap();
    saida.status.success().then(|| String::from_utf8(saida.stdout).unwrap())
}

/// Número de commits na branch `main` do bare.
pub fn commits_no_remoto(bare: &Path) -> usize {
    let saida = Command::new("git")
        .args(["--git-dir", bare.to_str().unwrap(), "rev-list", "--count", "main"])
        .output()
        .unwrap();
    String::from_utf8(saida.stdout).unwrap().trim().parse().unwrap()
}

/// Uma chamada que o Komodo falso recebeu.
#[derive(Clone, Debug)]
pub struct Chamada {
    pub tipo: String,
    pub corpo: Value,
    pub api_key: String,
    pub api_secret: String,
}

/// Komodo falso: responde 200 com {} a qualquer /execute/<Tipo>, exceto os tipos em `falham`, que respondem 500.
pub struct KomodoFalso {
    pub url: String,
    pub chamadas: Arc<Mutex<Vec<Chamada>>>,
}

pub async fn komodo_falso(falham: Vec<String>) -> KomodoFalso {
    let ouvinte = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let url = format!("http://{}", ouvinte.local_addr().unwrap());
    let chamadas: Arc<Mutex<Vec<Chamada>>> = Arc::new(Mutex::new(Vec::new()));
    let gravadas = chamadas.clone();
    tokio::spawn(async move {
        loop {
            let Ok((mut conexao, _)) = ouvinte.accept().await else { break };
            let gravadas = gravadas.clone();
            let falham = falham.clone();
            tokio::spawn(async move {
                let mut lido = Vec::new();
                let mut buf = [0u8; 4096];
                // Lê até o fim dos cabeçalhos e depois o corpo indicado por Content-Length.
                let (cabecalho, corpo_bruto) = loop {
                    let n = conexao.read(&mut buf).await.unwrap_or(0);
                    if n == 0 { return; }
                    lido.extend_from_slice(&buf[..n]);
                    if let Some(pos) = lido.windows(4).position(|w| w == b"\r\n\r\n") {
                        let cab = String::from_utf8_lossy(&lido[..pos]).to_string();
                        let tamanho: usize = cab.lines()
                            .find_map(|l| l.to_ascii_lowercase().strip_prefix("content-length:").map(|v| v.trim().parse().unwrap_or(0)))
                            .unwrap_or(0);
                        while lido.len() < pos + 4 + tamanho {
                            let n = conexao.read(&mut buf).await.unwrap_or(0);
                            if n == 0 { break; }
                            lido.extend_from_slice(&buf[..n]);
                        }
                        break (cab, lido[pos + 4..].to_vec());
                    }
                };
                let linha = cabecalho.lines().next().unwrap_or("");
                let tipo = linha.split_whitespace().nth(1).unwrap_or("").rsplit('/').next().unwrap_or("").to_string();
                let cabeca = |nome: &str| cabecalho.lines()
                    .find_map(|l| l.to_ascii_lowercase().starts_with(&format!("{nome}:")).then(|| l.splitn(2, ':').nth(1).unwrap_or("").trim().to_string()))
                    .unwrap_or_default();
                let corpo: Value = serde_json::from_slice(&corpo_bruto).unwrap_or(Value::Null);
                gravadas.lock().unwrap().push(Chamada {
                    tipo: tipo.clone(),
                    corpo,
                    api_key: cabeca("x-api-key"),
                    api_secret: cabeca("x-api-secret"),
                });
                let (status, resposta) = if falham.contains(&tipo) {
                    ("500 Internal Server Error", json!({"error": "falha simulada"}).to_string())
                } else {
                    ("200 OK", "{}".to_string())
                };
                let resposta = format!(
                    "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{resposta}",
                    resposta.len()
                );
                let _ = conexao.write_all(resposta.as_bytes()).await;
            });
        }
    });
    KomodoFalso { url, chamadas }
}
