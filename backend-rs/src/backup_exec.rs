//! Enfileiramento de backup e restore em Rust, usando a mesma fila compartilhada com o Python.
//! Estado persiste em `app-backups.json` com trava de arquivo.

use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};
use std::os::unix::fs::OpenOptionsExt;

/// Caminho do arquivo de estado (mesmo que Python).
pub fn caminho_estado() -> PathBuf {
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".to_string());
    Path::new(&dir).join("app-backups.json")
}

/// Caminho da trava (arquivo.lock).
fn caminho_trava(arquivo: &Path) -> PathBuf {
    arquivo.with_file_name(format!("{}.lock", arquivo.file_name().unwrap_or_default().to_string_lossy()))
}

/// Adquire trava de arquivo exclusiva, como o Python faz.
fn com_trava<F, R>(arquivo: &Path, f: F) -> Result<R, String>
where
    F: FnOnce() -> Result<R, String>,
{
    let trava = caminho_trava(arquivo);
    let mut tentativas = 0;
    let max_tentativas = 1000; // 10 segundos com sleep 0.01

    loop {
        match std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&trava)
        {
            Ok(fd) => {
                drop(fd);
                let resultado = f();
                let _ = std::fs::remove_file(&trava);
                return resultado;
            }
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {
                if tentativas < max_tentativas {
                    tentativas += 1;
                    std::thread::sleep(std::time::Duration::from_millis(10));
                } else {
                    return Err("arquivo travado: app-backups.json".into());
                }
            }
            Err(e) => {
                return Err(format!("erro ao criar trava: {e}"));
            }
        }
    }
}

/// Lê o arquivo de estado, completando com padrões como o Python.
fn carrega_estado(arquivo: &Path) -> Result<Value, String> {
    match std::fs::read_to_string(arquivo) {
        Ok(texto) => crate::backup_estado::carrega_texto(Some(&texto)),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => crate::backup_estado::carrega_texto(None),
        Err(e) => Err(e.to_string()),
    }
}

/// Grava o estado no arquivo de forma atômica (tmp + rename), com permissões 600.
fn grava_estado(arquivo: &Path, estado: &Value) -> Result<(), String> {
    let tmp = arquivo.with_extension("tmp");
    let json_str = serde_json::to_string_pretty(estado).map_err(|e| e.to_string())?;

    std::fs::write(&tmp, &json_str).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, arquivo).map_err(|e| e.to_string())?;

    Ok(())
}

/// Timestamp em segundos desde Unix epoch (compatível com Python).
fn agora_timestamp() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

/// Valida se há operação em andamento ou na fila para este app.
fn esta_ocupado(estado: &Value, app: &str) -> bool {
    if let Some(job) = estado.get("job").and_then(|j| j.as_object()) {
        if job.get("app").and_then(|a| a.as_str()) == Some(app) {
            return true;
        }
        if let Some(pauses) = job.get("pauses").and_then(|p| p.as_array()) {
            if pauses.iter().any(|p| p.as_str() == Some(app)) {
                return true;
            }
        }
    }

    if let Some(fila) = estado.get("queue").and_then(|q| q.as_array()) {
        if fila.iter().any(|j| j.get("app").and_then(|a| a.as_str()) == Some(app)) {
            return true;
        }
    }

    false
}

/// Enfileira um backup ou restore para o app. Retorna erro se já há operação em andamento.
pub fn enfileira(app: &str, kind: &str) -> Result<Value, String> {
    if kind != "backup" && kind != "restore" {
        return Err("kind inválido: use 'backup' ou 'restore'".into());
    }

    let arquivo = caminho_estado();

    com_trava(&arquivo, || {
        let mut estado = carrega_estado(&arquivo)?;

        // Valida se já há operação para este app
        if esta_ocupado(&estado, app) {
            return Err(format!(
                "Já há uma operação de backup em andamento ou na fila para {app}."
            ));
        }

        // Adiciona à fila
        let mut fila = estado
            .get("queue")
            .and_then(|q| q.as_array())
            .cloned()
            .unwrap_or_default();

        fila.push(json!({
            "app": app,
            "kind": kind,
            "since": agora_timestamp(),
        }));

        estado["queue"] = json!(fila);
        grava_estado(&arquivo, &estado)?;

        // Retorna status
        Ok(crate::backup_estado::status(&estado))
    })
}
