//! Estado de cada imagem do compose: no servidor, no registro, ausente ou sem resposta (image_state no Python).
//! A parte pura (`classifica`) é testada com fixture do Python; a chamada ao Docker fica em `consulta`.

use serde_json::{json, Value};

/// O que a consulta devolveu, antes de virar estado.
pub enum Resultado {
    /// A imagem já está no servidor.
    Local,
    /// O registro conhece a imagem.
    Registro,
    /// A API do Docker respondeu com erro: a mensagem dela.
    ErroApi(String),
    /// Falha de rede ou de tempo: o nome do tipo do erro.
    ErroRede(String),
}

const AUSENTE: [&str; 6] = ["not found", "denied", "unauthorized", "manifest unknown", "does not exist", "invalid reference"];

/// Estado da imagem a partir do resultado (ok, missing ou unknown). Imagem com "$" não é consultada.
pub fn classifica(imagem: &str, resultado: Resultado) -> Value {
    if imagem.contains('$') {
        return json!({"image": imagem, "state": "unknown", "detail": "usa variável"});
    }
    match resultado {
        Resultado::Local => json!({"image": imagem, "state": "ok", "detail": "já está no servidor"}),
        Resultado::Registro => json!({"image": imagem, "state": "ok", "detail": ""}),
        Resultado::ErroApi(texto) => {
            let minusculo = texto.to_lowercase();
            if AUSENTE.iter().any(|t| minusculo.contains(t)) {
                json!({"image": imagem, "state": "missing", "detail": "o registro não encontrou esta imagem, ou ela é privada"})
            } else {
                json!({"image": imagem, "state": "unknown", "detail": texto.chars().take(200).collect::<String>()})
            }
        }
        Resultado::ErroRede(tipo) => json!({"image": imagem, "state": "unknown", "detail": tipo}),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn estados_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/imagem_estado_casos.json")).unwrap();
        for c in casos {
            let imagem = c["imagem"].as_str().unwrap();
            let texto = c["texto"].as_str().unwrap().to_string();
            let resultado = match c["modo"].as_str().unwrap() {
                "local" => Resultado::Local,
                "registro" => Resultado::Registro,
                "erro_rede" => Resultado::ErroRede("ConnectionError".into()),
                _ => Resultado::ErroApi(texto),
            };
            assert_eq!(classifica(imagem, resultado), c["esperado"], "{}", c["nome"]);
        }
    }
}
