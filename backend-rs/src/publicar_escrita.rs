//! A parte do POST /api/publish que grava (app/main.py publish_app): clone, commit e push no Git,
//! notas da versão no commit, Stack e deploy no Komodo, dono das pastas do app e a recusa
//! durante backup. As regras e o compose vêm de publicar.rs e previa_publicacao.rs.

use serde_json::{json, Map, Value};
use std::{
    path::{Path, PathBuf},
    process::Command,
    time::Duration,
};

/// Valor do infra/.env; sem a chave (ou sem o arquivo), o do ambiente (admin_sync.read_setting).
pub fn ajuste(chave: &str) -> String {
    let do_arquivo = crate::infra_env::caminho()
        .ok()
        .and_then(|p| std::fs::read_to_string(p).ok())
        .and_then(|t| crate::infra_env::le_pares(&t).get(chave).cloned());
    do_arquivo.unwrap_or_else(|| std::env::var(chave).unwrap_or_default()).trim().to_string()
}

/// Erro de uma etapa: status HTTP e o `detail` do Python.
pub type Falha = (u16, String);

// ---------- Git ----------

/// Repositório de apps, lido como o Python lê (_load_platform_config): o infra/.env vale mais que o ambiente.
#[derive(Clone)]
pub struct Repo {
    pub dir: PathBuf,
    pub url: String,
    pub token: String,
    pub branch: String,
    pub user_name: String,
    pub user_email: String,
}

impl Repo {
    pub fn da_config() -> Repo {
        Repo {
            dir: crate::clone_apps::caminho(),
            url: ajuste("GIT_REPO_URL"),
            token: ajuste("GITHUB_TOKEN"),
            branch: Some(ajuste("GIT_BRANCH")).filter(|b| !b.is_empty()).unwrap_or_else(|| "main".into()),
            user_name: std::env::var("GIT_USER_NAME").unwrap_or_else(|_| "VerticeLab".into()),
            user_email: Some(ajuste("GIT_USER_EMAIL")).filter(|e| !e.is_empty()).unwrap_or_else(|| "verticelab@localhost".into()),
        }
    }
}

/// A URL do remoto leva o token: nunca vai para a tela (mesma troca do _run_git).
fn sem_token(texto: &str) -> String {
    static RE: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    RE.get_or_init(|| regex::Regex::new(r"//[^@/\s]+@").unwrap()).replace_all(texto, "//").into_owned()
}

/// _run_git: saída sem espaços nas pontas; erro vira 500 "Erro Git: ...".
fn git(args: &[&str], cwd: Option<&Path>) -> Result<String, Falha> {
    let mut cmd = Command::new("git");
    cmd.args(args);
    if let Some(dir) = cwd {
        cmd.current_dir(dir);
    }
    let saida = cmd.output().map_err(|e| (500, format!("Erro Git: {e}")))?;
    if !saida.status.success() {
        return Err((500, format!("Erro Git: {}", sem_token(String::from_utf8_lossy(&saida.stderr).trim()))));
    }
    Ok(String::from_utf8_lossy(&saida.stdout).trim().to_string())
}

fn git_ok(args: &[&str], cwd: &Path) -> bool {
    Command::new("git").args(args).current_dir(cwd).output().is_ok_and(|s| s.status.success())
}

/// _auth_repo_url.
fn url_com_token(repo: &Repo) -> Result<String, Falha> {
    if repo.url.is_empty() {
        return Err((400, "GIT_REPO_URL não configurada".into()));
    }
    if !repo.token.is_empty() && repo.url.starts_with("https://") {
        return Ok(repo.url.replacen("https://", &format!("https://x-access-token:{}@", repo.token), 1));
    }
    Ok(repo.url.clone())
}

/// _sync_apps_repo: o clone fica igual ao remoto, na branch configurada. Commit local recusado some.
pub fn sincroniza(repo: &Repo) -> Result<(), Falha> {
    let url = url_com_token(repo)?;
    let dir = &repo.dir;
    if !dir.exists() {
        // Clona ao lado e só então troca o nome: quem lê nunca vê um clone pela metade.
        let parcial = dir.with_file_name(format!("{}.parcial", dir.file_name().and_then(|n| n.to_str()).unwrap_or("clone")));
        let _ = std::fs::remove_dir_all(&parcial);
        git(&["clone", &url, &parcial.to_string_lossy()], None)?;
        std::fs::rename(&parcial, dir).map_err(|e| (500, e.to_string()))?;
    } else {
        git(&["remote", "set-url", "origin", &url], Some(dir))?;
        git(&["fetch", "--prune", "origin"], Some(dir))?;
    }
    let remoto = format!("origin/{}", repo.branch);
    if git_ok(&["rev-parse", "--verify", "-q", &remoto], dir) {
        git(&["checkout", "-f", "-B", &repo.branch, &remoto], Some(dir))?;
        git(&["clean", "-fdq"], Some(dir))?;
    } else {
        git(&["checkout", "-B", &repo.branch], Some(dir))?;
    }
    Ok(())
}

const AJUDA_TOKEN: &str = "O token precisa poder gravar neste repositório. No GitHub, edite o token, confira se este repositório \
está selecionado e, em Repository permissions, deixe Contents como Read and write.";

/// _commit_and_push: grava o índice e envia. Se o remoto recusar, desfaz tudo no clone (502).
pub fn commit_e_push(repo: &Repo, mensagem: &str) -> Result<(), Falha> {
    let dir = &repo.dir;
    let head = Command::new("git").args(["rev-parse", "--verify", "-q", "HEAD"]).current_dir(dir).output().ok();
    let envio = (|| {
        git(&["config", "user.name", &repo.user_name], Some(dir))?;
        git(&["config", "user.email", &repo.user_email], Some(dir))?;
        git(&["commit", "-m", mensagem], Some(dir))?;
        git(&["push", "origin", &repo.branch], Some(dir))
    })();
    let Err((_, detalhe)) = envio else { return Ok(()) };
    match head.filter(|h| h.status.success()) {
        Some(h) => {
            git(&["reset", "--hard", String::from_utf8_lossy(&h.stdout).trim()], Some(dir))?;
        }
        None => {
            let _ = std::fs::remove_dir_all(dir); // Repositório vazio: não há para onde voltar.
        }
    }
    static RECUSA: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    let recusa = RECUSA.get_or_init(|| regex::Regex::new(r"(?i)returned error: 40[13]|HTTP/[0-9.]+ 40[13]|denied|not granted|Authentication failed").unwrap());
    if recusa.is_match(&detalhe) {
        return Err((502, format!("Nada foi publicado: o repositório recusou o envio. {AJUDA_TOKEN}")));
    }
    Err((502, format!("Nada foi publicado. {detalhe}")))
}

/// Grava os arquivos do app e faz `git add`. Devolve se algo mudou: sem mudança não há commit,
/// mas o deploy ainda é pedido, como repetir uma publicação que o Komodo recusou.
pub fn grava(repo: &Repo, app: &str, arquivos: &[(&str, String)]) -> Result<bool, Falha> {
    let pasta = repo.dir.join(crate::clone_apps::APPS_DIR).join(app);
    std::fs::create_dir_all(&pasta).map_err(|e| (500, e.to_string()))?;
    for (nome, conteudo) in arquivos {
        std::fs::write(pasta.join(nome), conteudo).map_err(|e| (500, e.to_string()))?;
    }
    git(&["add", &format!("{}/{app}/", crate::clone_apps::APPS_DIR)], Some(&repo.dir))?;
    Ok(!git(&["status", "--porcelain"], Some(&repo.dir))?.is_empty())
}

/// _published_compose: o compose que está no clone agora, ou vazio.
pub fn compose_publicado(repo: &Repo, app: &str) -> String {
    std::fs::read_to_string(repo.dir.join(crate::clone_apps::APPS_DIR).join(app).join("docker-compose.yml")).unwrap_or_default()
}

// ---------- notas da versão (_version_message) ----------

/// Partes de uma referência de imagem (image_ref.parse).
struct Ref {
    nome: String,
    host: String,
    caminho: String,
    tag: String,
    digest: String,
}

fn parse_ref(referencia: &str) -> Ref {
    let (nome, digest) = referencia.split_once('@').map(|(n, d)| (n.to_string(), d.to_string())).unwrap_or((referencia.to_string(), String::new()));
    let (mut nome, mut tag) = (nome, String::new());
    if nome.rsplit('/').next().unwrap_or("").contains(':') {
        let (n, t) = nome.rsplit_once(':').unwrap();
        (nome, tag) = (n.to_string(), t.to_string());
    }
    let (mut host, mut caminho) = match nome.split_once('/') {
        Some((h, c)) => (h.to_string(), c.to_string()),
        None => (nome.clone(), String::new()),
    };
    if caminho.is_empty() || !(host.contains('.') || host.contains(':') || host == "localhost") {
        (host, caminho) = ("docker.io".into(), nome.clone());
    }
    if host == "docker.io" || host == "index.docker.io" {
        host = "docker.io".into();
        if !caminho.contains('/') {
            caminho = format!("library/{caminho}");
        }
    }
    Ref { nome, host, caminho, tag: if tag.is_empty() { "latest".into() } else { tag }, digest }
}

fn mesma_imagem(a: &str, b: &str) -> bool {
    let (x, y) = (parse_ref(a), parse_ref(b));
    (x.host, x.caminho) == (y.host, y.caminho)
}

/// Dono de um container (app_folders.app_of / service_of): projeto do Compose, ou o nome.
fn rotulo_ou_nome(c: &bollard::models::ContainerSummary, rotulo: &str) -> String {
    c.labels
        .as_ref()
        .and_then(|l| l.get(rotulo))
        .filter(|v| !v.is_empty())
        .cloned()
        .unwrap_or_else(|| c.names.as_ref().and_then(|n| n.first()).map(|n| n.trim_start_matches('/').to_string()).unwrap_or_default())
}

/// Containers de cada app (app_folders.by_app): a plataforma e os auxiliares ficam de fora.
fn do_app<'a>(containers: &'a [bollard::models::ContainerSummary], app: &str) -> Vec<&'a bollard::models::ContainerSummary> {
    containers
        .iter()
        .filter(|c| !c.labels.as_ref().is_some_and(|l| l.contains_key(crate::auxiliar_host::LABEL)))
        .filter(|c| {
            let dono = rotulo_ou_nome(c, "com.docker.compose.project");
            dono != "verticelab" && dono == app
        })
        .collect()
}

async fn todos_os_containers(docker: &bollard::Docker) -> Result<Vec<bollard::models::ContainerSummary>, String> {
    docker
        .list_containers(Some(bollard::container::ListContainersOptions::<String> { all: true, ..Default::default() }))
        .await
        .map_err(|e| e.to_string())
}

/// {serviço: imagem com digest} do que está instalado agora (app_backup.running_images).
/// Vazio se não há nada ou o Docker não responde, como _running_refs.
pub async fn imagens_rodando(docker: Option<&bollard::Docker>, app: &str) -> Map<String, Value> {
    let mut achadas = Map::new();
    let Some(docker) = docker else { return achadas };
    let Ok(containers) = todos_os_containers(docker).await else { return achadas };
    for c in do_app(&containers, app) {
        let Some(id) = c.id.as_deref() else { continue };
        let Ok(info) = docker.inspect_container(id, None).await else { return Map::new() };
        let referencia = info.config.as_ref().and_then(|c| c.image.clone()).unwrap_or_default();
        let id_imagem = info.image.clone().unwrap_or_default();
        let conhecidos = docker.inspect_image(&id_imagem).await.ok().and_then(|i| i.repo_digests).unwrap_or_default();
        let mut digests: Vec<String> = conhecidos
            .iter()
            .filter(|d| mesma_imagem(d, &referencia))
            .filter_map(|d| d.split_once('@').map(|(_, x)| x.to_string()))
            .collect();
        digests.sort();
        digests.dedup();
        let imagem = parse_ref(&referencia);
        // O caso do Docker com containerd (ImageManifestDescriptor, id é o digest) não é lido:
        // o bollard 0.18 não traz o campo. Fica a tag, como numa imagem sem RepoDigests.
        let digest = if digests.is_empty() || digests.contains(&imagem.digest) { imagem.digest.clone() } else { digests[0].clone() };
        let valor = if digest.is_empty() { referencia.clone() } else { format!("{}:{}@{digest}", imagem.nome, imagem.tag) };
        achadas.insert(rotulo_ou_nome(c, "com.docker.compose.service"), Value::String(valor));
    }
    achadas
}

/// _with_digests: junta o digest que cada tag tem agora no registro. Sem resposta, fica só a tag.
pub async fn com_digests(docker: Option<&bollard::Docker>, imagens: &Map<String, Value>) -> Map<String, Value> {
    let mut saida = Map::new();
    for (servico, referencia) in imagens {
        let referencia = referencia.as_str().unwrap_or("").to_string();
        let valor = if referencia.contains('@') || referencia.contains('$') {
            referencia
        } else {
            let achado = match docker {
                Some(d) => tokio::time::timeout(Duration::from_secs(6), d.inspect_registry_image(&referencia, None))
                    .await
                    .ok()
                    .and_then(|r| r.ok())
                    .and_then(|i| i.descriptor.digest),
                None => None,
            };
            match achado {
                Some(digest) => format!("{referencia}@{digest}"),
                None => referencia,
            }
        };
        saida.insert(servico.clone(), Value::String(valor));
    }
    saida
}

// ---------- backup em andamento (_refuse_during_backup) ----------

/// App dono do nome (app_backup.resolve): projeto do Compose, ou o app de um container com esse nome.
fn resolve(containers: &[bollard::models::ContainerSummary], nome: &str) -> String {
    let apps: Vec<String> = containers
        .iter()
        .filter(|c| !c.labels.as_ref().is_some_and(|l| l.contains_key(crate::auxiliar_host::LABEL)))
        .map(|c| rotulo_ou_nome(c, "com.docker.compose.project"))
        .filter(|a| a != "verticelab")
        .collect();
    if apps.iter().any(|a| a == nome) {
        return nome.to_string();
    }
    let com_nome = format!("/{nome}");
    for app in &apps {
        let membro = do_app(containers, app).iter().any(|c| c.names.as_ref().is_some_and(|n| n.contains(&com_nome)));
        if membro {
            return app.clone();
        }
    }
    nome.to_string()
}

/// Há backup ou restauração que para ou altera este app? Lê a operação que o Python grava em
/// app-backups.json (`job`). A fila ainda não vai para o arquivo: só a operação que roda conta.
pub fn job_ocupa(estado: &Value, app: &str) -> bool {
    let job = &estado["job"];
    job["app"].as_str() == Some(app) || job["pauses"].as_array().is_some_and(|p| p.iter().any(|x| x.as_str() == Some(app)))
}

/// 409 do _refuse_during_backup, com o nome como a pessoa escreveu.
pub async fn recusa_durante_backup(docker: Option<&bollard::Docker>, nome: &str) -> Result<(), Falha> {
    let Ok(estado) = crate::backup_estado::carrega(&crate::backup_estado::caminho_padrao()) else { return Ok(()) };
    if estado["job"].is_null() {
        return Ok(());
    }
    let app = match docker {
        Some(d) => todos_os_containers(d).await.map(|c| resolve(&c, nome)).unwrap_or_else(|_| nome.to_string()),
        None => nome.to_string(),
    };
    if job_ocupa(&estado, &app) {
        return Err((409, format!("Há um backup ou uma restauração de {nome} em andamento. Espere terminar.")));
    }
    Ok(())
}

// ---------- pastas do app (_prepare_app_folders) ----------

const SCRIPT_PASTAS: &str = r#"u=$1; shift; for d in "$@"; do mkdir -p "/app-data/$d"; [ -n "$(ls -A "/app-data/$d")" ] || chown "$u" "/app-data/$d"; done"#;

/// Cria as pastas do app e entrega as vazias ao usuário da imagem (app_data.prepare), num
/// container auxiliar com a imagem do painel. Devolve o aviso do Python se não conseguir.
pub async fn prepara_pastas(docker: Option<&bollard::Docker>, app: &str, compose: &str, usuario: &str) -> String {
    if usuario.is_empty() {
        return String::new();
    }
    let aviso = format!(
        "Não foi possível ajustar o dono das pastas de dados. Se o app não iniciar, rode: sudo chown -R {usuario} {}/{app}",
        crate::app_dados_pastas::RAIZ_STACKS
    );
    let Some(docker) = docker else { return aviso };
    let imagem = match crate::auxiliar_host::imagem_do_painel(docker).await {
        Ok(i) => i,
        Err(e) => {
            eprintln!("[publicar] pastas de {app} sem dono ajustado: {e}");
            return aviso;
        }
    };
    // Pastas agrupadas pela pasta de cima, na ordem do compose.
    let mut bases: Vec<(String, Vec<String>)> = Vec::new();
    for (_, pasta) in crate::app_dados_copia::montadas_do_servico(compose, app) {
        if !crate::app_dados_pastas::e_do_app(&pasta, app) {
            continue;
        }
        let (base, nome) = pasta.rsplit_once('/').unwrap_or(("", pasta.as_str()));
        match bases.iter_mut().find(|(b, _)| b == base) {
            Some((_, nomes)) => nomes.push(nome.to_string()),
            None => bases.push((base.to_string(), vec![nome.to_string()])),
        }
    }
    for (base, nomes) in bases {
        let mut comando = vec!["-c".to_string(), SCRIPT_PASTAS.to_string(), "sh".to_string(), usuario.to_string()];
        comando.extend(nomes);
        let cfg = json!({
            "entrypoint": ["sh"],
            "command": comando,
            "user": "0:0",
            "network_mode": "none",
            "volumes": {base: {"bind": "/app-data", "mode": "rw"}},
        });
        match crate::auxiliar_host::roda(docker, &imagem, &cfg, Duration::from_secs(120)).await {
            Ok(s) if s.codigo == 0 => {}
            Ok(s) => {
                eprintln!("[publicar] pastas de {app} sem dono ajustado: saída {} {}", s.codigo, s.stderr.trim());
                return aviso;
            }
            Err(e) => {
                eprintln!("[publicar] pastas de {app} sem dono ajustado: {e}");
                return aviso;
            }
        }
    }
    String::new()
}

// ---------- Komodo (_komodo_sync_and_deploy e komodo_setup.ensure_stack) ----------

/// Variáveis de um Stack com as senhas novas; as outras linhas ficam como estão (app_options.merge_environment).
pub fn mescla_ambiente(atual: &str, novas: &[(String, String)]) -> String {
    static SEP: std::sync::OnceLock<regex::Regex> = std::sync::OnceLock::new();
    let sep = SEP.get_or_init(|| regex::Regex::new(r"[=:]").unwrap());
    let mut linhas: Vec<String> = atual
        .lines()
        .filter(|linha| {
            let limpa = linha.trim().trim_start_matches(['-', ' ', '\'', '"']);
            let nome = sep.splitn(limpa, 2).next().unwrap_or("").trim();
            !novas.iter().any(|(n, _)| n == nome)
        })
        .map(String::from)
        .collect();
    linhas.extend(novas.iter().map(|(n, v)| format!("{n}='{v}'")));
    format!("{}\n", linhas.join("\n").trim())
}

const PERIFERIA: &str = "https://verticelab-komodo-periphery:8120";

pub struct Komodo<'a> {
    pub http: &'a reqwest::Client,
    pub url: String,
    pub sync_name: String,
    /// API key gravada no infra/.env (admin_sync.stored_komodo_credentials).
    pub gravada: (String, String),
    /// _komodo_headers: a gravada; sem ela, a do ambiente. None: sem credencial.
    pub cabecalhos: Option<(String, String)>,
}

fn primeiros_200(texto: &str) -> String {
    texto.chars().take(200).collect()
}

impl Komodo<'_> {
    pub fn da_config<'c>(http: &'c reqwest::Client, sync_name: &str) -> Komodo<'c> {
        let url = std::env::var("KOMODO_API_URL").unwrap_or_else(|_| "http://verticelab-komodo-core:9120".into());
        let gravada = crate::infra_env::caminho()
            .ok()
            .and_then(|p| std::fs::read_to_string(p).ok())
            .map(|t| crate::infra_env::le_pares(&t))
            .map(|p| (p.get("KOMODO_API_KEY").cloned().unwrap_or_default(), p.get("KOMODO_API_SECRET").cloned().unwrap_or_default()))
            .unwrap_or_default();
        let (k, s) = if gravada.0.is_empty() || gravada.1.is_empty() {
            (std::env::var("KOMODO_API_KEY").unwrap_or_default(), std::env::var("KOMODO_API_SECRET").unwrap_or_default())
        } else {
            gravada.clone()
        };
        let cabecalhos = (!k.is_empty() && !s.is_empty()).then_some((k, s));
        Komodo { http, url: url.trim_end_matches('/').to_string(), sync_name: sync_name.trim().to_string(), gravada, cabecalhos }
    }

    /// _komodo_call_sync: o erro é o `detail` do Python.
    async fn chama(&self, tipo_de: &str, tipo: &str, params: Value) -> Result<Value, String> {
        let Some((k, s)) = self.cabecalhos.clone() else {
            return Err("Komodo sem credenciais (KOMODO_API_KEY / KOMODO_API_SECRET)".into());
        };
        let r = self
            .http
            .post(format!("{}/{tipo_de}/{tipo}", self.url))
            .header("X-API-KEY", k)
            .header("X-API-SECRET", s)
            .timeout(Duration::from_secs(15))
            .json(&params)
            .send()
            .await
            .map_err(|e| format!("Komodo inacessível em {}: {e}", self.url))?;
        let status = r.status().as_u16();
        let texto = r.text().await.unwrap_or_default();
        if status >= 400 {
            return Err(format!("{tipo}: HTTP {status} {}", primeiros_200(&texto)));
        }
        Ok(serde_json::from_str(&texto).unwrap_or(Value::String(texto)))
    }

    /// komodo_setup._call, com a chave já garantida.
    async fn chama_com(&self, chave: &(String, String), tipo_de: &str, tipo: &str, params: Value) -> Result<Value, String> {
        let r = self
            .http
            .post(format!("{}/{tipo_de}/{tipo}", self.url))
            .header("X-API-KEY", &chave.0)
            .header("X-API-SECRET", &chave.1)
            .timeout(Duration::from_secs(15))
            .json(&params)
            .send()
            .await
            .map_err(|e| e.to_string())?;
        let status = r.status().as_u16();
        let texto = r.text().await.map_err(|e| e.to_string())?;
        if status >= 400 {
            return Err(format!("{tipo} falhou (HTTP {status}) {}", primeiros_200(&texto)));
        }
        serde_json::from_str(&texto).map_err(|e| e.to_string())
    }

    /// komodo_setup._ensure_key: a chave gravada, se funciona; senão entra como o admin e cria uma.
    async fn garante_chave(&self) -> Result<(String, String), String> {
        let (k, s) = self.gravada.clone();
        if !k.is_empty() && !s.is_empty() {
            let r = self
                .http
                .post(format!("{}/read/GetVersion", self.url))
                .header("X-API-KEY", &k)
                .header("X-API-SECRET", &s)
                .timeout(Duration::from_secs(15))
                .json(&json!({}))
                .send()
                .await
                .map_err(|e| e.to_string())?;
            if r.status().as_u16() < 400 {
                return Ok((k, s));
            }
        }
        let usuario = std::env::var("KOMODO_INIT_ADMIN_USERNAME").unwrap_or_else(|_| "admin".into());
        let senha = ajuste("KOMODO_INIT_ADMIN_PASSWORD");
        let jwt = self.entra(&usuario, &senha).await.map_err(|e| {
            format!(
                "não foi possível criar a API key, {e}. Crie uma no Komodo, em Settings, \
                 e grave KOMODO_API_KEY e KOMODO_API_SECRET nas variáveis de ambiente do painel"
            )
        })?;
        // admin_sync.create_komodo_key
        let r = self
            .http
            .post(format!("{}/user", self.url))
            .header("Authorization", &jwt)
            .timeout(Duration::from_secs(15))
            .json(&json!({"type": "CreateApiKey", "params": {"name": "verticelab"}}))
            .send()
            .await
            .map_err(|e| e.to_string())?;
        let status = r.status().as_u16();
        let texto = r.text().await.map_err(|e| e.to_string())?;
        if status >= 400 {
            return Err(format!("CreateApiKey falhou (HTTP {status}) {}", primeiros_200(&texto)));
        }
        let criada: Value = serde_json::from_str(&texto).map_err(|e| e.to_string())?;
        let (Some(k), Some(s)) = (criada["key"].as_str().filter(|v| !v.is_empty()), criada["secret"].as_str().filter(|v| !v.is_empty())) else {
            return Err("CreateApiKey não devolveu key e secret".into());
        };
        crate::infra_env::grava_chaves(&[("KOMODO_API_KEY", k), ("KOMODO_API_SECRET", s)])?;
        Ok((k.to_string(), s.to_string()))
    }

    /// admin_sync._komodo_login.
    async fn entra(&self, usuario: &str, senha: &str) -> Result<String, String> {
        let r = self
            .http
            .post(format!("{}/auth/LoginLocalUser", self.url))
            .timeout(Duration::from_secs(15))
            .json(&json!({"username": usuario, "password": senha}))
            .send()
            .await
            .map_err(|e| e.to_string())?;
        let status = r.status().as_u16();
        if status != 200 {
            return Err(format!("login recusado (HTTP {status})"));
        }
        let corpo: Value = r.json().await.map_err(|e| e.to_string())?;
        corpo["jwt"].as_str().filter(|j| !j.is_empty()).map(String::from).ok_or_else(|| "login sem token de sessão".into())
    }

    /// _ensure_server: o servidor deste host, registrando o periphery se ele ainda não estiver lá.
    async fn garante_servidor(&self, chave: &(String, String)) -> Result<String, String> {
        let servidores = self.chama_com(chave, "read", "ListServers", json!({})).await?;
        let lista = servidores.as_array().cloned().unwrap_or_default();
        if let Some(s) = lista.iter().find(|s| s["info"]["address"].as_str().unwrap_or("").trim_end_matches('/') == PERIFERIA) {
            return Ok(s["id"].as_str().unwrap_or("").to_string());
        }
        if lista.len() == 1 {
            return Ok(lista[0]["id"].as_str().unwrap_or("").to_string());
        }
        if !lista.is_empty() {
            return Err(format!("há {} servidores no Komodo e nenhum usa o endereço {PERIFERIA}", lista.len()));
        }
        let criado = self
            .chama_com(chave, "write", "CreateServer", json!({"name": "verticelab", "config": {"address": PERIFERIA, "enabled": true}}))
            .await?;
        criado["_id"]["$oid"].as_str().map(String::from).ok_or_else(|| "'_id'".to_string())
    }

    /// _server_for_stack: sem referência, o deste host.
    async fn servidor_do_stack(&self, chave: &(String, String), referencia: &str) -> Result<String, String> {
        if referencia.is_empty() {
            return self.garante_servidor(chave).await;
        }
        let servidores = self.chama_com(chave, "read", "ListServers", json!({})).await?;
        servidores
            .as_array()
            .and_then(|l| l.iter().find(|s| s["id"].as_str() == Some(referencia) || s["name"].as_str() == Some(referencia)))
            .and_then(|s| s["id"].as_str().map(String::from))
            .ok_or_else(|| format!("servidor {referencia} não encontrado no Komodo"))
    }

    /// komodo_setup.ensure_stack: cria o Stack do app, ou atualiza o compose dele.
    async fn garante_stack(&self, app: &str, compose: &str, ambiente: &str, segredos: &[(String, String)], servidor: &str) -> Result<(), String> {
        let chave = self.garante_chave().await?;
        let stacks = self.chama_com(&chave, "read", "ListStacks", json!({})).await?;
        let stack = stacks.as_array().and_then(|l| l.iter().find(|s| s["name"].as_str() == Some(app))).cloned();
        if let (Some(stack), false) = (&stack, servidor.is_empty()) {
            if let Some(atual) = stack["info"]["server_id"].as_str().filter(|s| !s.is_empty()) {
                if atual != self.servidor_do_stack(&chave, servidor).await? {
                    return Err(format!("o app {app} já roda em outro servidor. Remova-o antes para mudar de servidor"));
                }
            }
        }
        let Some(stack) = stack else {
            let mut config = json!({"server_id": self.servidor_do_stack(&chave, servidor).await?, "file_contents": compose});
            let ambiente = if segredos.is_empty() { ambiente.to_string() } else { mescla_ambiente(ambiente, segredos) };
            if !ambiente.trim().is_empty() {
                config["environment"] = Value::String(ambiente);
            }
            self.chama_com(&chave, "write", "CreateStack", json!({"name": app, "config": config})).await?;
            return Ok(());
        };
        let id = stack["id"].as_str().unwrap_or("");
        if !segredos.is_empty() {
            let cheio = self.chama_com(&chave, "read", "GetStack", json!({"stack": id})).await?;
            let atual = cheio["config"]["environment"].as_str().unwrap_or("");
            let ambiente = mescla_ambiente(atual, segredos);
            self.chama_com(&chave, "write", "UpdateStack", json!({"id": id, "config": {"environment": ambiente}})).await?;
        }
        let info = &stack["info"];
        // Stack ligado a um repositório ou a arquivos do servidor já busca o compose sozinho.
        let verdade = |v: &Value| !(v.is_null() || v == &json!(false) || v == &json!("") || v == &json!({}) || v == &json!([]));
        if verdade(&info["repo"]) || verdade(&info["linked_repo"]) || verdade(&info["files_on_host"]) {
            return Ok(());
        }
        self.chama_com(&chave, "write", "UpdateStack", json!({"id": id, "config": {"file_contents": compose}})).await?;
        Ok(())
    }

    /// _komodo_sync_and_deploy: RunSync com Resource Sync; senão registra o app como Stack.
    /// Depois pede o deploy. Devolve os avisos e o id do deploy.
    pub async fn sincroniza_e_implanta(&self, repo_dir: &Path, app: &str, segredos: &[(String, String)], servidor: &str) -> (Vec<String>, String) {
        let mut avisos = Vec::new();
        if !self.sync_name.is_empty() {
            if !servidor.is_empty() {
                avisos.push("Este painel usa um Resource Sync do Komodo: o servidor do app vem do sync, não da escolha aqui.".into());
            }
            if let Err(e) = self.chama("execute", "RunSync", json!({"sync": self.sync_name})).await {
                avisos.push(format!("RunSync: {e}"));
            }
        } else {
            let pasta = repo_dir.join(crate::clone_apps::APPS_DIR).join(app);
            let compose = match std::fs::read_to_string(pasta.join("docker-compose.yml")) {
                Ok(c) => c,
                Err(e) => return (vec![e.to_string()], String::new()),
            };
            let ambiente = std::fs::read_to_string(pasta.join(".env.example")).unwrap_or_default();
            if let Err(e) = self.garante_stack(app, &compose, &ambiente, segredos, servidor).await {
                return (vec![e], String::new());
            }
        }
        let mut update_id = String::new();
        match self.chama("execute", "DeployStack", json!({"stack": app})).await {
            Ok(r) => update_id = r["_id"]["$oid"].as_str().unwrap_or("").to_string(),
            Err(e) => avisos.push(format!("DeployStack: {e}")),
        }
        (avisos, update_id)
    }
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn mescla_ambiente_segue_o_python() {
        let novas = vec![("SENHA".to_string(), "x1".to_string())];
        assert_eq!(mescla_ambiente("A=1\nSENHA=velha\n", &novas), "A=1\nSENHA='x1'\n");
        assert_eq!(mescla_ambiente("", &novas), "SENHA='x1'\n");
        assert_eq!(mescla_ambiente("- 'SENHA: v'\nB: 2", &novas), "B: 2\nSENHA='x1'\n");
    }

    #[test]
    fn referencia_de_imagem_segue_o_image_ref() {
        let r = parse_ref("nginx:1@sha256:abc");
        assert_eq!((r.nome.as_str(), r.host.as_str(), r.caminho.as_str(), r.tag.as_str(), r.digest.as_str()), ("nginx", "docker.io", "library/nginx", "1", "sha256:abc"));
        let r = parse_ref("ghcr.io/dono/app");
        assert_eq!((r.host.as_str(), r.caminho.as_str(), r.tag.as_str()), ("ghcr.io", "dono/app", "latest"));
        let r = parse_ref("localhost:5000/app:2");
        assert_eq!((r.host.as_str(), r.caminho.as_str(), r.tag.as_str()), ("localhost:5000", "app", "2"));
        assert!(mesma_imagem("nginx@sha256:1", "docker.io/library/nginx:1"));
        assert!(!mesma_imagem("nginx", "ghcr.io/nginx"));
    }

    #[test]
    fn job_do_backup_ocupa_o_app_e_os_pausados() {
        let estado = json!({"job": {"app": "nextcloud", "pauses": ["nextcloud-db"]}});
        assert!(job_ocupa(&estado, "nextcloud"));
        assert!(job_ocupa(&estado, "nextcloud-db"));
        assert!(!job_ocupa(&estado, "outro"));
        assert!(!job_ocupa(&json!({"job": null}), "nextcloud"));
    }

    fn komodo<'a>(http: &'a reqwest::Client, url: &str, sync: &str, chave: Option<(&str, &str)>) -> Komodo<'a> {
        let chave = chave.map(|(k, s)| (k.to_string(), s.to_string()));
        Komodo { http, url: url.into(), sync_name: sync.into(), gravada: chave.clone().unwrap_or_default(), cabecalhos: chave }
    }

    #[tokio::test]
    async fn resource_sync_roda_o_sync_e_o_deploy_com_a_chave() {
        let falso = crate::alvos_teste::komodo_falso(vec![]).await;
        let http = reqwest::Client::new();
        let k = komodo(&http, &falso.url, "sincronizacao", Some(("chave-de-teste", "segredo-de-teste")));
        let (avisos, id) = k.sincroniza_e_implanta(Path::new("/nao-existe"), "meuapp", &[], "outro").await;
        assert_eq!(avisos, ["Este painel usa um Resource Sync do Komodo: o servidor do app vem do sync, não da escolha aqui."]);
        assert_eq!(id, "");
        let chamadas = falso.chamadas.lock().unwrap().clone();
        let tipos: Vec<&str> = chamadas.iter().map(|c| c.tipo.as_str()).collect();
        assert_eq!(tipos, ["RunSync", "DeployStack"]);
        assert_eq!(chamadas[0].corpo, json!({"sync": "sincronizacao"}));
        assert_eq!(chamadas[1].corpo, json!({"stack": "meuapp"}));
        assert_eq!((chamadas[1].api_key.as_str(), chamadas[1].api_secret.as_str()), ("chave-de-teste", "segredo-de-teste"));
    }

    #[tokio::test]
    async fn falha_do_deploy_vira_aviso() {
        let falso = crate::alvos_teste::komodo_falso(vec!["DeployStack".into()]).await;
        let http = reqwest::Client::new();
        let (avisos, _) = komodo(&http, &falso.url, "s", Some(("k", "s"))).sincroniza_e_implanta(Path::new("/x"), "meuapp", &[], "").await;
        assert_eq!(avisos, ["DeployStack: DeployStack: HTTP 500 {\"error\":\"falha simulada\"}"]);
        let (avisos, _) = komodo(&http, &falso.url, "s", None).sincroniza_e_implanta(Path::new("/x"), "meuapp", &[], "").await;
        assert_eq!(avisos[1], "DeployStack: Komodo sem credenciais (KOMODO_API_KEY / KOMODO_API_SECRET)");
    }

    #[tokio::test]
    async fn sem_chave_e_sem_sessao_do_admin_nao_pede_deploy() {
        // O Komodo falso responde {} ao login: sem token de sessão, nada de Stack nem de deploy.
        let falso = crate::alvos_teste::komodo_falso(vec![]).await;
        let pasta = std::env::temp_dir().join(format!("verticelab-komodo-{}", std::process::id()));
        std::fs::create_dir_all(pasta.join("App/meuapp")).unwrap();
        std::fs::write(pasta.join("App/meuapp/docker-compose.yml"), "services: {}\n").unwrap();
        let http = reqwest::Client::new();
        let (avisos, id) = komodo(&http, &falso.url, "", None).sincroniza_e_implanta(&pasta, "meuapp", &[], "").await;
        assert_eq!(id, "");
        assert_eq!(avisos.len(), 1);
        assert!(avisos[0].starts_with("não foi possível criar a API key, login sem token de sessão. Crie uma no Komodo"), "{}", avisos[0]);
        let tipos: Vec<String> = falso.chamadas.lock().unwrap().iter().map(|c| c.tipo.clone()).collect();
        assert_eq!(tipos, ["LoginLocalUser"]);
    }

    #[test]
    fn token_nunca_sai_no_erro() {
        assert_eq!(sem_token("fatal: https://x-access-token:abc@github.com/a/b"), "fatal: https://github.com/a/b");
    }

    #[test]
    fn recusa_so_por_codigo_http_e_nao_por_digitos_do_caminho() {
        // Caminho com 401/403 no nome: o erro de remoto inexistente não é recusa de token.
        let caminho = "/tmp/verticelab-git-4013-403-nao-existe.git";
        let erro_caminho = format!("fatal: '{caminho}' does not appear to be a git repository");
        let re = regex::Regex::new(r"(?i)returned error: 40[13]|HTTP/[0-9.]+ 40[13]|denied|not granted|Authentication failed").unwrap();
        assert!(!re.is_match(&erro_caminho));
        assert!(re.is_match("fatal: unable to access 'https://x': The requested URL returned error: 403"));
        assert!(re.is_match("remote: Permission to x denied to y."));
    }

    #[test]
    fn sincroniza_grava_e_empurra_no_repositorio_local() {
        let bare = crate::alvos_teste::repo_git_local();
        let base = bare.parent().unwrap().to_path_buf();
        let repo = Repo {
            dir: base.join("clone"),
            url: bare.to_string_lossy().to_string(),
            token: String::new(),
            branch: "main".into(),
            user_name: "VerticeLab".into(),
            user_email: "verticelab@exemplo.test".into(),
        };
        sincroniza(&repo).unwrap();
        let arquivos = vec![("docker-compose.yml", "services: {}\n".to_string())];
        assert!(grava(&repo, "meuapp", &arquivos).unwrap());
        commit_e_push(&repo, "feat(app): publica meuapp via VerticeLab").unwrap();
        assert_eq!(crate::alvos_teste::arquivo_no_remoto(&bare, "App/meuapp/docker-compose.yml").as_deref(), Some("services: {}\n"));
        assert_eq!(crate::alvos_teste::commits_no_remoto(&bare), 2);
        // Mesmo conteúdo: nada a enviar, sem erro.
        sincroniza(&repo).unwrap();
        assert!(!grava(&repo, "meuapp", &arquivos).unwrap(), "sem mudança não há commit");
        assert_eq!(crate::alvos_teste::commits_no_remoto(&bare), 2);
        // Commit local recusado some na próxima sincronização.
        std::fs::write(repo.dir.join("solto.txt"), "x").unwrap();
        sincroniza(&repo).unwrap();
        assert!(!repo.dir.join("solto.txt").exists());
        // Remoto que não existe: 502 e o clone volta ao HEAD anterior.
        let ruim = Repo { url: base.join("nao-existe.git").to_string_lossy().to_string(), ..repo.clone() };
        let antes = git(&["rev-parse", "HEAD"], Some(&repo.dir)).unwrap();
        git(&["remote", "set-url", "origin", &ruim.url], Some(&repo.dir)).unwrap();
        let outros = vec![("docker-compose.yml", "services: {a: {}}\n".to_string())];
        assert!(grava(&ruim, "meuapp", &outros).unwrap());
        let (status, detalhe) = commit_e_push(&ruim, "x").unwrap_err();
        assert_eq!(status, 502);
        assert!(detalhe.starts_with("Nada foi publicado. Erro Git:"), "{detalhe}");
        assert_eq!(git(&["rev-parse", "HEAD"], Some(&repo.dir)).unwrap(), antes);
    }
}
