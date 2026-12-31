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

    #[tokio::test]
    async fn images_zera_como_no_python() {
        let compose = "services:\n  meuapp:\n    image: nginx:1\n    container_name: meuapp\n";
        // Sem cliente Docker (_registry_client None): images [] mesmo sem erro.
        assert!(estados(None, Some(compose), true).await.is_empty());
        // Sem compose montado: images [].
        assert!(estados(None, None, true).await.is_empty());
        // Com erro na conferência: images [], sem consultar o registro.
        assert!(estados(None, Some(compose), false).await.is_empty());
    }
}

/// O `images` do preview: estado de cada imagem distinta do compose, na ordem do arquivo,
/// no máximo 4 consultas por vez (o ThreadPoolExecutor do Python).
/// Lista vazia nos casos em que o Python zera: sem compose montado, com erro na conferência
/// do compose (`sem_erros` falso, inclusive YAML inválido) ou sem cliente Docker
/// (`_registry_client` devolve None e o preview responde `images: []`).
pub async fn estados(docker: Option<&bollard::Docker>, compose: Option<&str>, sem_erros: bool) -> Vec<Value> {
    let (Some(docker), Some(texto)) = (docker, compose) else { return Vec::new() };
    if !sem_erros {
        return Vec::new();
    }
    let mut saida = Vec::new();
    for lote in crate::compose_conferencia::imagens(texto).chunks(4) {
        saida.extend(futures_util::future::join_all(lote.iter().map(|imagem| consulta(docker, imagem))).await);
    }
    saida
}

/// Consulta de verdade: primeiro o servidor, depois o registro (como image_state no Python).
/// Imagem com "$" não sai daqui: o nome ainda tem variável e nada é consultado.
/// Cada chamada tem o prazo de 15 s do cliente do Python (`docker.from_env(timeout=15)`);
/// sem prazo, um registro que não responde travaria o preview.
pub async fn consulta(docker: &bollard::Docker, imagem: &str) -> Value {
    if imagem.contains('$') {
        return classifica(imagem, Resultado::ErroRede(String::new()));
    }
    let prazo = std::time::Duration::from_secs(15);
    if tokio::time::timeout(prazo, docker.inspect_image(imagem)).await.is_ok_and(|r| r.is_ok()) {
        return classifica(imagem, Resultado::Local);
    }
    match tokio::time::timeout(prazo, docker.inspect_registry_image(imagem, None)).await {
        Ok(Ok(_)) => classifica(imagem, Resultado::Registro),
        Ok(Err(bollard::errors::Error::DockerResponseServerError { message, .. })) => classifica(imagem, Resultado::ErroApi(message)),
        _ => classifica(imagem, Resultado::ErroRede("ConnectionError".into())),
    }
}
