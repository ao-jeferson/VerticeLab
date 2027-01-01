//! Alvos de teste para a escrita do publish: um repositório git local (bare) no lugar do GitHub e um
//! Komodo falso em HTTP local que grava as chamadas. Nada sai da máquina; os testes não usam rede externa.
//! Só compilado nos testes.

use crate::publish::{git_publish, komodo_sync_and_deploy, GitConfig, GitOutcome, KomodoConfig, PublishRequest};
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

fn pedido(app: &str) -> PublishRequest {
    serde_json::from_value(json!({"app_id": app, "image": "nginx:1", "port": 80})).unwrap()
}

fn config_git(bare: &Path, repo_dir: PathBuf) -> GitConfig {
    GitConfig {
        repo_url: bare.to_string_lossy().to_string(),
        token: String::new(),
        branch: "main".into(),
        user_name: "VerticeLab".into(),
        user_email: "verticelab@exemplo.test".into(),
        repo_dir,
    }
}

#[test]
fn git_publish_grava_e_empurra_para_o_bare_local() {
    let bare = repo_git_local();
    let clone = pasta_unica("clone").join("stacks-clone");
    let cfg = config_git(&bare, clone);
    let req = pedido("meuapp");
    let compose = "services:\n  meuapp:\n    image: nginx:1\n";

    assert!(matches!(git_publish(&cfg, &req, compose), Ok(GitOutcome::Pushed)));
    assert_eq!(arquivo_no_remoto(&bare, "stacks/meuapp/docker-compose.yml").as_deref(), Some(compose));
    assert_eq!(commits_no_remoto(&bare), 2);

    // Mesmo conteúdo de novo: nada muda, nada é empurrado.
    assert!(matches!(git_publish(&cfg, &req, compose), Ok(GitOutcome::Unchanged)));
    assert_eq!(commits_no_remoto(&bare), 2);
}

#[tokio::test]
async fn komodo_falso_recebe_sync_e_deploy_com_as_credenciais() {
    let falso = komodo_falso(vec![]).await;
    let cfg = KomodoConfig {
        url: falso.url.clone(),
        key: "chave-de-teste".into(),
        secret: "segredo-de-teste".into(),
        sync_name: "sincronizacao".into(),
    };
    let cliente = reqwest::Client::new();
    let avisos = komodo_sync_and_deploy(&cliente, &cfg, "meuapp").await;
    assert!(avisos.is_empty(), "sem falhas simuladas não deve haver avisos: {avisos:?}");

    let chamadas = falso.chamadas.lock().unwrap().clone();
    let tipos: Vec<&str> = chamadas.iter().map(|c| c.tipo.as_str()).collect();
    assert_eq!(tipos, ["RunSync", "DeployStack"]);
    assert_eq!(chamadas[1].corpo, json!({"stack": "meuapp"}));
    assert_eq!(chamadas[0].api_key, "chave-de-teste");
    assert_eq!(chamadas[0].api_secret, "segredo-de-teste");
}

#[tokio::test]
async fn komodo_falso_simula_falha_e_vira_aviso() {
    let falso = komodo_falso(vec!["DeployStack".into()]).await;
    let cfg = KomodoConfig { url: falso.url.clone(), key: "k".into(), secret: "s".into(), sync_name: String::new() };
    let avisos = komodo_sync_and_deploy(&reqwest::Client::new(), &cfg, "meuapp").await;
    assert_eq!(avisos.len(), 1);
    assert!(avisos[0].starts_with("DeployStack: HTTP 500"), "aviso: {}", avisos[0]);
}
