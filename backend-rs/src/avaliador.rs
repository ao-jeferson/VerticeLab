//! Um só avaliador de alertas por vez, igual a app/avaliador.py.
//! VERTICELAB_AVALIADOR_ALERTAS = "python" (padrão) ou "rust"; outro valor cai no Python.
//! O fixture tests/fixtures/avaliador_casos.json prova que, para cada valor, só um dos dois lados avalia.

pub const VARIAVEL: &str = "VERTICELAB_AVALIADOR_ALERTAS";

/// "python" ou "rust". Qualquer outro valor (ou vazio) é Python.
pub fn escolhido(valor: &str) -> &'static str {
    match valor.trim().to_lowercase().as_str() {
        "rust" => "rust",
        _ => "python",
    }
}

pub fn rust_avalia_de(valor: &str) -> bool {
    escolhido(valor) == "rust"
}

pub fn rust_avalia() -> bool {
    rust_avalia_de(&std::env::var(VARIAVEL).unwrap_or_default())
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
