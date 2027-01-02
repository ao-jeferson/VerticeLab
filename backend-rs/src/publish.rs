//! Configuração do Git de apps e do Komodo lida do ambiente na partida. A publicação em si
//! (POST /api/publish) mora em publicar.rs, publicar_arquivos.rs e publicar_escrita.rs.

use std::path::PathBuf;

#[derive(Clone)]
pub struct GitConfig {
    pub repo_url: String,
    pub token: String,
    pub branch: String,
    pub user_name: String,
    pub user_email: String,
    pub repo_dir: PathBuf,
}

#[derive(Clone)]
pub struct KomodoConfig {
    pub url: String,
    pub key: String,
    pub secret: String,
    pub sync_name: String,
}

impl KomodoConfig {
    pub fn configured(&self) -> bool {
        !self.key.is_empty() && !self.secret.is_empty()
    }
}
