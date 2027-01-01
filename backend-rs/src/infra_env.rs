//! Leitura de variáveis do infra/.env, igual a app/main.py env_list() e admin_sync._read_env().
//! Só leitura. Segredo nunca sai pela API: a resposta traz só se há valor salvo.
//! Depende de VERTICELAB_HOST_INFRA, o mesmo caminho que o Python usa. Sem ele, a rota falha.

use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::{Component, Path, PathBuf};

/// Chaves que a tela não lista nem edita (app/main.py ENV_LOCKED_KEYS).
const TRAVADAS: [&str; 2] = ["VERTICELAB_INSTALLED_AT", "VERTICELAB_HOST_INFRA"];
/// Trechos de nome que marcam segredo (app/main.py ENV_SECRET_HINTS).
const DICAS_SEGREDO: [&str; 5] = ["PASSWORD", "SECRET", "TOKEN", "PASSKEY", "API_KEY"];

/// Caminho do infra/.env. Erro quando VERTICELAB_HOST_INFRA não existe, como o Python.
/// Proteção de caminho: só caminho absoluto, sem `..` e fora da raiz; o arquivo é
/// sempre o `.env` fixo dentro dele. O caminho não vai para log nem para erro.
pub fn caminho() -> Result<PathBuf, String> {
    let infra = std::env::var("VERTICELAB_HOST_INFRA").unwrap_or_default();
    caminho_de(&infra)
}

fn caminho_de(infra: &str) -> Result<PathBuf, String> {
    let dir = Path::new(infra.trim());
    let seguro = dir.is_absolute()
        && dir.components().count() > 1
        && !dir.components().any(|c| matches!(c, Component::ParentDir));
    if !seguro {
        return Err("VERTICELAB_HOST_INFRA ausente: não há infra/.env para ler".into());
    }
    Ok(dir.join(".env"))
}

/// Converte o texto do arquivo em pares, igual a admin_sync._read_env(): a última linha vence.
pub fn le_pares(texto: &str) -> BTreeMap<String, String> {
    let mut valores = BTreeMap::new();
    for linha in texto.split(['\n', '\r']).filter(|l| !l.is_empty()) {
        if linha.contains('=') && !linha.trim_start().starts_with('#') {
            if let Some((chave, valor)) = linha.split_once('=') {
                valores.insert(chave.trim().to_string(), valor.to_string());
            }
        }
    }
    valores
}

pub fn e_segredo(chave: &str) -> bool {
    DICAS_SEGREDO.iter().any(|d| chave.contains(d))
}

/// Itens da lista como o painel recebe. Segredo vem com valor vazio.
pub fn lista(valores: &BTreeMap<String, String>) -> Vec<Value> {
    valores
        .iter()
        .filter(|(chave, _)| !TRAVADAS.contains(&chave.as_str()))
        .map(|(chave, valor)| {
            let segredo = e_segredo(chave);
            json!({
                "key": chave,
                "secret": segredo,
                "has_value": !valor.trim().is_empty(),
                "value": if segredo { String::new() } else { valor.clone() },
            })
        })
        .collect()
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn caminho_so_absoluto_sem_voltar() {
        assert_eq!(caminho_de("/ci-infra").unwrap(), PathBuf::from("/ci-infra/.env"));
        assert!(caminho_de("").is_err());
        assert!(caminho_de("infra").is_err());
        assert!(caminho_de("/").is_err());
        assert!(caminho_de("/srv/../etc").is_err());
    }

    #[test]
    fn segredo_e_travada_nao_saem_com_valor() {
        let texto = "# comentario\nTESTE_SECRET=segredo-falso-1\nTESTE_PUBLICO=  aberto \nVERTICELAB_HOST_INFRA=/x\nTESTE_PUBLICO=ultimo\n";
        let itens = lista(&le_pares(texto));
        assert_eq!(itens.len(), 2);
        assert_eq!(itens[0]["key"], "TESTE_PUBLICO");
        assert_eq!(itens[0]["value"], "ultimo");
        assert_eq!(itens[1]["secret"], true);
        assert_eq!(itens[1]["value"], "");
        assert_eq!(itens[1]["has_value"], true);
        assert!(!serde_json::to_string(&itens).unwrap().contains("segredo-falso"));
    }
}

/// Troca ou acrescenta chaves no infra/.env, com escrita atômica e permissão 600.
/// Igual a admin_sync._update_env() do Python. Nunca loga os valores.
pub fn grava_chaves(pares: &[(&str, &str)]) -> Result<(), String> {
    let path = caminho()?;
    grava_em(&path, pares)
}

fn grava_em(path: &Path, pares: &[(&str, &str)]) -> Result<(), String> {
    use std::io::Write;
    use std::os::unix::fs::OpenOptionsExt;
    let texto = match std::fs::read_to_string(path) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => String::new(),
        Err(_) => return Err("Não foi possível ler o infra/.env.".into()),
    };
    let mut pendentes: Vec<(String, String)> = pares.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect();
    let mut saida: Vec<String> = Vec::new();
    for linha in texto.lines() {
        let chave = if linha.contains('=') && !linha.trim_start().starts_with('#') {
            linha.split_once('=').map(|(k, _)| k.trim().to_string())
        } else {
            None
        };
        match chave.and_then(|k| pendentes.iter().position(|(p, _)| *p == k).map(|i| (k, i))) {
            Some((k, i)) => {
                let (_, v) = pendentes.remove(i);
                saida.push(format!("{k}={v}"));
            }
            None => saida.push(linha.to_string()),
        }
    }
    for (k, v) in pendentes {
        saida.push(format!("{k}={v}"));
    }
    let tmp = path.with_file_name(".env.tmp");
    let _ = std::fs::remove_file(&tmp);
    let mut conteudo = saida.join("\n");
    conteudo.push('\n');
    let mut fh = std::fs::OpenOptions::new()
        .write(true)
        .create(true)
        .truncate(true)
        .mode(0o600)
        .open(&tmp)
        .map_err(|_| "Não foi possível gravar o infra/.env.".to_string())?;
    fh.write_all(conteudo.as_bytes())
        .and_then(|_| fh.sync_all())
        .map_err(|_| "Não foi possível gravar o infra/.env.".to_string())?;
    drop(fh);
    std::fs::rename(&tmp, path).map_err(|_| "Não foi possível gravar o infra/.env.".to_string())
}
