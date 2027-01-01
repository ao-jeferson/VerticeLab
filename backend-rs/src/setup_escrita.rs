//! Etapas de repositório e de domínio do assistente, iguais a POST /api/setup/config e
//! POST /api/setup/domain do Python (app/main.py, regras de app/infra_apply.py).
//!
//! Token do GitHub e token do túnel nunca voltam na resposta nem vão para log: o Git recebe o
//! token pelo ambiente (cabeçalho), nunca pela linha de comando.

use axum::{http::StatusCode, response::{IntoResponse, Response}, Extension, Json};
use base64::Engine;
use serde_json::{json, Map, Value};
use std::collections::HashMap;
use std::path::PathBuf;
use std::time::Duration;

use crate::{auth::SessionUser, infra_env, setup_config_leitura, setup_status, validacao};

pub const AJUDA_TOKEN_GRAVAR: &str = "O token precisa poder gravar neste repositório. No GitHub, edite o token, confira se este repositório está selecionado e, em Repository permissions, deixe Contents como Read and write.";
const BANCO_FORA: &str = "Banco de configuração indisponível.";
const CLOUDFLARED: &str = "verticelab-cloudflared";

fn re(padrao: &str) -> regex::Regex {
    regex::Regex::new(padrao).expect("regex fixa")
}

pub fn url_repo_valida(url: &str) -> bool {
    re(r#"^https://[^\s$'"\\`#]+$"#).is_match(url)
}

pub fn email_valido(email: &str) -> bool {
    re(r#"^[^@\s$'"\\`#=]+@[^@\s$'"\\`#=]+\.[^@\s$'"\\`#=]+$"#).is_match(email)
}

pub fn token_valido(token: &str) -> bool {
    re(r"^[A-Za-z0-9_.\-+/=~:]+$").is_match(token)
}

fn branch_valida(branch: &str) -> bool {
    re(r"^[A-Za-z0-9._/-]{1,100}$").is_match(branch)
}

/// DOMAIN_RE do Python, com o lookahead de tamanho (4 a 253) feito à parte.
pub fn dominio_valido(dominio: &str) -> bool {
    let n = dominio.chars().count();
    (4..=253).contains(&n) && re(r"^([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$").is_match(dominio)
}

/// (esquema, netloc) como urllib.parse.urlsplit para o que interessa aqui.
fn esquema_e_host(url: &str) -> (String, String) {
    let url = url.trim();
    let Some(i) = url.find(':') else { return (String::new(), String::new()) };
    let esquema = &url[..i];
    let valido = esquema.chars().next().is_some_and(|c| c.is_ascii_alphabetic())
        && esquema.chars().all(|c| c.is_ascii_alphanumeric() || "+-.".contains(c));
    if !valido {
        return (String::new(), String::new());
    }
    let resto = &url[i + 1..];
    let netloc = resto
        .strip_prefix("//")
        .map(|r| r.split(['/', '?', '#']).next().unwrap_or(""))
        .unwrap_or("");
    (esquema.to_ascii_lowercase(), netloc.to_string())
}

/// infra_apply.same_host(): o token do Git só vale para o servidor em que foi salvo.
pub fn mesmo_host(url: &str, outra: &str) -> bool {
    let (ea, na) = esquema_e_host(url);
    let (eb, nb) = esquema_e_host(outra);
    !na.is_empty() && ea == eb && na.to_lowercase() == nb.to_lowercase()
}

/// Verdade do Python para os campos do token do túnel.
fn verdadeiro(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|f| f != 0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

/// infra_apply.parse_tunnel_token(): JSON em base64 com conta (a), túnel (t) e segredo (s).
/// Aceita o comando inteiro copiado da Cloudflare: usa a última palavra.
pub fn token_do_tunel(bruto: &str) -> Result<String, &'static str> {
    const INVALIDO: &str = "Token do túnel inválido. Copie o token completo na página do túnel, na Cloudflare.";
    let Some(token) = bruto.split_whitespace().last() else { return Ok(String::new()) };
    let motor = base64::engine::GeneralPurpose::new(
        &base64::alphabet::STANDARD,
        base64::engine::GeneralPurposeConfig::new()
            .with_decode_allow_trailing_bits(true)
            .with_decode_padding_mode(base64::engine::DecodePaddingMode::Indifferent),
    );
    let dados = motor.decode(token).ok().and_then(|b| serde_json::from_slice::<Value>(&b).ok());
    match dados {
        Some(Value::Object(o)) if ["a", "t", "s"].iter().all(|k| verdadeiro(o.get(*k))) => Ok(token.to_string()),
        _ => Err(INVALIDO),
    }
}

/// admin_sync.read_setting(INSTALLED_AT_KEY): o infra/.env, e o ambiente se a chave não estiver lá.
pub fn instalado_em() -> Option<String> {
    let do_arquivo = infra_env::caminho()
        .ok()
        .and_then(|p| std::fs::read_to_string(p).ok())
        .and_then(|t| infra_env::le_pares(&t).get(setup_status::CHAVE_INSTALADO).cloned());
    let valor = do_arquivo.unwrap_or_else(|| std::env::var(setup_status::CHAVE_INSTALADO).unwrap_or_default());
    Some(valor.trim().to_string()).filter(|v| !v.is_empty())
}

/// Resposta de _setup_status() do Python.
async fn status() -> Map<String, Value> {
    let cfg = setup_config_leitura::todas().await;
    setup_status::base(instalado_em(), cfg.as_ref())
}

async fn grava_config(valores: &[(&str, String)]) -> Result<(), ()> {
    let url = std::env::var("VERTICELAB_DATABASE_URL").unwrap_or_default();
    if url.is_empty() {
        return Err(());
    }
    let (client, conexao) = tokio::time::timeout(Duration::from_secs(5), tokio_postgres::connect(&url, tokio_postgres::NoTls))
        .await
        .map_err(|_| ())?
        .map_err(|_| ())?;
    tokio::spawn(async move {
        let _ = conexao.await;
    });
    for (chave, valor) in valores {
        client
            .execute(
                "INSERT INTO setup_config (key, value) VALUES ($1, $2) \
                 ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
                &[chave, valor],
            )
            .await
            .map_err(|_| ())?;
    }
    Ok(())
}

fn registra(detalhe: &str) {
    let dir = PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()));
    if let Err(e) = crate::historico_atividade::registra(&dir, "setup", detalhe) {
        eprintln!("[historico] não gravou setup: {e}");
    }
}

/// _stop_setup_tunnel(): desliga o túnel que o assistente ligou. Depois de concluir, não mexe.
/// Falha não interrompe a etapa (a conclusão tenta de novo), como no Python.
async fn desliga_tunel_do_assistente() {
    if instalado_em().is_some() {
        return;
    }
    if crate::infra_env_escrita::grava_setting("CLOUDFLARE_TUNNEL_TOKEN", "").is_err() {
        eprintln!("[setup] túnel não desligado: OSError");
        return;
    }
    let Ok(docker) = crate::docker::connect() else {
        eprintln!("[setup] túnel não desligado: DockerException");
        return;
    };
    let opcoes = bollard::container::RemoveContainerOptions { force: true, ..Default::default() };
    match docker.remove_container(CLOUDFLARED, Some(opcoes)).await {
        Ok(()) => {}
        Err(bollard::errors::Error::DockerResponseServerError { status_code: 404, .. }) => {}
        Err(_) => eprintln!("[setup] túnel não desligado: DockerException"),
    }
}

fn admin(user: &SessionUser) -> Result<(), Response> {
    if user.is_admin {
        Ok(())
    } else {
        Err(crate::err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto."))
    }
}

fn erro_422(erros: validacao::Erros) -> Response {
    let (status, corpo) = validacao::resposta(erros);
    (status, Json(corpo)).into_response()
}

// ---- POST /api/setup/config ----

struct PedidoConfig {
    repo_url: String,
    branch: String,
    git_user_email: String,
    github_token: String,
    forget_token: bool,
    check: bool,
}

fn le_pedido_config(corpo: &Value) -> Result<PedidoConfig, validacao::Erros> {
    let obj = validacao::objeto(corpo)?;
    let pai = [json!("body")];
    let mut erros = Vec::new();
    let repo_url = validacao::texto(obj, &pai, "repo_url", None, None, &mut erros);
    let branch = validacao::texto(obj, &pai, "branch", None, Some("main"), &mut erros);
    let git_user_email = validacao::texto(obj, &pai, "git_user_email", None, Some(""), &mut erros);
    let github_token = validacao::texto(obj, &pai, "github_token", None, Some(""), &mut erros);
    let forget_token = validacao::booleano(obj, &pai, "forget_token", false, &mut erros);
    let check = validacao::booleano(obj, &pai, "check", false, &mut erros);
    match (repo_url, branch, git_user_email, github_token, forget_token, check) {
        (Some(repo_url), Some(branch), Some(git_user_email), Some(github_token), Some(forget_token), Some(check)) if erros.is_empty() => {
            Ok(PedidoConfig { repo_url, branch, git_user_email, github_token, forget_token, check })
        }
        _ => Err(erros),
    }
}

/// Autorização do Git no ambiente: o token não aparece na linha de comando nem nos erros.
fn ambiente_git(token: &str) -> Vec<(String, String)> {
    let mut env = vec![("GIT_TERMINAL_PROMPT".into(), "0".into()), ("LC_ALL".into(), "C".into())];
    if !token.is_empty() {
        let basic = base64::engine::general_purpose::STANDARD.encode(format!("x-access-token:{token}"));
        env.push(("GIT_CONFIG_COUNT".into(), "1".into()));
        env.push(("GIT_CONFIG_KEY_0".into(), "http.extraHeader".into()));
        env.push(("GIT_CONFIG_VALUE_0".into(), format!("Authorization: Basic {basic}")));
    }
    env
}

/// infra_apply.can_push(): a primeira requisição de um push diz se o token grava. None: não deu para saber.
async fn pode_gravar(url: &str, token: &str) -> Option<bool> {
    let cliente = reqwest::Client::builder().timeout(Duration::from_secs(15)).build().ok()?;
    let r = cliente
        .get(format!("{}/info/refs", url.trim_end_matches('/')))
        .query(&[("service", "git-receive-pack")])
        .basic_auth("x-access-token", Some(token))
        .send()
        .await
        .ok()?;
    match r.status().as_u16() {
        200 => Some(true),
        401 | 403 | 404 => Some(false),
        _ => None,
    }
}

/// Como o Python decide a saída do `git ls-remote`, sem rede (testável).
pub enum Consulta {
    Aviso(String),
    Recusado(String),
    Heads(Vec<String>),
}

pub fn avalia_ls_remote(sucesso: bool, stdout: &str, stderr: &str, tem_token: bool) -> Consulta {
    const SEM_CONSULTA: &str = "Não foi possível consultar o repositório agora. Confira a URL e o token depois.";
    if !sucesso {
        let recusou = re(r"(?i)Authentication failed|could not read Username|not found|error: 40[134]").is_match(stderr);
        if !recusou {
            return Consulta::Aviso(SEM_CONSULTA.into());
        }
        if tem_token {
            return Consulta::Recusado("O repositório não foi encontrado ou o token não tem acesso a ele. Confira a URL e o token.".into());
        }
        return Consulta::Aviso("O repositório não existe ou é privado. Sem token, o painel não consegue acessá-lo.".into());
    }
    Consulta::Heads(
        stdout
            .lines()
            .filter_map(|l| l.split_once("refs/heads/").map(|(_, h)| h.to_string()))
            .collect(),
    )
}

/// infra_apply.check_repo(): aviso (vazio se tudo certo) ou Err com o motivo da recusa (400).
async fn confere_repo(url: &str, branch: &str, token: &str) -> Result<String, String> {
    const SEM_CONSULTA: &str = "Não foi possível consultar o repositório agora. Confira a URL e o token depois.";
    let mut cmd = tokio::process::Command::new("git");
    cmd.args(["ls-remote", "--heads", "--", url]).envs(ambiente_git(token)).kill_on_drop(true);
    let saida = match tokio::time::timeout(Duration::from_secs(20), cmd.output()).await {
        Ok(Ok(s)) => s,
        _ => return Ok(SEM_CONSULTA.into()),
    };
    let stdout = String::from_utf8_lossy(&saida.stdout);
    let stderr = String::from_utf8_lossy(&saida.stderr);
    let heads = match avalia_ls_remote(saida.status.success(), &stdout, &stderr, !token.is_empty()) {
        Consulta::Aviso(a) => return Ok(a),
        Consulta::Recusado(m) => return Err(m),
        Consulta::Heads(h) => h,
    };
    let mut aviso_gravar = String::new();
    if !token.is_empty() {
        match pode_gravar(url, token).await {
            Some(false) => return Err(format!("O token lê o repositório, mas não pode publicar apps. {AJUDA_TOKEN_GRAVAR}")),
            None => aviso_gravar = "Não foi possível conferir se o token pode gravar no repositório.".into(),
            Some(true) => {}
        }
    }
    if !heads.is_empty() && !heads.iter().any(|h| h == branch) {
        return Ok(format!("A branch {branch} ainda não existe no repositório. Ela será criada na primeira publicação."));
    }
    if token.is_empty() {
        return Ok("Sem token, o painel lê o repositório público, mas não publica apps.".into());
    }
    Ok(aviso_gravar)
}

pub async fn config(Extension(user): Extension<SessionUser>, Json(corpo): Json<Value>) -> Response {
    let pedido = match le_pedido_config(&corpo) {
        Ok(p) => p,
        Err(e) => return erro_422(e),
    };
    if let Err(r) = admin(&user) {
        return r;
    }
    let repo = pedido.repo_url.trim().to_string();
    if !url_repo_valida(&repo) {
        return crate::err(StatusCode::BAD_REQUEST, "Informe a URL HTTPS do repositório.");
    }
    let branch = Some(pedido.branch.trim()).filter(|b| !b.is_empty()).unwrap_or("main").to_string();
    if !branch_valida(&branch) {
        return crate::err(StatusCode::BAD_REQUEST, "Branch inválida.");
    }
    let email = pedido.git_user_email.trim().to_string();
    if !email.is_empty() && !email_valido(&email) {
        return crate::err(StatusCode::BAD_REQUEST, "E-mail dos commits inválido.");
    }
    let mut valores: Vec<(&str, String)> = vec![("repo_url", repo.clone()), ("branch", branch.clone()), ("git_user_email", email)];
    let token = pedido.github_token.trim().to_string();
    if !token.is_empty() {
        if !token_valido(&token) {
            return crate::err(StatusCode::BAD_REQUEST, "Token do GitHub inválido: há espaços ou caracteres que não fazem parte dele.");
        }
        valores.push(("github_token", token.clone()));
    }
    let Ok(mut salvo) = setup_config_leitura::todas().await else {
        eprintln!("[setup] erro no banco de configuração");
        return crate::err(StatusCode::SERVICE_UNAVAILABLE, BANCO_FORA);
    };
    let repo_salvo = salvo.get("repo_url").cloned().unwrap_or_default();
    if pedido.forget_token && token.is_empty() && !mesmo_host(&repo, &repo_salvo) {
        // Voltou no assistente e trocou de servidor Git: a etapa seguinte pede o token novo.
        salvo.insert("github_token".into(), String::new());
        valores.push(("github_token", String::new()));
    }
    let token_salvo = salvo.get("github_token").cloned().unwrap_or_default();
    if token.is_empty() && !token_salvo.is_empty() && !mesmo_host(&repo, &repo_salvo) {
        return crate::err(StatusCode::BAD_REQUEST, "O token salvo é de outro servidor. Informe o token deste repositório.");
    }
    let mut aviso = String::new();
    if pedido.check {
        let usar = if token.is_empty() { token_salvo.as_str() } else { token.as_str() };
        match confere_repo(&repo, &branch, usar).await {
            Ok(a) => aviso = a,
            Err(m) => return crate::err(StatusCode::BAD_REQUEST, m),
        }
    }
    if grava_config(&valores).await.is_err() {
        eprintln!("[setup] erro no banco de configuração");
        return crate::err(StatusCode::SERVICE_UNAVAILABLE, BANCO_FORA);
    }
    registra("configuração do repositório salva");
    let mut out = status().await;
    out.insert("warning".into(), json!(aviso));
    Json(Value::Object(out)).into_response()
}

// ---- POST /api/setup/domain ----

struct PedidoDominio {
    domain: String,
    cloudflare_tunnel_token: String,
    exposure: String,
    acme_email: String,
}

fn le_pedido_dominio(corpo: &Value) -> Result<PedidoDominio, validacao::Erros> {
    let obj = validacao::objeto(corpo)?;
    let pai = [json!("body")];
    let mut erros = Vec::new();
    let domain = validacao::texto(obj, &pai, "domain", None, Some(""), &mut erros);
    let token = validacao::texto(obj, &pai, "cloudflare_tunnel_token", None, Some(""), &mut erros);
    let exposure = validacao::texto(obj, &pai, "exposure", None, Some("tunnel"), &mut erros);
    let acme_email = validacao::texto(obj, &pai, "acme_email", None, Some(""), &mut erros);
    match (domain, token, exposure, acme_email) {
        (Some(domain), Some(cloudflare_tunnel_token), Some(exposure), Some(acme_email)) if erros.is_empty() => {
            Ok(PedidoDominio { domain, cloudflare_tunnel_token, exposure, acme_email })
        }
        _ => Err(erros),
    }
}

pub async fn dominio(Extension(user): Extension<SessionUser>, Json(corpo): Json<Value>) -> Response {
    let pedido = match le_pedido_dominio(&corpo) {
        Ok(p) => p,
        Err(e) => return erro_422(e),
    };
    if let Err(r) = admin(&user) {
        return r;
    }
    let dominio = pedido.domain.trim().to_lowercase();
    if dominio.is_empty() {
        let vazio = vec![
            ("domain", String::new()),
            ("exposure", "local".to_string()),
            ("cloudflare_tunnel_token", String::new()),
            ("acme_email", String::new()),
        ];
        if grava_config(&vazio).await.is_err() {
            eprintln!("[setup] erro no banco de configuração");
            return crate::err(StatusCode::SERVICE_UNAVAILABLE, BANCO_FORA);
        }
        desliga_tunel_do_assistente().await;
        registra("acesso só pelo IP, sem domínio");
        return Json(Value::Object(status().await)).into_response();
    }
    if !dominio_valido(&dominio) {
        return crate::err(StatusCode::BAD_REQUEST, "Informe um domínio válido, como exemplo.com, ou deixe em branco.");
    }
    let exposicao = pedido.exposure.trim().to_lowercase();
    if exposicao != "tunnel" && exposicao != "direct" {
        return crate::err(StatusCode::BAD_REQUEST, "Escolha tunnel ou direct para a exposição.");
    }
    let mut valores: Vec<(&str, String)> = vec![("domain", dominio), ("exposure", exposicao.clone())];
    if exposicao == "tunnel" {
        match token_do_tunel(&pedido.cloudflare_tunnel_token) {
            Ok(t) if !t.is_empty() => valores.push(("cloudflare_tunnel_token", t)),
            Ok(_) => {}
            Err(m) => return crate::err(StatusCode::BAD_REQUEST, m),
        }
    } else {
        // Modo direto não usa token: limpa um eventual token salvo antes.
        valores.push(("cloudflare_tunnel_token", String::new()));
        let email = pedido.acme_email.trim().to_string();
        if !email.is_empty() && !email_valido(&email) {
            return crate::err(StatusCode::BAD_REQUEST, "E-mail do certificado inválido.");
        }
        valores.push(("acme_email", email));
    }
    if grava_config(&valores).await.is_err() {
        eprintln!("[setup] erro no banco de configuração");
        return crate::err(StatusCode::SERVICE_UNAVAILABLE, BANCO_FORA);
    }
    if exposicao == "direct" {
        desliga_tunel_do_assistente().await;
    }
    registra("domínio salvo");
    Json(Value::Object(status().await)).into_response()
}

#[cfg(test)]
mod testes {
    use super::*;

    fn b64(s: &str) -> String {
        base64::engine::general_purpose::STANDARD_NO_PAD.encode(s)
    }

    #[test]
    fn token_do_tunel_como_o_python() {
        let bom = b64(r#"{"a":"conta","t":"tunel","s":"segredo-falso"}"#);
        assert_eq!(token_do_tunel(&bom).unwrap(), bom);
        assert_eq!(token_do_tunel(&format!("cloudflared service install {bom}")).unwrap(), bom);
        assert_eq!(token_do_tunel("   ").unwrap(), "");
        assert!(token_do_tunel(&b64(r#"{"a":"conta","t":"","s":"x"}"#)).is_err());
        assert!(token_do_tunel(&b64("[1,2]")).is_err());
        assert!(token_do_tunel("não-é-base64!").is_err());
    }

    #[test]
    fn dominio_e_emails() {
        assert!(dominio_valido("exemplo.com"));
        assert!(dominio_valido("a.b.co"));
        assert!(!dominio_valido("a.b"));
        assert!(!dominio_valido("exemplo"));
        assert!(!dominio_valido("-x.com"));
        assert!(!dominio_valido(&format!("{}.com", "a".repeat(64))));
        assert!(email_valido("ci@example.invalid"));
        assert!(!email_valido("ci@exemplo"));
        assert!(!email_valido("c i@ex.com"));
    }

    #[test]
    fn url_token_e_branch() {
        assert!(url_repo_valida("https://github.com/x/y.git"));
        assert!(!url_repo_valida("http://github.com/x/y"));
        assert!(!url_repo_valida("https://github.com/x y"));
        assert!(token_valido("ghp_abc123"));
        assert!(!token_valido("ghp abc"));
        assert!(branch_valida("feature/x-1"));
        assert!(!branch_valida("a b"));
    }

    #[test]
    fn mesmo_host_como_same_host() {
        assert!(mesmo_host("https://GitHub.com/a", "https://github.com/b"));
        assert!(!mesmo_host("https://github.com/a", "https://gitlab.com/a"));
        assert!(!mesmo_host("https://github.com/a", ""));
        assert!(!mesmo_host("https://github.com/a", "http://github.com/a"));
    }

    #[test]
    fn saida_do_ls_remote() {
        assert!(matches!(avalia_ls_remote(false, "", "fatal: Authentication failed", true), Consulta::Recusado(_)));
        assert!(matches!(avalia_ls_remote(false, "", "fatal: repository not found", false), Consulta::Aviso(a) if a.contains("privado")));
        assert!(matches!(avalia_ls_remote(false, "", "Could not resolve host", true), Consulta::Aviso(a) if a.contains("consultar")));
        match avalia_ls_remote(true, "abc\trefs/heads/main\ndef\trefs/heads/dev\n", "", false) {
            Consulta::Heads(h) => assert_eq!(h, vec!["main", "dev"]),
            _ => panic!("esperava heads"),
        }
    }
}
