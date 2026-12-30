//! Decide quais rotas o Rust atende na frente e quais seguem para o Python.
//!
//! A lista vem de `rotas_liberadas.json`, o mesmo arquivo que o teste do Python lê. Só entra
//! em `liberadas` uma rota com teste de paridade que já passa. As demais do contrato ficam em
//! `pendentes`: o Rust tem o código, mas o Python responde.

use axum::{
    extract::{Request, State},
    middleware::Next,
    response::Response,
};
use serde::Deserialize;
use std::sync::OnceLock;

use crate::AppState;

const ARQUIVO: &str = include_str!("rotas_liberadas.json");

#[derive(Deserialize)]
struct Lista {
    liberadas: Vec<(String, String)>,
    pendentes: Vec<(String, String)>,
    #[serde(rename = "soNoRust")]
    so_no_rust: Vec<(String, String)>,
    sonda: Vec<(String, String)>,
}

fn lista() -> &'static Lista {
    static LISTA: OnceLock<Lista> = OnceLock::new();
    LISTA.get_or_init(|| serde_json::from_str(ARQUIVO).expect("rotas_liberadas.json inválido"))
}

/// Compara caminho com padrão: `{}` e `:nome` casam qualquer segmento.
fn casa(padrao: &str, caminho: &str) -> bool {
    let p: Vec<&str> = padrao.trim_end_matches('/').split('/').collect();
    let c: Vec<&str> = caminho.trim_end_matches('/').split('/').collect();
    p.len() == c.len()
        && p.iter().zip(c.iter()).all(|(ps, cs)| {
            ps == cs || ps.starts_with(":") || *ps == "{}"
        })
}

fn na_lista(lista: &[(String, String)], metodo: &str, caminho: &str) -> bool {
    lista
        .iter()
        .any(|(m, p)| m.eq_ignore_ascii_case(metodo) && casa(p, caminho))
}

/// Verdadeiro se o Rust atende este método e caminho com paridade provada.
pub fn liberada(metodo: &str, caminho: &str) -> bool {
    na_lista(&lista().liberadas, metodo, caminho)
}

/// Verdadeiro se só o Rust tem a rota (IA, Authelia, armazenamento, stream, terminal).
/// Ficam no Rust: o Python não tem essas rotas e responderia 404.
pub fn so_no_rust(metodo: &str, caminho: &str) -> bool {
    na_lista(&lista().so_no_rust, metodo, caminho)
}

/// Sonda do próprio Rust (`/api/health` com `backend: rust`). Não é rota de produto.
pub fn sonda(metodo: &str, caminho: &str) -> bool {
    na_lista(&lista().sonda, metodo, caminho)
}

/// Liberadas e só-Rust seguem para o Rust. As demais rotas seguem para o Python.
pub async fn filtra(State(st): State<AppState>, req: Request, next: Next) -> Response {
    let caminho = req.uri().path().to_string();
    let metodo = req.method().as_str().to_string();
    if liberada(&metodo, &caminho) || so_no_rust(&metodo, &caminho) || sonda(&metodo, &caminho) {
        return next.run(req).await;
    }
    crate::proxy::forward(&st.upstream, req).await
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn casa_parametros_de_qualquer_estilo() {
        assert!(casa("/api/widgets/{}/note", "/api/widgets/abc/note"));
        assert!(casa("/api/widgets/:id/note", "/api/widgets/abc/note"));
        assert!(!casa("/api/widgets/{}/note", "/api/widgets/abc/height"));
        assert!(!casa("/api/widgets/{}", "/api/widgets/a/b"));
    }

    #[test]
    fn publicar_e_acao_de_container_nunca_liberadas_sem_prova() {
        // Alteram o servidor: só entram na lista com teste de paridade e decisão explícita.
        assert!(!liberada("POST", "/api/publish"));
        assert!(!liberada("POST", "/api/containers/web/action"));
    }
}
