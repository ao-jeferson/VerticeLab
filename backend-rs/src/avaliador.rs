//! Um só avaliador de alertas por vez, igual a app/avaliador.py.
//! VERTICELAB_AVALIADOR_ALERTAS = "python" (padrão) ou "rust"; outro valor cai no Python.
//! O fixture tests/fixtures/avaliador_casos.json prova que, para cada valor, só um dos dois lados avalia.

pub const VARIAVEL: &str = "VERTICELAB_AVALIADOR_ALERTAS";
/// Igual a app/avaliador.py. Com True, "rust" tira o Python da avaliação e o laço do Rust roda (alertas_laco.rs).
pub const RUST_PRONTO: bool = true;

/// "python" ou "rust". Qualquer outro valor (ou vazio) é Python.
pub fn escolhido(valor: &str) -> &'static str {
    match valor.trim().to_lowercase().as_str() {
        "rust" => "rust",
        _ => "python",
    }
}

pub fn rust_avalia_de(valor: &str) -> bool {
    RUST_PRONTO && escolhido(valor) == "rust"
}

/// Aviso no log quando "rust" foi escolhido mas o Rust ainda não envia avisos.
pub fn aviso_de(valor: &str) -> Option<&'static str> {
    (escolhido(valor) == "rust" && !RUST_PRONTO)
        .then_some("[alertas] VERTICELAB_AVALIADOR_ALERTAS=rust ainda não envia avisos; o Python continua avaliando.")
}

pub fn rust_avalia() -> bool {
    rust_avalia_de(&std::env::var(VARIAVEL).unwrap_or_default())
}

pub fn aviso() -> Option<&'static str> {
    aviso_de(&std::env::var(VARIAVEL).unwrap_or_default())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exatamente_um_lado_avalia_para_cada_valor() {
        let casos: Vec<serde_json::Value> =
            serde_json::from_str(include_str!("../../tests/fixtures/avaliador_casos.json")).unwrap();
        for caso in casos {
            let valor = caso["valor"].as_str().unwrap();
            let python = caso["python"].as_bool().unwrap();
            let rust = caso["rust"].as_bool().unwrap();
            assert_eq!(python as u8 + rust as u8, 1, "{valor:?}");
            assert_eq!(!rust_avalia_de(valor), python, "{valor:?}");
            assert_eq!(rust_avalia_de(valor), rust, "{valor:?}");
        }
    }
}
