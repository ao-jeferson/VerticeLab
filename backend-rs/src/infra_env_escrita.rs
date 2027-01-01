//! Escrita do infra/.env pela tela de Configurações, igual a app/main.py env_update() e
//! env_history_move(), com o histórico de app/config_history.py (before_change, record_change, move)
//! e o espelho sem segredo no Git (_mirror_env_to_git).
//!
//! Segredo nunca vai para log, histórico de atividade nem Git: só o nome da variável aparece.

use axum::{extract::Path as Caminho, http::StatusCode, response::{IntoResponse, Response}, Extension, Json};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::Command;

use crate::{auth::SessionUser, infra_env, validacao};

const TRAVADAS: [&str; 2] = ["VERTICELAB_INSTALLED_AT", "VERTICELAB_HOST_INFRA"];

fn dados() -> PathBuf {
    PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()))
}

fn pasta_historico() -> PathBuf {
    dados().join("env-history")
}

/// Linhas como str.splitlines() do Python para \n, \r\n e \r.
fn linhas(texto: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let mut resto = texto;
    while !resto.is_empty() {
        match resto.find(['\n', '\r']) {
            Some(i) => {
                out.push(&resto[..i]);
                let pula = if resto[i..].starts_with("\r\n") { 2 } else { 1 };
                resto = &resto[i + pula..];
            }
            None => {
                out.push(resto);
                break;
            }
        }
    }
    out
}

/// Arquivo novo com permissão 600, gravado ao lado e trocado de uma vez (O_EXCL, como o Python).
fn grava_atomico(path: &Path, tmp: &Path, conteudo: &str) -> std::io::Result<()> {
    use std::io::Write;
    use std::os::unix::fs::OpenOptionsExt;
    let _ = std::fs::remove_file(tmp);
    let mut fh = std::fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(tmp)?;
    fh.write_all(conteudo.as_bytes())?;
    fh.sync_all()?;
    drop(fh);
    std::fs::rename(tmp, path)
}

/// Texto do infra/.env com a chave trocada, igual a admin_sync.write_setting(): a linha antiga
/// sai e a nova vai para o fim; valor vazio só remove.
pub fn texto_com_chave(texto: &str, chave: &str, valor: &str) -> String {
    let mut saida: Vec<String> = linhas(texto)
        .into_iter()
        .filter(|l| !(l.contains('=') && !l.trim_start().starts_with('#') && l.split_once('=').map(|(k, _)| k.trim()) == Some(chave)))
        .map(str::to_string)
        .collect();
    if !valor.is_empty() {
        saida.push(format!("{chave}={valor}"));
    }
    saida.join("\n") + "\n"
}

fn le_env(path: &Path) -> std::io::Result<String> {
    match std::fs::read_to_string(path) {
        Ok(t) => Ok(t),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(String::new()),
        Err(e) => Err(e),
    }
}

/// admin_sync.write_setting(): grava uma chave no infra/.env. Valor vazio remove a linha.
pub fn grava_setting(chave: &str, valor: &str) -> Result<(), String> {
    const ERRO: &str = "Não foi possível gravar o infra/.env.";
    let path = infra_env::caminho()?;
    let texto = le_env(&path).map_err(|_| ERRO.to_string())?;
    grava_atomico(&path, &path.with_file_name(".env.env.tmp"), &texto_com_chave(&texto, chave, valor)).map_err(|_| ERRO.to_string())
}

// ---- Histórico (app/config_history.py) ----

fn carrega_indice() -> Value {
    std::fs::read_to_string(pasta_historico().join("index.json"))
        .ok()
        .and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .unwrap_or_else(|| json!({"versions": [], "current": null}))
}

fn salva_indice(indice: &Value) -> std::io::Result<()> {
    use std::io::Write;
    use std::os::unix::fs::OpenOptionsExt;
    let pasta = pasta_historico();
    std::fs::create_dir_all(&pasta)?;
    let tmp = pasta.join("index.tmp");
    let mut fh = std::fs::OpenOptions::new().write(true).create(true).truncate(true).mode(0o600).open(&tmp)?;
    fh.write_all(json_python(indice).as_bytes())?;
    drop(fh);
    std::fs::rename(tmp, pasta.join("index.json"))
}

/// json.dump(..., ensure_ascii=False, indent=2) do Python: o mesmo arquivo, lido pelos dois lados.
pub fn json_python(v: &Value) -> String {
    // Reconstrói o JSON com ordem garantida (versions antes de current) e indentação certa.
    use std::fmt::Write as FmtWrite;
    let mut out = String::new();
    writeln!(&mut out, "{{").unwrap();
    let mut first = true;
    if let Some(versions) = v.get("versions") {
        if !first {
            writeln!(&mut out, ",").unwrap();
        }
        write!(&mut out, "  \"versions\": ").unwrap();
        let json_str = serde_json::to_string_pretty(versions).expect("JSON em memória");
        for (i, line) in json_str.lines().enumerate() {
            if i > 0 {
                writeln!(&mut out).unwrap();
                write!(&mut out, "  {}", line).unwrap();
            } else {
                write!(&mut out, "{}", line).unwrap();
            }
        }
        first = false;
    }
    if let Some(current) = v.get("current") {
        if !first {
            writeln!(&mut out, ",").unwrap();
        }
        write!(&mut out, "  \"current\": {}", serde_json::to_string(current).expect("JSON em memória")).unwrap();
        first = false;
    }
    writeln!(&mut out).unwrap();
    write!(&mut out, "}}").unwrap();
    out
}

fn versoes(indice: &Value) -> Vec<Value> {
    indice.get("versions").and_then(Value::as_array).cloned().unwrap_or_default()
}

fn atual(indice: &Value) -> Option<String> {
    indice.get("current").and_then(Value::as_str).map(str::to_string)
}

fn arquivo_versao(id: &str) -> PathBuf {
    pasta_historico().join(format!("{id}.env"))
}

fn novo_id() -> String {
    use rand::Rng;
    let mut r = rand::thread_rng();
    (0..12).map(|_| char::from_digit(r.gen_range(0..16), 16).unwrap_or('0')).collect()
}

fn agora() -> String {
    chrono::Local::now().format("%Y-%m-%dT%H:%M:%S%z").to_string()
}

fn grava_versao(id: &str, conteudo: &str) -> std::io::Result<()> {
    use std::io::Write;
    use std::os::unix::fs::OpenOptionsExt;
    std::fs::create_dir_all(pasta_historico())?;
    let mut fh = std::fs::OpenOptions::new().write(true).create(true).truncate(true).mode(0o600).open(arquivo_versao(id))?;
    fh.write_all(conteudo.as_bytes())
}

fn env_atual() -> String {
    infra_env::caminho().ok().and_then(|p| std::fs::read_to_string(p).ok()).unwrap_or_default()
}

/// config_history.before_change(): a primeira alteração guarda antes o estado de instalação.
pub fn antes_de_alterar(ator: &str) -> std::io::Result<()> {
    let mut indice = carrega_indice();
    if !versoes(&indice).is_empty() {
        return Ok(());
    }
    let conteudo = env_atual();
    if conteudo.is_empty() {
        return Ok(());
    }
    let id = novo_id();
    grava_versao(&id, &conteudo)?;
    let mut lista = versoes(&indice);
    lista.push(json!({"id": id, "at": agora(), "actor": ator, "note": "Valores de instalação"}));
    indice["versions"] = Value::Array(lista);
    indice["current"] = json!(id);
    salva_indice(&indice)
}

/// config_history.record_change(): versão nova; as posteriores à atual são descartadas.
pub fn registra_alteracao(ator: &str, nota: &str) -> std::io::Result<()> {
    let conteudo = env_atual();
    let mut indice = carrega_indice();
    let mut lista = versoes(&indice);
    if let Some(cur) = atual(&indice) {
        let pos = lista
            .iter()
            .position(|v| v.get("id").and_then(Value::as_str) == Some(cur.as_str()))
            .unwrap_or(lista.len().saturating_sub(1));
        lista.truncate(pos + 1);
        indice["versions"] = Value::Array(lista.clone());
        if std::fs::read_to_string(arquivo_versao(&cur))? == conteudo {
            return Ok(());
        }
    }
    let id = novo_id();
    grava_versao(&id, &conteudo)?;
    lista.push(json!({"id": id, "at": agora(), "actor": ator, "note": nota}));
    indice["versions"] = Value::Array(lista);
    indice["current"] = json!(id);
    salva_indice(&indice)
}

pub enum FalhaMover {
    SemVersao,
    Io,
}

/// config_history.move(): volta ou avança uma versão e grava o arquivo dela no infra/.env.
pub fn move_versao(direcao: &str) -> Result<Value, FalhaMover> {
    let mut indice = carrega_indice();
    let lista = versoes(&indice);
    let cur = atual(&indice);
    let pos = lista
        .iter()
        .position(|v| cur.is_some() && v.get("id").and_then(Value::as_str) == cur.as_deref())
        .map(|p| p as i64)
        .unwrap_or(-1);
    let alvo = if direcao == "back" { pos - 1 } else { pos + 1 };
    if pos < 0 || alvo < 0 || alvo >= lista.len() as i64 {
        return Err(FalhaMover::SemVersao);
    }
    let versao = lista[alvo as usize].clone();
    let id = versao.get("id").and_then(Value::as_str).unwrap_or_default().to_string();
    let conteudo = std::fs::read_to_string(arquivo_versao(&id)).map_err(|_| FalhaMover::Io)?;
    let path = infra_env::caminho().map_err(|_| FalhaMover::Io)?;
    grava_atomico(&path, &path.with_file_name(".env.env.tmp"), &conteudo).map_err(|_| FalhaMover::Io)?;
    indice["current"] = json!(id);
    salva_indice(&indice).map_err(|_| FalhaMover::Io)?;
    Ok(versao)
}

// ---- Espelho no Git (_mirror_env_to_git) ----

fn repo_dir() -> PathBuf {
    PathBuf::from("/tmp/verticelab-gitops")
}

/// Conteúdo de infra/variaveis.env: só variáveis sem segredo e não travadas.
pub fn texto_espelho(valores: &BTreeMap<String, String>) -> String {
    let linhas: Vec<String> = valores
        .iter()
        .filter(|(k, _)| !TRAVADAS.contains(&k.as_str()) && !infra_env::e_segredo(k))
        .map(|(k, v)| format!("{k}={v}"))
        .collect();
    format!("# Variáveis do infra/.env sem segredos. Senhas e tokens ficam só no servidor.\n{}\n", linhas.join("\n"))
}

/// Erro do Git sem a URL com token, como _run_git() do Python.
fn git(args: &[&str], repo: &Path) -> Result<String, String> {
    let saida = Command::new("git").args(args).current_dir(repo).output().map_err(|e| format!("Erro Git: {e}"))?;
    if !saida.status.success() {
        let erro = String::from_utf8_lossy(&saida.stderr).trim().to_string();
        let limpo = regex::Regex::new(r"//[^@/\s]+@").expect("regex").replace_all(&erro, "//").to_string();
        return Err(format!("Erro Git: {limpo}"));
    }
    Ok(String::from_utf8_lossy(&saida.stdout).trim().to_string())
}

fn commit_e_push(repo: &Path, mensagem: &str) -> Result<(), String> {
    let head = Command::new("git").args(["rev-parse", "--verify", "-q", "HEAD"]).current_dir(repo).output();
    let nome = std::env::var("GIT_USER_NAME").unwrap_or_else(|_| "VerticeLab".into());
    let email = std::env::var("GIT_USER_EMAIL").unwrap_or_else(|_| "verticelab@localhost".into());
    let branch = std::env::var("GIT_BRANCH").unwrap_or_else(|_| "main".into());
    let envio = git(&["config", "user.name", &nome], repo)
        .and_then(|_| git(&["config", "user.email", &email], repo))
        .and_then(|_| git(&["commit", "-m", mensagem], repo))
        .and_then(|_| git(&["push", "origin", &branch], repo));
    let Err(erro) = envio else { return Ok(()) };
    match head {
        Ok(h) if h.status.success() => {
            let id = String::from_utf8_lossy(&h.stdout).trim().to_string();
            git(&["reset", "--hard", &id], repo)?;
        }
        _ => {
            let _ = std::fs::remove_dir_all(repo);
        }
    }
    if regex::Regex::new(r"(?i)40[13]|denied|not granted|Authentication failed").expect("regex").is_match(&erro) {
        return Err(format!("Nada foi publicado: o repositório recusou o envio. {}", crate::setup_escrita::AJUDA_TOKEN_GRAVAR));
    }
    Err(format!("Nada foi publicado. {erro}"))
}

/// Espelha as variáveis sem segredo no repositório de apps. Só se o clone existir, como o Python.
/// Falha não desfaz a gravação no infra/.env: vira linha no histórico de atividade.
fn espelha_no_git(mensagem: &str) {
    let repo = repo_dir();
    if !repo.join(".git").exists() {
        return;
    }
    let valores = infra_env::le_pares(&env_atual());
    let resultado = (|| {
        let alvo = repo.join("infra").join("variaveis.env");
        std::fs::create_dir_all(repo.join("infra")).map_err(|e| e.to_string())?;
        std::fs::write(&alvo, texto_espelho(&valores)).map_err(|e| e.to_string())?;
        git(&["add", "infra/variaveis.env"], &repo)?;
        let sem_mudanca = Command::new("git").args(["diff", "--cached", "--quiet"]).current_dir(&repo).status().map(|s| s.success()).unwrap_or(false);
        if sem_mudanca {
            return Ok(());
        }
        commit_e_push(&repo, mensagem)
    })();
    if let Err(motivo) = resultado {
        registra(&format!("variáveis não gravadas no Git: {motivo}"));
    }
}

fn registra(detalhe: &str) {
    if let Err(e) = crate::historico_atividade::registra(&dados(), "configuração", detalhe) {
        eprintln!("[historico] não gravou configuração: {e}");
    }
}

// ---- Rotas ----

fn chave_valida(chave: &str) -> bool {
    // ENV_KEY_RE do Python; o `$` dele aceita uma quebra de linha no fim.
    let sem_fim = chave.strip_suffix('\n').unwrap_or(chave);
    regex::Regex::new(r"^[A-Z][A-Z0-9_]{1,63}$").expect("regex").is_match(sem_fim)
}

/// PUT /api/env/{key}: troca o valor de uma variável que já existe no infra/.env.
pub async fn altera(Extension(user): Extension<SessionUser>, Caminho(chave): Caminho<String>, Json(corpo): Json<Value>) -> Response {
    let mut erros = Vec::new();
    let valor = match validacao::objeto(&corpo) {
        Ok(obj) => validacao::texto(obj, &[json!("body")], "value", None, None, &mut erros),
        Err(e) => {
            erros.extend(e);
            None
        }
    };
    let Some(valor) = valor.filter(|_| erros.is_empty()) else {
        let (status, corpo) = validacao::resposta(erros);
        return (status, Json(corpo)).into_response();
    };
    if !user.is_admin {
        return crate::err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    tokio::task::spawn_blocking(move || altera_bloqueante(&user.username, &chave, &valor))
        .await
        .unwrap_or_else(|_| crate::erro_interno_fastapi())
}

fn altera_bloqueante(ator: &str, chave: &str, valor: &str) -> Response {
    if TRAVADAS.contains(&chave) || !chave_valida(chave) {
        return crate::err(StatusCode::BAD_REQUEST, "Variável não editável.");
    }
    let Ok(path) = infra_env::caminho() else { return crate::erro_interno_fastapi() };
    let Ok(texto) = le_env(&path) else { return crate::erro_interno_fastapi() };
    if !infra_env::le_pares(&texto).contains_key(chave) {
        return crate::err(StatusCode::NOT_FOUND, "Variável não encontrada no infra/.env.");
    }
    let valor = valor.trim();
    if valor.contains('\n') || valor.contains('\r') {
        return crate::err(StatusCode::BAD_REQUEST, "O valor não pode ter quebra de linha.");
    }
    if infra_env::e_segredo(chave) && valor.is_empty() {
        return Json(json!({"status": "ok", "message": "Valor mantido."})).into_response();
    }
    if antes_de_alterar(ator).is_err() || grava_setting(chave, valor).is_err() || registra_alteracao(ator, &format!("{chave} alterada")).is_err() {
        eprintln!("[configuração] variável {chave} não gravada");
        return crate::erro_interno_fastapi();
    }
    registra(&format!("variável {chave} alterada (valor não registrado)"));
    espelha_no_git(&format!("Variável {chave} alterada no infra/.env"));
    Json(json!({"status": "ok", "message": format!("{chave} salva. Reinicie o serviço para aplicar.")})).into_response()
}

/// POST /api/env/history/{direction}: volta (back) ou avança (forward) uma versão do infra/.env.
pub async fn move_rota(Extension(user): Extension<SessionUser>, Caminho(direcao): Caminho<String>) -> Response {
    if !user.is_admin {
        return crate::err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto.");
    }
    if direcao != "back" && direcao != "forward" {
        return crate::err(StatusCode::BAD_REQUEST, "Use back ou forward.");
    }
    tokio::task::spawn_blocking(move || {
        let versao = match move_versao(&direcao) {
            Ok(v) => v,
            Err(FalhaMover::SemVersao) => return crate::err(StatusCode::CONFLICT, "Não há versão para este lado."),
            Err(FalhaMover::Io) => return crate::erro_interno_fastapi(),
        };
        let id = versao.get("id").and_then(Value::as_str).unwrap_or_default();
        let verbo = if direcao == "back" { "voltou" } else { "avançou" };
        registra(&format!("infra/.env {verbo} para a versão {id}"));
        espelha_no_git(&format!("Versão do infra/.env {verbo} para {id}"));
        Json(json!({"status": "ok", "message": "Versão aplicada no infra/.env. Recrie o serviço para aplicar os valores."})).into_response()
    })
    .await
    .unwrap_or_else(|_| crate::erro_interno_fastapi())
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn troca_chave_vai_para_o_fim_e_vazio_remove() {
        let t = "# c\nA=1\nB=2\r\nA=3\n";
        assert_eq!(texto_com_chave(t, "A", "9"), "# c\nB=2\nA=9\n");
        assert_eq!(texto_com_chave(t, "B", ""), "# c\nA=1\nA=3\n");
        assert_eq!(texto_com_chave("", "N", "x"), "N=x\n");
        assert_eq!(texto_com_chave("", "N", ""), "\n");
    }

    #[test]
    fn nome_de_variavel_como_o_python() {
        assert!(chave_valida("TESTE_PUBLICO"));
        assert!(chave_valida("AB\n"));
        assert!(!chave_valida("A"));
        assert!(!chave_valida("teste"));
        assert!(!chave_valida("1AB"));
        assert!(!chave_valida(&format!("A{}", "B".repeat(64))));
    }

    #[test]
    fn espelho_sem_segredo_nem_travada() {
        let mut v = BTreeMap::new();
        v.insert("DOMAIN".to_string(), "ex.com".to_string());
        v.insert("GITHUB_TOKEN".to_string(), "segredo-falso".to_string());
        v.insert("VERTICELAB_INSTALLED_AT".to_string(), "2026".to_string());
        let t = texto_espelho(&v);
        assert!(t.ends_with("\nDOMAIN=ex.com\n"));
        assert!(!t.contains("segredo-falso"));
        assert!(!t.contains("INSTALLED_AT"));
    }

    #[test]
    fn indice_no_formato_do_python() {
        let v = json!({"versions": [{"id": "a", "note": "ação"}], "current": "a"});
        assert_eq!(json_python(&v), "{\n  \"versions\": [\n    {\n      \"id\": \"a\",\n      \"note\": \"ação\"\n    }\n  ],\n  \"current\": \"a\"\n}");
        assert_eq!(json_python(&json!({"versions": []})), "{\n  \"versions\": []\n}");
    }

    #[test]
    fn linhas_como_splitlines() {
        assert_eq!(linhas("a\r\nb\rc\n"), vec!["a", "b", "c"]);
        assert_eq!(linhas("a\n\nb"), vec!["a", "", "b"]);
        assert!(linhas("").is_empty());
    }
}
