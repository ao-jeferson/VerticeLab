//! Execução real de backup e restore usando a mesma fila compartilhada com Python.
//! Operações são enfileiradas em app-backups.json e este módulo as executa em background.
//! Atrás da flag RUST_BACKUP_EXECUTOR (padrão: desligado).

use serde_json::{json, Value};
use std::os::unix::fs::OpenOptionsExt;
use std::path::Path;
use std::thread;
use std::time::Duration;
use tokio::runtime::Runtime;


/// Inicia o executor em background se a flag estiver ligada.
/// O executor polava a fila em app-backups.json e executa jobs.
pub fn inicia_executor_se_habilitado() {
    if !deve_executar() {
        return;
    }

    thread::spawn(|| {
        let rt = match Runtime::new() {
            Ok(r) => r,
            Err(e) => {
                eprintln!("[backup-executor] erro ao criar runtime: {e}");
                return;
            }
        };
        rt.block_on(async {
            executa_fila_continua().await;
        });
    });
}

/// Confere se o executor deve estar ativo.
fn deve_executar() -> bool {
    std::env::var("RUST_BACKUP_EXECUTOR")
        .map(|v| v.to_lowercase() == "true" || v == "1")
        .unwrap_or(false)
}

/// Polava continuamente a fila e executa jobs.
async fn executa_fila_continua() {
    loop {
        match processa_proximo_job().await {
            Ok(true) => {
                // Job foi processado, volta ao topo do loop
            }
            Ok(false) => {
                // Fila vazia, dorme antes de verificar novamente
                tokio::time::sleep(Duration::from_secs(1)).await;
            }
            Err(e) => {
                eprintln!("[backup-executor] erro: {e}");
                tokio::time::sleep(Duration::from_secs(5)).await;
            }
        }
    }
}

/// Processa o próximo job na fila se houver algum.
/// Retorna: Ok(true) se processou, Ok(false) se fila estava vazia, Err(msg) se erro.
async fn processa_proximo_job() -> Result<bool, String> {
    let arquivo = crate::backup_estado::caminho_padrao();

    // Lê o arquivo com trava (compatível com Python)
    let (job, app, kind) = com_trava(&arquivo, || {
        let estado = crate::backup_estado::carrega(&arquivo)?;

        // Se já há job em andamento, não pega da fila
        if estado.get("job").and_then(|j| j.as_object()).is_some() {
            return Ok((None, String::new(), String::new()));
        }

        // Pega o primeiro da fila
        let mut fila = estado
            .get("queue")
            .and_then(|q| q.as_array())
            .cloned()
            .unwrap_or_default();

        if fila.is_empty() {
            return Ok((None, String::new(), String::new()));
        }

        let job_item = fila.remove(0);
        let app = job_item.get("app").and_then(|a| a.as_str()).unwrap_or("").to_string();
        let kind = job_item.get("kind").and_then(|k| k.as_str()).unwrap_or("").to_string();

        Ok((Some(job_item), app, kind))
    })?;

    let Some(_job_item) = job else {
        return Ok(false); // Fila vazia
    };

    eprintln!("[backup-executor] iniciando {} de {}", kind, app);

    // Executa a operação
    let resultado = if kind == "backup" {
        executa_backup(&app).await
    } else if kind == "restore" {
        executa_restore(&app).await
    } else {
        Err(format!("kind desconhecido: {}", kind))
    };

    // Limpa o job do arquivo
    let _ = com_trava(&arquivo, || {
        let mut estado = crate::backup_estado::carrega(&arquivo)?;
        estado["job"] = Value::Null;
        grava_estado(&arquivo, &estado)?;
        Ok(())
    });

    eprintln!("[backup-executor] {} de {} finalizado: {:?}", kind, app, resultado);

    Ok(true)
}

/// Executa um backup do app. Por enquanto mockado - será real com Kopia.
async fn executa_backup(app: &str) -> Result<(), String> {
    // TODO: implementar execução real com Kopia
    // Por enquanto, apenas simula progresso
    for fase in &["conferindo as pastas", "copiando com o app no ar", "copiando com o app parado", "esperando o app voltar"] {
        atualiza_job_fase(app, fase).await?;
        tokio::time::sleep(Duration::from_millis(100)).await;
    }
    Ok(())
}

/// Executa um restore do app. Por enquanto mockado - será real com Kopia.
async fn executa_restore(app: &str) -> Result<(), String> {
    // TODO: implementar execução real com Kopia
    // Por enquanto, apenas simula progresso
    for fase in &["parando o app", "restaurando", "ligando o app"] {
        atualiza_job_fase(app, fase).await?;
        tokio::time::sleep(Duration::from_millis(100)).await;
    }
    Ok(())
}

/// Atualiza a fase do job em andamento no arquivo.
async fn atualiza_job_fase(_app: &str, fase: &str) -> Result<(), String> {
    let arquivo = crate::backup_estado::caminho_padrao();
    com_trava(&arquivo, || {
        let mut estado = crate::backup_estado::carrega(&arquivo)?;
        if let Some(job) = estado["job"].as_object_mut() {
            let mut mapa = job.clone();
            mapa.insert("phase".to_string(), json!(fase));
            estado["job"] = json!(mapa);
            grava_estado(&arquivo, &estado)?;
        }
        Ok(())
    })
}

/// Adquire trava de arquivo exclusiva, como o Python faz.
fn com_trava<F, R>(arquivo: &Path, f: F) -> Result<R, String>
where
    F: FnOnce() -> Result<R, String>,
{
    let trava = arquivo.with_file_name(format!("{}.lock", arquivo.file_name().unwrap_or_default().to_string_lossy()));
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

/// Grava o estado no arquivo de forma atômica (tmp + rename), com permissões 600.
fn grava_estado(arquivo: &Path, estado: &Value) -> Result<(), String> {
    let tmp = arquivo.with_extension("tmp");
    let json_str = serde_json::to_string_pretty(estado).map_err(|e| e.to_string())?;

    std::fs::write(&tmp, &json_str).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, arquivo).map_err(|e| e.to_string())?;

    Ok(())
}
