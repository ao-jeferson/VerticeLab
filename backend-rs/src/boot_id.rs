//! Boot id compartilhado com o Python: arquivo no volume de dados (boot-id). Quem sobe grava um valor novo
//! (o Python faz isso ao iniciar); o Rust só lê a cada pedido e, se o arquivo não existir, cria um.
//! Mesmo formato do Python (32 caracteres hexadecimais).

use std::fs;
use std::path::{Path, PathBuf};

pub fn caminho(dados: &Path) -> PathBuf {
    std::env::var("VERTICELAB_BOOT_ID_FILE")
        .ok()
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| dados.join("boot-id"))
}

fn novo_valor() -> String {
    format!("{:032x}", rand::random::<u128>())
}

/// Lê o boot id do arquivo. Sem arquivo ou com conteúdo vazio, grava um novo. Falha de gravação devolve o valor
/// em memória, sem erro, como o Python.
pub fn le_ou_cria(arquivo: &Path) -> String {
    if let Ok(texto) = fs::read_to_string(arquivo) {
        let valor = texto.trim().to_string();
        if !valor.is_empty() {
            return valor;
        }
    }
    let valor = novo_valor();
    if let Some(pai) = arquivo.parent() {
        let _ = fs::create_dir_all(pai);
    }
    let _ = fs::write(arquivo, &valor);
    valor
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dir_temp(nome: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("vl-boot-{nome}-{}", novo_valor()));
        fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn cria_quando_nao_existe_e_depois_so_le() {
        let d = dir_temp("cria");
        let arq = d.join("boot-id");
        let primeiro = le_ou_cria(&arq);
        assert_eq!(primeiro.len(), 32);
        assert!(primeiro.chars().all(|c| c.is_ascii_hexdigit()));
        assert_eq!(le_ou_cria(&arq), primeiro);
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn le_o_valor_que_o_python_gravou() {
        let d = dir_temp("python");
        let arq = d.join("boot-id");
        fs::write(&arq, "0123456789abcdef0123456789abcdef\n").unwrap();
        assert_eq!(le_ou_cria(&arq), "0123456789abcdef0123456789abcdef");
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn arquivo_vazio_gera_novo() {
        let d = dir_temp("vazio");
        let arq = d.join("boot-id");
        fs::write(&arq, "  ").unwrap();
        assert_eq!(le_ou_cria(&arq).len(), 32);
        fs::remove_dir_all(d).unwrap();
    }
}
