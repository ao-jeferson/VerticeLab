//! Chave SSH de importação, igual a GET/PUT/DELETE /api/import/key do Python (app/main.py).
//! O conteúdo da chave nunca volta para a tela nem vai para log: as rotas dizem só se há chave.
//! Caminho: IMPORT_SSH_KEY (o mesmo do Python), padrão /app/data/import_key.

use axum::{http::StatusCode, response::{IntoResponse, Response}, Extension, Json};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};

use crate::{auth::SessionUser, validacao};

/// Tamanho máximo do campo `key` (Field(max_length=16_384) no Python).
const MAX_CHAVE: usize = 16_384;

pub fn caminho() -> PathBuf {
    PathBuf::from(std::env::var("IMPORT_SSH_KEY").unwrap_or_else(|_| "/app/data/import_key".into()))
}

/// A chave, como o Python grava: sem espaço nas pontas e com uma quebra de linha no fim.
/// Erro quando não parece uma chave privada OpenSSH inteira.
pub fn normaliza(chave: &str) -> Result<String, &'static str> {
    let chave = format!("{}\n", chave.trim());
    if !chave.starts_with("-----BEGIN ") || !chave.contains("PRIVATE KEY-----") {
        return Err("Cole a chave privada inteira (começa com -----BEGIN)");
    }
    Ok(chave)
}

/// Escrita atômica com permissão 600, como o Python (arquivo .tmp ao lado, depois rename).
fn grava(path: &Path, conteudo: &str) -> std::io::Result<()> {
    use std::io::Write;
    use std::os::unix::fs::OpenOptionsExt;
    if let Some(pai) = path.parent() {
        std::fs::create_dir_all(pai)?;
    }
    let tmp = path.with_extension("tmp");
    let mut fh = std::fs::OpenOptions::new().write(true).create(true).truncate(true).mode(0o600).open(&tmp)?;
    fh.write_all(conteudo.as_bytes())?;
    fh.sync_all()?;
    drop(fh);
    std::fs::rename(&tmp, path)
}

fn registra(detalhe: &str) {
    let dir = PathBuf::from(std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into()));
    if let Err(e) = crate::historico_atividade::registra(&dir, "importar", detalhe) {
        eprintln!("[historico] não gravou importar: {e}");
    }
}

fn admin(user: &SessionUser) -> Result<(), Response> {
    if user.is_admin {
        Ok(())
    } else {
        Err(crate::err(StatusCode::FORBIDDEN, "Só administradores podem fazer isto."))
    }
}

/// GET /api/import/key: só diz se há chave cadastrada.
pub async fn status(Extension(user): Extension<SessionUser>) -> Response {
    if let Err(r) = admin(&user) {
        return r;
    }
    Json(json!({"configured": caminho().is_file()})).into_response()
}

/// PUT /api/import/key: grava a chave privada. 422 do corpo como o FastAPI, 400 se não for chave.
pub async fn grava_rota(Extension(user): Extension<SessionUser>, Json(corpo): Json<Value>) -> Response {
    let mut erros = Vec::new();
    let chave = match validacao::objeto(&corpo) {
        Ok(obj) => validacao::texto(obj, &[json!("body")], "key", Some(MAX_CHAVE), None, &mut erros),
        Err(e) => {
            erros.extend(e);
            None
        }
    };
    let Some(chave) = chave.filter(|_| erros.is_empty()) else {
        let (status, corpo) = validacao::resposta(erros);
        return (status, Json(corpo)).into_response();
    };
    if let Err(r) = admin(&user) {
        return r;
    }
    let chave = match normaliza(&chave) {
        Ok(c) => c,
        Err(m) => return crate::err(StatusCode::BAD_REQUEST, m),
    };
    if grava(&caminho(), &chave).is_err() {
        eprintln!("[importar] chave SSH não gravada");
        return crate::erro_interno_fastapi();
    }
    registra("chave SSH de importação cadastrada");
    Json(json!({"configured": true})).into_response()
}

/// DELETE /api/import/key: remove a chave (sem erro se já não havia).
pub async fn remove(Extension(user): Extension<SessionUser>) -> Response {
    if let Err(r) = admin(&user) {
        return r;
    }
    match std::fs::remove_file(caminho()) {
        Ok(()) => {}
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
        Err(_) => {
            eprintln!("[importar] chave SSH não removida");
            return crate::erro_interno_fastapi();
        }
    }
    registra("chave SSH de importação removida");
    Json(json!({"configured": false})).into_response()
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn chave_inteira_ganha_quebra_no_fim() {
        let c = normaliza("  -----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----\n\n").unwrap();
        assert!(c.ends_with("-----END OPENSSH PRIVATE KEY-----\n"));
        assert!(c.starts_with("-----BEGIN "));
    }

    #[test]
    fn recusa_o_que_nao_e_chave_privada() {
        assert!(normaliza("ssh-ed25519 AAAA publica").is_err());
        assert!(normaliza("-----BEGIN PUBLIC KEY-----").is_err());
        assert!(normaliza("").is_err());
    }

    #[test]
    fn grava_com_permissao_600_e_sem_sobra() {
        use std::os::unix::fs::PermissionsExt;
        let dir = std::env::temp_dir().join(format!("vl-chave-{}", std::process::id()));
        let path = dir.join("sub").join("import_key");
        grava(&path, "x\n").unwrap();
        assert_eq!(std::fs::read_to_string(&path).unwrap(), "x\n");
        assert_eq!(std::fs::metadata(&path).unwrap().permissions().mode() & 0o777, 0o600);
        assert!(!path.with_extension("tmp").exists());
        std::fs::remove_dir_all(dir).unwrap();
    }
}
