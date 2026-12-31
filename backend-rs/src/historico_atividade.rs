//! Linha do histórico de atividades (tabela `activity` do history.db), como app/history.py grava.
//! Só a inserção: a leitura e o resto do histórico ficam no Python até a [R5].
//! Mesmos PRAGMAs e espera do Python (WAL, synchronous NORMAL, 5 s de espera), para os dois
//! lados gravarem no mesmo arquivo sem erro de "database is locked".

use rusqlite::{params, Connection};
use std::path::Path;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const SCHEMA: &str = "CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL
);";

/// Grava uma linha de atividade no history.db de `dir`. Falha só é registrada no log,
/// porque a ação já aconteceu e não pode falhar por causa do registro (igual ao Python).
pub fn registra(dir: &Path, action: &str, detail: &str) -> rusqlite::Result<()> {
    registra_em(&dir.join("history.db"), action, detail, now())
}

fn registra_em(caminho: &Path, action: &str, detail: &str, ts: i64) -> rusqlite::Result<()> {
    let conn = Connection::open(caminho)?;
    conn.busy_timeout(Duration::from_secs(5))?;
    conn.execute_batch("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;")?;
    conn.execute_batch(SCHEMA)?;
    conn.execute("INSERT INTO activity (ts, action, detail) VALUES (?1, ?2, ?3)", params![ts, action, detail])?;
    Ok(())
}

fn now() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs() as i64).unwrap_or(0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn grava_linha_que_o_python_le() {
        let dir = std::env::temp_dir().join(format!("vl-atividade-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let caminho = dir.join("history.db");
        registra_em(&caminho, "atalho", "NAS criado por admin", 1700000000).unwrap();
        let conn = Connection::open(&caminho).unwrap();
        let (ts, action, detail): (i64, String, String) = conn
            .query_row("SELECT ts, action, detail FROM activity", [], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))
            .unwrap();
        assert_eq!((ts, action.as_str(), detail.as_str()), (1700000000, "atalho", "NAS criado por admin"));
    }
}
