//! GET /api/apps/{nome}/diff, igual a app/main.py::app_diff. Só lê o clone que já existe (não baixa).

use std::path::Path;
use std::process::Command;

use serde_json::{json, Value};

use crate::{apps_versoes::nome_valido, clone_apps};

/// Erros de validação do Query do FastAPI (commit com 7 a 40 caracteres), no mesmo formato.
pub fn valida_commit(commit: Option<&str>) -> Result<(), Value> {
    let Some(texto) = commit else {
        return Err(json!({"detail": [{"type": "missing", "loc": ["query", "commit"], "msg": "Field required", "input": null}]}));
    };
    let tamanho = texto.chars().count();
    if tamanho < 7 {
        return Err(json!({"detail": [{"type": "string_too_short", "loc": ["query", "commit"], "msg": "String should have at least 7 characters", "input": texto, "ctx": {"min_length": 7}}]}));
    }
    if tamanho > 40 {
        return Err(json!({"detail": [{"type": "string_too_long", "loc": ["query", "commit"], "msg": "String should have at most 40 characters", "input": texto, "ctx": {"max_length": 40}}]}));
    }
    Ok(())
}

/// Mesmo que HASH_RE do Python: ^[0-9a-f]{7,40}$
fn hash_valido(commit: &str) -> bool {
    (7..=40).contains(&commit.len()) && commit.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// Tira o usuário e a senha de URLs na mensagem de erro, como o _run_git do Python.
pub(crate) fn redige(texto: &str) -> String {
    let mut saida = String::new();
    let mut resto = texto;
    while let Some(i) = resto.find("//") {
        saida.push_str(&resto[..i + 2]);
        let depois = &resto[i + 2..];
        match depois.find('@') {
            Some(a) if !depois[..a].contains(['/', ' ', '\t', '\n']) && a > 0 => resto = &depois[a + 1..],
            _ => resto = depois,
        }
    }
    saida.push_str(resto);
    saida
}

fn git(repo: &Path, args: &[&str]) -> Result<String, (u16, String)> {
    let saida = Command::new("git").arg("-C").arg(repo).args(args).output().map_err(|e| (500, format!("Erro Git: {e}")))?;
    if !saida.status.success() {
        let erro = String::from_utf8_lossy(&saida.stderr);
        return Err((500, format!("Erro Git: {}", redige(erro.trim()))));
    }
    Ok(String::from_utf8_lossy(&saida.stdout).trim().to_string())
}

/// Resposta de /api/apps/{nome}/diff. `to_apply`: o que mudaria se aquela versão fosse aplicada agora.
pub fn diff(repo: &Path, nome: &str, commit: &str, to_apply: bool) -> Result<Value, (u16, String)> {
    if !nome_valido(nome) || !hash_valido(commit) {
        return Err((400, "Parâmetros inválidos".into()));
    }
    if !clone_apps::pronto(repo) {
        return Err((409, "Repositório GitOps ainda não sincronizado".into()));
    }
    let caminho = format!("{}/{nome}/docker-compose.yml", crate::versao_do_app::APPS_DIR);
    let pasta = format!("{}/{nome}", crate::versao_do_app::APPS_DIR);
    let texto = if to_apply {
        git(repo, &["diff", "HEAD", commit, "--", &caminho])?
    } else {
        git(repo, &["show", "--format=", commit, "--", &pasta])?
    };
    let limitado: String = texto.chars().take(20000).collect();
    Ok(json!({"app": nome, "commit": commit, "diff": limitado}))
}
