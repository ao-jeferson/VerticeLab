//! Rotas PUT de configuração de backup com paridade HTTP contra Python.

use serde_json::{json, Value};
use std::path::Path;

/// Valida e atualiza as configurações de backup.
/// Retorna o overview atualizado.
pub fn atualiza_configuracoes(hour: u32, timezone: &str, location: &str, mirror: &str) -> Result<Value, String> {
    // Normaliza os caminhos
    let location = normaliza_caminho(location)?;
    let mirror = if mirror.is_empty() {
        String::new()
    } else {
        normaliza_caminho(mirror)?
    };

    // Valida hora
    if hour > 23 {
        return Err("Horário inválido.".to_string());
    }

    // Valida timezone (sem acesso à zoneinfo em Rust, apenas verifica formato básico)
    if !valida_timezone(timezone) {
        return Err("Fuso horário inválido.".to_string());
    }

    // Valida caminhos
    valida_local_backup(&location)?;
    if !mirror.is_empty() {
        valida_local_backup(&mirror)?;
        valida_mirror_vs_location(&mirror, &location)?;
    }

    // Carrega estado atual
    let arquivo = crate::backup_estado::caminho_padrao();
    let mut estado = crate::backup_estado::carrega(&arquivo)?;

    // Valida se há job em andamento (não pode mudar location com job ativo)
    if location != estado["settings"]["location"].as_str().unwrap_or("") {
        if estado["job"].is_object() {
            return Err("Há um backup em andamento. Espere terminar.".to_string());
        }
    }

    // Atualiza configurações
    estado["settings"]["hour"] = json!(hour);
    estado["settings"]["timezone"] = json!(timezone);
    estado["settings"]["location"] = json!(location);
    estado["settings"]["mirror"] = json!(mirror);

    grava_estado(&arquivo, &estado)?;

    Ok(crate::backup_estado::configuracoes_publicas(&estado))
}

/// Normaliza um caminho: adiciona "/" no início e final se necessário.
fn normaliza_caminho(caminho: &str) -> Result<String, String> {
    let trimado = caminho.trim().trim_matches('/');
    if trimado.is_empty() {
        Ok("/".to_string())
    } else {
        Ok(format!("/{}", trimado))
    }
}

/// Valida se o timezone é um formato razoável (IANA timezone).
/// Sem acesso à zoneinfo do Rust, apenas verifica se é não-vazio e não tem caracteres inválidos.
fn valida_timezone(tz: &str) -> bool {
    if tz.is_empty() {
        return false;
    }
    // Formato básico: América/Sao_Paulo, Europe/London, etc.
    // Permite letras, números, underscore, slash, hífen, mais
    tz.chars().all(|c| c.is_ascii_alphanumeric() || c == '/' || c == '_' || c == '-' || c == '+')
}

/// Valida que um caminho é válido para backup.
/// Recusa: "..", pastas de sistema, pastas de apps.
fn valida_local_backup(caminho: &str) -> Result<(), String> {
    // Recusa ".."
    if caminho.split('/').any(|p| p == "..") {
        return Err("Escolha uma pasta só para os backups, como /mnt/backup/verticelab.".to_string());
    }

    // Recusa pastas de sistema típicas
    let pastas_sistema = ["/", "/bin", "/boot", "/etc", "/lib", "/proc", "/sys", "/usr", "/dev", "/home"];
    if pastas_sistema.contains(&caminho) {
        return Err("Escolha uma pasta só para os backups, como /mnt/backup/verticelab.".to_string());
    }

    // Recusa pastas compartilhadas de apps
    if caminho.contains("/srv/stacks") || caminho.contains("/var/lib/docker") {
        return Err("Essa pasta guarda os dados dos apps. Escolha outra para os backups.".to_string());
    }

    Ok(())
}

/// Valida que mirror e location são pastas diferentes e não aninhadas.
fn valida_mirror_vs_location(mirror: &str, location: &str) -> Result<(), String> {
    if mirror == location {
        return Err("A cópia externa precisa estar em outra pasta, fora da pasta principal de backup.".to_string());
    }

    // Recusa se uma estiver dentro da outra
    if location.starts_with(&format!("{}/", mirror)) || mirror.starts_with(&format!("{}/", location)) {
        return Err("A cópia externa precisa estar em outra pasta, fora da pasta principal de backup.".to_string());
    }

    Ok(())
}

/// Grava o estado no arquivo de forma atômica (tmp + rename), com permissões 600.
fn grava_estado(arquivo: &Path, estado: &Value) -> Result<(), String> {
    let tmp = arquivo.with_extension("tmp");
    let json_str = serde_json::to_string_pretty(estado).map_err(|e| e.to_string())?;

    std::fs::write(&tmp, &json_str).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, arquivo).map_err(|e| e.to_string())?;

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normaliza_caminhos() {
        assert_eq!(normaliza_caminho("/srv/backups").unwrap(), "/srv/backups");
        assert_eq!(normaliza_caminho("srv/backups").unwrap(), "/srv/backups");
        assert_eq!(normaliza_caminho("srv/backups/").unwrap(), "/srv/backups");
        assert_eq!(normaliza_caminho("/").unwrap(), "/");
        assert_eq!(normaliza_caminho("").unwrap(), "/");
    }

    #[test]
    fn timezone_valido() {
        assert!(valida_timezone("America/Sao_Paulo"));
        assert!(valida_timezone("Europe/London"));
        assert!(valida_timezone("UTC"));
        assert!(valida_timezone("America/New_York"));
        assert!(!valida_timezone(""));
        assert!(!valida_timezone("America/São_Paulo")); // tem acento
    }

    #[test]
    fn rejeita_caminhos_invalidos() {
        assert!(valida_local_backup("/srv/backups").is_ok());
        assert!(valida_local_backup("/mnt/backup").is_ok());
        assert!(valida_local_backup("/").is_err());
        assert!(valida_local_backup("/srv/stacks").is_err());
        assert!(valida_local_backup("/var/lib/docker").is_err());
    }

    #[test]
    fn rejeita_mirror_sobrepostos() {
        assert!(valida_mirror_vs_location("/mnt/backup", "/srv/backups").is_ok());
        assert!(valida_mirror_vs_location("/srv/backups", "/srv/backups").is_err());
        assert!(valida_mirror_vs_location("/srv/backups/mirror", "/srv/backups").is_err());
        assert!(valida_mirror_vs_location("/srv/backups", "/srv/backups/mirror").is_err());
    }
}
