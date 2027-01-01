//! GET /api/history: os últimos 15 commits do clone do Git de apps, como get_deploy_history no Python.
//! Commit no Git não é deploy bem-sucedido: a rota só lista o que está no repositório.
//! Clone ausente ou git com erro dão lista vazia, igual ao Python (que engole o erro).

use serde_json::{json, Value};
use std::path::Path;
use std::process::Command;

/// Mesmos argumentos do Python: `git log -n 15 --pretty=format:%h|%cI|%s`.
pub const ARGS: [&str; 4] = ["log", "-n", "15", "--pretty=format:%h|%cI|%s"];

/// Espaço para o str.strip() do Python: o do Rust mais os separadores ASCII 0x1c a 0x1f.
fn espaco_python(c: char) -> bool {
    c.is_whitespace() || ('\x1c'..='\x1f').contains(&c)
}

/// Linhas como str.splitlines() do Python (\r\n conta como uma quebra só).
fn linhas_python(texto: &str) -> Vec<&str> {
    let mut linhas = Vec::new();
    let mut inicio = 0;
    let mut iter = texto.char_indices().peekable();
    while let Some((i, c)) = iter.next() {
        if matches!(c, '\n' | '\r' | '\x0b' | '\x0c' | '\x1c' | '\x1d' | '\x1e' | '\u{85}' | '\u{2028}' | '\u{2029}') {
            linhas.push(&texto[inicio..i]);
            let mut fim = i + c.len_utf8();
            if c == '\r' {
                if let Some(&(j, '\n')) = iter.peek() {
                    iter.next();
                    fim = j + 1;
                }
            }
            inicio = fim;
        }
    }
    if inicio < texto.len() {
        linhas.push(&texto[inicio..]);
    }
    linhas
}

/// Resposta a partir do que foi lido: `saida` None quando o clone falta ou o git falhou.
pub fn monta(saida: Option<&str>) -> Value {
    let itens: Vec<Value> = saida
        .map(|s| {
            linhas_python(s.trim_matches(espaco_python))
                .into_iter()
                .filter_map(|linha| {
                    let partes: Vec<&str> = linha.splitn(3, '|').collect();
                    if partes.len() != 3 {
                        return None;
                    }
                    // O git da imagem do Python emite UTC com Z no %cI; o do bookworm (Rust), +00:00.
                    let data = partes[1].strip_suffix("+00:00").map(|d| format!("{d}Z"));
                    Some(json!({"hash": partes[0], "date": data.as_deref().unwrap_or(partes[1]), "message": partes[2]}))
                })
                .collect()
        })
        .unwrap_or_default();
    json!({"history": itens})
}

/// Roda o git no clone. Sem a pasta, ou com erro do git, fica None (o Python devolve lista vazia).
pub fn le(repo: &Path) -> Option<String> {
    if !repo.exists() {
        return None;
    }
    let saida = Command::new("git").args(ARGS).current_dir(repo).output().ok()?;
    saida.status.success().then(|| String::from_utf8_lossy(&saida.stdout).into_owned())
}

#[cfg(test)]
mod paridade_python {
    use super::*;

    // Casos gerados por tests/gerar_historico_deploy.py a partir de main.get_deploy_history().
    #[test]
    fn historico_bate_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/historico_deploy_casos.json")).unwrap();
        assert!(casos.len() >= 10);
        let mut falhas = Vec::new();
        for caso in casos {
            let saida = if caso["existe"].as_bool().unwrap() { caso["saida"].as_str() } else { None };
            let obtido = monta(saida);
            if obtido != caso["resposta"] {
                falhas.push(format!("{}: obtido {obtido} / esperado {}", caso["titulo"], caso["resposta"]));
            }
        }
        assert!(falhas.is_empty(), "histórico diferente do Python:\n{}", falhas.join("\n"));
    }

    #[test]
    fn clone_ausente_nao_roda_git() {
        assert_eq!(le(Path::new("/caminho/que/nao/existe/vl-historico")), None);
    }

    #[test]
    fn le_um_repositorio_de_verdade() {
        let dir = std::env::temp_dir().join(format!("vl-historico-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let git = |args: &[&str]| {
            let ok = Command::new("git").args(args).current_dir(&dir).output().map(|s| s.status.success()).unwrap_or(false);
            assert!(ok, "git {args:?}");
        };
        git(&["init", "-q", "-b", "main"]);
        git(&["-c", "user.name=ci", "-c", "user.email=ci@example.invalid", "commit", "-q", "--allow-empty", "-m", "primeiro|com barra"]);
        let v = monta(le(&dir).as_deref());
        let itens = v["history"].as_array().unwrap();
        assert_eq!(itens.len(), 1);
        assert_eq!(itens[0]["message"], "primeiro|com barra");
        assert_eq!(itens[0]["hash"].as_str().unwrap().len() >= 7, true);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
