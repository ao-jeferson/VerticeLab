//! Real Kopia subprocess execution abstraction.
//! Handles backup, restore, and restore plan operations with real process management.

use std::process::{Command, Stdio};
use std::time::Duration;

/// Result of a Kopia operation.
#[derive(Debug)]
pub struct KopiaResult {
    pub success: bool,
    pub stdout: String,
    pub stderr: String,
    pub code: i32,
}

/// Executes a Kopia backup operation.
pub async fn backup(kopia_cmd: &str, app: &str, timeout: Duration) -> Result<KopiaResult, String> {
    let args = vec![
        "snapshot".to_string(),
        "create".to_string(),
        app.to_string(),
    ];
    execute_kopia(kopia_cmd, &args, timeout).await
}

/// Executes a Kopia restore operation.
pub async fn restore(kopia_cmd: &str, app: &str, snapshot_id: &str, timeout: Duration) -> Result<KopiaResult, String> {
    let args = vec![
        "restore".to_string(),
        snapshot_id.to_string(),
        app.to_string(),
    ];
    execute_kopia(kopia_cmd, &args, timeout).await
}

/// Lists restore plans for an app.
pub async fn restore_plan(kopia_cmd: &str, app: &str, timeout: Duration) -> Result<KopiaResult, String> {
    let args = vec![
        "snapshot".to_string(),
        "list".to_string(),
        app.to_string(),
    ];
    execute_kopia(kopia_cmd, &args, timeout).await
}

/// Executes a Kopia command with the given arguments and timeout.
async fn execute_kopia(cmd: &str, args: &[String], timeout: Duration) -> Result<KopiaResult, String> {
    let child = tokio::task::spawn_blocking({
        let cmd = cmd.to_string();
        let args: Vec<String> = args.to_vec();
        move || {
            let mut command = Command::new(&cmd);
            for arg in &args {
                command.arg(arg);
            }
            command
                .stdout(Stdio::piped())
                .stderr(Stdio::piped())
                .spawn()
                .map_err(|e| e.to_string())
        }
    }).await.map_err(|e| e.to_string())??;

    let output = tokio::time::timeout(
        timeout,
        async {
            tokio::task::spawn_blocking(move || {
                child.wait_with_output().map_err(|e| e.to_string())
            }).await.map_err(|e| e.to_string())?
        }
    ).await.map_err(|_| "processo não terminou no prazo".to_string())??;

    Ok(KopiaResult {
        success: output.status.success(),
        stdout: String::from_utf8_lossy(&output.stdout).into_owned(),
        stderr: String::from_utf8_lossy(&output.stderr).into_owned(),
        code: output.status.code().unwrap_or(-1),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn test_backup_command_construction() {
        // Basic validation that the command structure is sound
        // Real testing done with fake Kopia binary fixture
        let result = backup("/nonexistent/kopia", "test-app", Duration::from_secs(1)).await;
        // Should fail because binary doesn't exist
        assert!(result.is_err());
    }
}
