//! Leitura da atividade do histórico (tabela `activity`) com os filtros de History.activity() de app/history.py.
//! Este módulo filtra linhas já lidas; a consulta ao history.db fica ao lado, no mesmo formato do Python.

use chrono::{DateTime, Utc};
use rusqlite::{Connection, OpenFlags};
use serde_json::{json, Value};

/// Uma linha da tabela `activity`.
pub struct Linha {
    pub id: i64,
    pub ts: i64,
    pub action: String,
    pub detail: String,
}

/// Filtros de History.activity(): busca (sem diferenciar maiúsculas), ação exata e ações ocultas.
/// `limite` 0 traz todas, como no Python (`limit or -1`). Ordem: do mais novo para o mais antigo.
pub fn activity(linhas: &[Linha], limite: usize, busca: &str, acao: &str, ocultas: &[&str]) -> Vec<Value> {
    let busca = busca.to_lowercase();
    let mut filtradas: Vec<&Linha> = linhas
        .iter()
        .filter(|l| {
            let texto = format!("{} {}", l.action, l.detail).to_lowercase();
            (busca.is_empty() || texto.contains(&busca))
                && (acao.is_empty() || l.action == acao)
                && !ocultas.contains(&l.action.as_str())
        })
        .collect();
    filtradas.sort_by(|a, b| b.id.cmp(&a.id));
    if limite > 0 {
        filtradas.truncate(limite);
    }
    filtradas.into_iter().map(|l| json!({"id": l.id, "time": iso(l.ts), "action": l.action, "detail": l.detail})).collect()
}

/// Mesmo formato de history.iso(): UTC, "%Y-%m-%dT%H:%M:%SZ".
pub fn iso(ts: i64) -> String {
    DateTime::<Utc>::from_timestamp(ts, 0)
        .map(|d| d.format("%Y-%m-%dT%H:%M:%SZ").to_string())
        .unwrap_or_default()
}

#[cfg(test)]
mod paridade_python {
    use super::*;

    // Casos gerados por tests/gerar_atividade_casos.py a partir de app/history.py (History.activity).
    #[test]
    fn atividade_bate_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/atividade_app_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let linhas: Vec<Linha> = caso["linhas"]
                .as_array()
                .unwrap()
                .iter()
                .enumerate()
                .map(|(i, l)| Linha {
                    id: (i + 1) as i64,
                    ts: l[0].as_i64().unwrap(),
                    action: l[1].as_str().unwrap().to_string(),
                    detail: l[2].as_str().unwrap().to_string(),
                })
                .collect();
            let e = &caso["entrada"];
            let limite = e["limit"].as_u64().unwrap_or(0) as usize;
            let busca = e.get("search").and_then(Value::as_str).unwrap_or("");
            let acao = e.get("action").and_then(Value::as_str).unwrap_or("");
            let ocultas: Vec<&str> = e
                .get("hide")
                .and_then(Value::as_array)
                .map(|v| v.iter().map(|x| x.as_str().unwrap()).collect())
                .unwrap_or_default();
            let obtido = json!(activity(&linhas, limite, busca, acao, &ocultas));
            if obtido != caso["saida"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["saida"]));
            }
        }
        assert!(falhas.is_empty(), "atividade diferente do Python:\n{}", falhas.join("\n"));
    }
}

/// Lê o history.db só para leitura e aplica os mesmos filtros de `activity`.
/// Carrega as linhas e filtra em memória, então o resultado é o mesmo da função pura provada pela fixture.
pub fn le_do_banco(caminho: &std::path::Path, limite: usize, busca: &str, acao: &str, ocultas: &[&str]) -> rusqlite::Result<Vec<Value>> {

    let conn = Connection::open_with_flags(caminho, OpenFlags::SQLITE_OPEN_READ_ONLY)?;
    let mut sql = conn.prepare("SELECT id, ts, action, detail FROM activity ORDER BY id DESC")?;
    let linhas: Vec<Linha> = sql
        .query_map([], |r| Ok(Linha { id: r.get(0)?, ts: r.get(1)?, action: r.get(2)?, detail: r.get(3)? }))?
        .collect::<rusqlite::Result<_>>()?;
    Ok(activity(&linhas, limite, busca, acao, ocultas))
}

#[cfg(test)]
mod banco_temporario {
    use super::*;

    #[test]
    fn le_banco_so_leitura_com_os_mesmos_filtros() {
        let dir = std::env::temp_dir().join(format!("vl-atividade-banco-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let caminho = dir.join("history.db");
        {
            let conn = Connection::open(&caminho).unwrap();
            conn.execute_batch("CREATE TABLE activity (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL);").unwrap();
            conn.execute("INSERT INTO activity (ts, action, detail) VALUES (1700000000, 'publicar', 'publicar meuapp (admin)')", []).unwrap();
            conn.execute("INSERT INTO activity (ts, action, detail) VALUES (1700000100, 'login', 'admin entrou')", []).unwrap();
            conn.execute("INSERT INTO activity (ts, action, detail) VALUES (1700000400, 'publicar', 'publicar meuapp (comum)')", []).unwrap();
        }
        let ultimo = le_do_banco(&caminho, 1, "publicar meuapp ", "publicar", &[]).unwrap();
        assert_eq!(ultimo.len(), 1);
        assert_eq!(ultimo[0]["id"], 3);
        assert_eq!(ultimo[0]["time"], "2023-11-14T22:20:00Z");
        let sem_login = le_do_banco(&caminho, 10, "", "", &["login"]).unwrap();
        assert_eq!(sem_login.len(), 2);
        // Somente leitura: gravar falha.
        let ro = Connection::open_with_flags(&caminho, OpenFlags::SQLITE_OPEN_READ_ONLY).unwrap();
        assert!(ro.execute("INSERT INTO activity (ts, action, detail) VALUES (1, 'x', 'y')", []).is_err());
        let _ = std::fs::remove_dir_all(&dir);
    }
}
