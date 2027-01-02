//! Conferência de espaço antes do backup, igual a app_backup._check_space. Função pura: quem chama lê o espaço
//! livre do Kopia e o tamanho das pastas. Fixture: tests/fixtures/backup_espaco_casos.json (gera-fixture-espaco.py).

const GIB: u64 = 1 << 30;

/// Ok se cabe. `total` None quando o tamanho das pastas não foi medido a tempo. `conhecido` é o maior snapshot já
/// guardado (o que já está no repositório não ocupa de novo).
pub fn confere(total: Option<u64>, conhecido: u64, livre: u64) -> Result<(), String> {
    let total = total.ok_or_else(|| {
        "não deu tempo de somar o tamanho das pastas, então não dá para saber se o backup cabe".to_string()
    })?;
    let precisa = total.saturating_sub(conhecido) + std::cmp::max(total / 10, GIB / 2);
    if precisa > livre {
        return Err(format!(
            "sem espaço no destino: precisa de {:.1} GB e há {:.1} GB livres",
            precisa as f64 / GIB as f64,
            livre as f64 / GIB as f64
        ));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn casos_do_python() {
        let casos: serde_json::Value =
            serde_json::from_str(include_str!("../../tests/fixtures/backup_espaco_casos.json")).unwrap();
        for c in casos.as_array().unwrap() {
            let total = c["total"].as_u64();
            let conhecido = c["salvos"].as_array().unwrap().iter().map(|s| s["size"].as_u64().unwrap()).max().unwrap_or(0);
            let obtido = confere(total, conhecido, c["livre"].as_u64().unwrap());
            let esperado = &c["esperado"];
            if esperado["ok"].as_bool().unwrap() {
                assert!(obtido.is_ok(), "caso {c}");
            } else {
                assert_eq!(obtido.unwrap_err(), esperado["erro"].as_str().unwrap(), "caso {c}");
            }
        }
    }
}
