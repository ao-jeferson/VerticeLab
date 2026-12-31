//! Discos WebDAV: autenticação Basic por compartilhamento, igual a app/file_shares.authenticate.
//! Lê o mesmo file-shares.json do Python. Só o hash fica no arquivo; a senha nunca vai para log.

#![allow(dead_code)]

use crate::files_rules;
use base64::Engine;
use serde::Deserialize;
use sha2::Sha256;
use std::path::Path;
use subtle::ConstantTimeEq;

#[derive(Debug, Clone, Deserialize)]
pub struct Compartilhamento {
    pub name: String,
    pub kind: String,
    pub enabled: bool,
    pub path: String,
    pub username: String,
    pub password_hash: String,
    #[serde(default)]
    pub read_only: bool,
}

/// Confere a senha com o formato do Python: pbkdf2$<sal b64>$<digest b64>, sha256, 200 mil rodadas.
pub fn confere_senha(senha: &str, guardado: &str) -> bool {
    let partes: Vec<&str> = guardado.split('$').collect();
    if partes.len() != 3 || partes[0] != "pbkdf2" {
        return false;
    }
    let (Ok(sal), Ok(esperado)) = (
        base64::engine::general_purpose::STANDARD.decode(partes[1]),
        base64::engine::general_purpose::STANDARD.decode(partes[2]),
    ) else {
        return false;
    };
    let mut saida = vec![0u8; esperado.len()];
    pbkdf2::pbkdf2_hmac::<Sha256>(senha.as_bytes(), &sal, 200_000, &mut saida);
    saida.ct_eq(&esperado).into()
}

/// Lê o cabeçalho Authorization: Basic. Devolve (usuário, senha), ou None se não for Basic válido.
pub fn credenciais_basic(cabecalho: &str) -> Option<(String, String)> {
    let codigo = cabecalho.strip_prefix("Basic ")?;
    let bruto = base64::engine::general_purpose::STANDARD.decode(codigo).ok()?;
    let texto = String::from_utf8(bruto).ok()?;
    let (usuario, senha) = texto.split_once(':')?;
    Some((usuario.to_string(), senha.to_string()))
}

/// Lê os compartilhamentos do arquivo do Python. Arquivo ausente vale como lista vazia.
pub fn le_compartilhamentos(dir_dados: &Path) -> Vec<Compartilhamento> {
    std::fs::read_to_string(dir_dados.join("file-shares.json"))
        .ok()
        .and_then(|t| serde_json::from_str(&t).ok())
        .unwrap_or_default()
}

/// Igual a file_shares.authenticate: nome, tipo webdav, ligado, usuário e senha, e a pasta ainda liberada.
pub fn autentica(
    lista: &[Compartilhamento],
    nome: &str,
    usuario: &str,
    senha: &str,
    raizes: &[String],
    extra: &[String],
) -> Option<Compartilhamento> {
    let share = lista.iter().find(|s| s.name == nome && s.kind == "webdav" && s.enabled)?;
    if share.username != usuario || !confere_senha(senha, &share.password_hash) {
        return None;
    }
    files_rules::allowed(&share.path, raizes, extra, false).ok()?;
    Some(share.clone())
}

#[cfg(test)]
mod tests {
    use super::*;

    // Gerado pelo app/file_shares.py::_hash com a senha "senha-teste-123" e sal fixo, para provar paridade.
    const HASH_PYTHON: &str = "pbkdf2$MDEyMzQ1Njc4OWFiY2RlZg==$RtGJXBbETTflm8bICydtRySxrQHvWQ3VRENKHYrpheY=";

    fn share(senha_hash: &str, ligado: bool) -> Compartilhamento {
        Compartilhamento {
            name: "fotos".into(),
            kind: "webdav".into(),
            enabled: ligado,
            path: "/srv/stacks/fotos".into(),
            username: "ana".into(),
            password_hash: senha_hash.into(),
            read_only: true,
        }
    }

    fn raizes() -> Vec<String> {
        vec!["/srv/stacks".into()]
    }

    #[test]
    fn senha_confere_com_o_hash_do_python() {
        assert!(confere_senha("senha-teste-123", HASH_PYTHON));
        assert!(!confere_senha("senha-errada", HASH_PYTHON));
        assert!(!confere_senha("x", "md5$a$b"));
    }

    #[test]
    fn basic_separa_usuario_e_senha() {
        let cab = format!("Basic {}", base64::engine::general_purpose::STANDARD.encode("ana:senha-teste-123"));
        assert_eq!(credenciais_basic(&cab), Some(("ana".into(), "senha-teste-123".into())));
        assert_eq!(credenciais_basic("Bearer x"), None);
    }

    #[test]
    fn autentica_so_com_usuario_senha_ligado_e_pasta_liberada() {
        let lista = vec![share(HASH_PYTHON, true)];
        assert!(autentica(&lista, "fotos", "ana", "senha-teste-123", &raizes(), &[]).is_some());
        assert!(autentica(&lista, "fotos", "ana", "errada", &raizes(), &[]).is_none());
        assert!(autentica(&lista, "fotos", "outro", "senha-teste-123", &raizes(), &[]).is_none());
        let desligado = vec![share(HASH_PYTHON, false)];
        assert!(autentica(&desligado, "fotos", "ana", "senha-teste-123", &raizes(), &[]).is_none());
        // A pasta saiu das liberadas: o disco fecha mesmo com senha certa.
        assert!(autentica(&lista, "fotos", "ana", "senha-teste-123", &["/opt/outra".into()], &[]).is_none());
    }
}
