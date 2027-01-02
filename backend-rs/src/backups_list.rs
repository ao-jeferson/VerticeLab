//! Lista dos backups de arquivo (`verticelab-*.tar.gz`), igual a GET /api/backups do app/main.py.
//! Só leitura: nada é criado, apagado ou restaurado aqui.

use chrono::{DateTime, Local};
use serde_json::{json, Value};
use std::path::Path;
use std::time::SystemTime;

/// Monta a resposta de `GET /api/backups`. Pasta inexistente ou ilegível sai como lista vazia, como no Python.
pub fn lista(dir: &Path) -> Value {
    let mut itens: Vec<(String, u64, SystemTime)> = Vec::new();
    if let Ok(entradas) = std::fs::read_dir(dir) {
        for entrada in entradas.flatten() {
            let nome = entrada.file_name().to_string_lossy().to_string();
            if !casa_padrao(&nome) {
                continue;
            }
            if let Ok(meta) = std::fs::metadata(entrada.path()) {
                if let Ok(modificado) = meta.modified() {
                    itens.push((nome, meta.len(), modificado));
                }
            }
        }
    }
    // Ordem do Python: sorted(glob, reverse=True), ou seja, do nome maior para o menor.
    itens.sort_by(|a, b| b.0.cmp(&a.0));
    let backups: Vec<Value> = itens
        .into_iter()
        .map(|(nome, tamanho, modificado)| {
            let local: DateTime<Local> = modificado.into();
            json!({
                "name": nome,
                "size": tamanho,
                "created": local.format("%Y-%m-%d %H:%M").to_string(),
            })
        })
        .collect();
    json!({ "dir": dir.to_string_lossy(), "backups": backups })
}

/// Equivalente a glob("verticelab-*.tar.gz"): prefixo, sufixo e um meio que não é vazio.
fn casa_padrao(nome: &str) -> bool {
    nome.starts_with("verticelab-") && nome.ends_with(".tar.gz") && nome.len() > "verticelab-.tar.gz".len()
        && !nome.contains('/')
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn so_pega_arquivos_com_o_padrao_e_ordena_do_maior_nome() {
        let pasta = std::env::temp_dir().join(format!("vl-backups-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&pasta);
        std::fs::create_dir_all(&pasta).unwrap();
        std::fs::write(pasta.join("verticelab-2026-12-01.tar.gz"), b"abc").unwrap();
        std::fs::write(pasta.join("verticelab-2026-12-30.tar.gz"), b"abcdef").unwrap();
        std::fs::write(pasta.join("outro.tar.gz"), b"x").unwrap();
        std::fs::write(pasta.join("verticelab-.tar.gz"), b"x").unwrap();

        let resposta = lista(&pasta);
        let nomes: Vec<&str> = resposta["backups"].as_array().unwrap().iter().map(|b| b["name"].as_str().unwrap()).collect();
        assert_eq!(nomes, vec!["verticelab-2026-12-30.tar.gz", "verticelab-2026-12-01.tar.gz"]);
        assert_eq!(resposta["backups"][0]["size"], 6);
        assert_eq!(resposta["dir"], pasta.to_string_lossy().as_ref());
        let _ = std::fs::remove_dir_all(&pasta);
    }

    #[test]
    fn pasta_inexistente_sai_vazia() {
        let resposta = lista(Path::new("/caminho/que/nao/existe/verticelab"));
        assert_eq!(resposta["backups"], json!([]));
    }
}
