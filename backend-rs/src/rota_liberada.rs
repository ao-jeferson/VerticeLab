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
/// Cabeçalho de prova: quem respondeu foi o Rust. Só aparece com a chave de paridade no CI.
pub const RESPONDEU_HEADER: axum::http::HeaderName = axum::http::HeaderName::from_static("x-verticelab-respondeu");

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

/// Compara caminho com padrão: `{}` e `:nome` casam qualquer segmento. `{*}`, só no fim, casa um
/// ou mais segmentos (o resto do caminho, como `{rest:path}` do FastAPI e `*rest` do axum).
fn casa(padrao: &str, caminho: &str) -> bool {
    let mut p: Vec<&str> = padrao.trim_end_matches('/').split('/').collect();
    let c: Vec<&str> = caminho.trim_end_matches('/').split('/').collect();
    let resto = p.last() == Some(&"{*}");
    if resto {
        p.pop();
    }
    let tamanho_ok = if resto { c.len() > p.len() } else { p.len() == c.len() };
    tamanho_ok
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

/// Verdadeiro se a rota está pendente: o Rust tem o código, o Python responde.
pub fn pendente(metodo: &str, caminho: &str) -> bool {
    na_lista(&lista().pendentes, metodo, caminho)
}

/// Harness de paridade (scripts/paridade-http.py): com VERTICELAB_PARIDADE=1 no
/// ambiente (só no CI) e o cabeçalho X-VerticeLab-Paridade: rust, uma rota pendente
/// responde pelo Rust para ser comparada com o Python, sem ser liberada, leitura
/// ou escrita. Sem a chave no ambiente o cabeçalho é ignorado, e no servidor de
/// produção a chave não existe. Escrita passa a valer aqui porque, sem isso, o harness
/// comparava o Python com ele mesmo (a escrita ia para o Python mesmo com o cabeçalho).
pub fn paridade_pedida(chave_ligada: bool, cabecalho: Option<&str>, metodo: &str, caminho: &str) -> bool {
    chave_ligada && cabecalho == Some("rust") && pendente(metodo, caminho)
}

/// Rotas que leem o estado em memória do avaliador de alertas (ALERTS_NOW e o Tracker).
/// Quem atende é quem avalia: com VERTICELAB_AVALIADOR_ALERTAS=rust o Rust, senão o Python.
/// Ficam em `pendentes` no JSON; a troca do avaliador é que as tira do Python.
const DO_AVALIADOR: [(&str, &str); 2] = [("GET", "/api/alerts"), ("POST", "/api/alerts/delete")];

pub fn do_avaliador(metodo: &str, caminho: &str) -> bool {
    DO_AVALIADOR.iter().any(|(m, p)| m.eq_ignore_ascii_case(metodo) && casa(p, caminho))
}

/// Verdadeiro se a rota vai ao Rust porque o Rust é quem avalia os alertas.
pub fn pelo_avaliador(rust_avalia: bool, metodo: &str, caminho: &str) -> bool {
    rust_avalia && do_avaliador(metodo, caminho)
}

/// Liberadas e só-Rust seguem para o Rust. As demais rotas seguem para o Python.
pub async fn filtra(State(st): State<AppState>, req: Request, next: Next) -> Response {
    let caminho = req.uri().path().to_string();
    let metodo = req.method().as_str().to_string();
    let cabecalho = req
        .headers()
        .get("x-verticelab-paridade")
        .and_then(|v| v.to_str().ok())
        .map(str::to_string);
    let chave = std::env::var("VERTICELAB_PARIDADE").is_ok_and(|v| v == "1");
    let com_paridade = chave && cabecalho.as_deref() == Some("rust");
    // Pendente ganha de liberada com curinga: /api/catalog/suggestions não pode
    // cair em GET /api/catalog/{} liberado. Só o harness tira a pendente do Python.
    let do_laco = pelo_avaliador(crate::avaliador::rust_avalia(), &metodo, &caminho);
    if pendente(&metodo, &caminho) && !do_laco && !paridade_pedida(chave, cabecalho.as_deref(), &metodo, &caminho) {
        return crate::proxy::forward(&st.upstream, req).await;
    }
    let do_rust = do_laco
        || liberada(&metodo, &caminho)
        || so_no_rust(&metodo, &caminho)
        || sonda(&metodo, &caminho)
        || paridade_pedida(chave, cabecalho.as_deref(), &metodo, &caminho);
    if !do_rust {
        return crate::proxy::forward(&st.upstream, req).await;
    }
    // Corpo JSON que não se lê: o Python responde (o parser de lá gera a mensagem do 422),
    // e nada é gravado aqui. Só para corpo JSON; upload binário segue para o Rust.
    // Início e widgets: o Rust dá a mesma resposta (corpo_json.rs), depois da sessão.
    // O /dav não tem corpo JSON de API: PUT grava o arquivo como veio, seja qual for o tipo.
    let tipo = req
        .headers()
        .get(axum::http::header::CONTENT_TYPE)
        .and_then(|v| v.to_str().ok())
        .map(str::to_string);
    let req = if !caminho.starts_with("/dav/") && tipo.as_deref().is_some_and(|v| v.contains("json")) {
        let (partes, corpo) = req.into_parts();
        let bytes = match axum::body::to_bytes(corpo, LIMITE_CORPO_JSON).await {
            Ok(b) => b,
            Err(_) => return axum::response::IntoResponse::into_response((axum::http::StatusCode::PAYLOAD_TOO_LARGE, "Corpo grande demais.")),
        };
        let mut req = Request::from_parts(partes, axum::body::Body::from(bytes.clone()));
        if bytes.is_empty() || serde_json::from_slice::<serde_json::Value>(&bytes).is_err() {
            match crate::corpo_json::familia(&metodo, &caminho) {
                Some(crate::corpo_json::Familia::SemCorpo) => {}
                Some(crate::corpo_json::Familia::ComCorpo) if crate::corpo_json::tipo_json(tipo.as_deref().unwrap_or("")) => {
                    match crate::corpo_json::recusa(&bytes) {
                        crate::corpo_json::Decisao::Responde(status, corpo) => {
                            req.extensions_mut().insert(CorpoRecusado(status, corpo));
                        }
                        crate::corpo_json::Decisao::Repassa => return crate::proxy::forward(&st.upstream, req).await,
                    }
                }
                _ => return crate::proxy::forward(&st.upstream, req).await,
            }
        }
        req
    } else {
        req
    };
    let mut resposta = next.run(req).await;
    if com_paridade {
        // Prova para o harness: só sai no CI (chave ligada) e só quando o Rust atendeu.
        resposta
            .headers_mut()
            .insert(RESPONDEU_HEADER, axum::http::HeaderValue::from_static("rust"));
    }
    resposta
}

/// Resposta do FastAPI para o corpo JSON ilegível, guardada até a sessão ser conferida.
#[derive(Clone)]
struct CorpoRecusado(axum::http::StatusCode, serde_json::Value);

/// Por dentro da sessão, como no Python: sem login é 401, sem permissão 403, e só depois o 422.
pub async fn responde_corpo_recusado(mut req: Request, next: Next) -> Response {
    match req.extensions_mut().remove::<CorpoRecusado>() {
        Some(CorpoRecusado(status, corpo)) => axum::response::IntoResponse::into_response((status, axum::Json(corpo))),
        None => next.run(req).await,
    }
}

/// Limite de um corpo JSON lido para decidir a rota (1 MiB).
const LIMITE_CORPO_JSON: usize = 1024 * 1024;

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
    fn resto_do_caminho_casa_um_ou_mais_segmentos() {
        assert!(casa("/dav/{}/{*}", "/dav/fotos/a"));
        assert!(casa("/dav/{}/{*}", "/dav/fotos/a/b/c.jpg"));
        assert!(!casa("/dav/{}/{*}", "/dav/fotos"));
        assert!(!casa("/dav/{}/{*}", "/dav/fotos/"));
        assert!(!casa("/dav/{}/{*}", "/api/fotos/a"));
    }

    #[test]
    fn paridade_so_com_chave_cabecalho_e_leitura_pendente() {
        // POST /api/servidores é pendente: serve de exemplo de candidata (GET /api/servidores foi liberado).
        assert!(paridade_pedida(true, Some("rust"), "POST", "/api/servidores"));
        assert!(!paridade_pedida(false, Some("rust"), "POST", "/api/servidores"));
        assert!(!paridade_pedida(true, None, "POST", "/api/servidores"));
        assert!(!paridade_pedida(true, Some("python"), "POST", "/api/servidores"));
        // /api/app-backups/apps/{} foi liberada com paridade provada. [LeiturasFinal]
        assert!(liberada("GET", "/api/app-backups/apps/example"));
        assert!(!pendente("GET", "/api/app-backups/apps/example"));
        // Reveal com curinga foi liberado com paridade provada (fixture fake).
        assert!(liberada("POST", "/api/credentials/example/reveal"));
        assert!(!pendente("POST", "/api/credentials/example/reveal"));
        // Escrita pendente também vai ao Rust com a chave (CI); sem a chave, não.
        assert!(paridade_pedida(true, Some("rust"), "POST", "/api/publish"));
        assert!(!paridade_pedida(false, Some("rust"), "POST", "/api/publish"));
        // Auth/users: inventário honesto, sem promoção nesta frente. As 14 rotas
        // abaixo estão pendentes (Python responde); só o harness, com chave e
        // cabeçalho, pode pedir paridade ao Rust.
        for (metodo, caminho) in [
            ("DELETE", "/api/users/usuario-fixture"),
            ("GET", "/api/auth/totp"),
            ("GET", "/api/users"),
            ("POST", "/api/auth/language"),
            ("POST", "/api/auth/login"),
            ("POST", "/api/auth/login/totp"),
            ("POST", "/api/auth/logout"),
            ("POST", "/api/auth/password"),
            ("POST", "/api/auth/recover/confirm"),
            ("POST", "/api/auth/recover/request"),
            ("POST", "/api/auth/totp/disable"),
            ("POST", "/api/auth/totp/enable"),
            ("POST", "/api/auth/totp/setup"),
            ("POST", "/api/users"),
        ] {
            assert!(pendente(metodo, caminho), "{metodo} {caminho} deveria estar pendente");
            assert!(!liberada(metodo, caminho), "{metodo} {caminho} não pode estar liberada");
            assert!(paridade_pedida(true, Some("rust"), metodo, caminho));
            assert!(!paridade_pedida(false, Some("rust"), metodo, caminho));
        }
        // Rota que o Rust nem declara não entra.
        assert!(!paridade_pedida(true, Some("rust"), "GET", "/api/rota-inexistente"));
    }

    #[test]
    fn alertas_de_agora_sao_de_quem_avalia() {
        // GET /api/alerts e o excluir são liberadas, mas a lógica do avaliador ainda vale:
        // se o Rust avalia, essas rotas vão para o Rust com a flag; se não, seguem as regras normais.
        for (m, c) in [("GET", "/api/alerts"), ("POST", "/api/alerts/delete")] {
            assert!(liberada(m, c), "{m} {c}");
            assert!(do_avaliador(m, c), "{m} {c}");
            assert!(!pelo_avaliador(false, m, c));
            assert!(pelo_avaliador(true, m, c));
        }
        // Só essas duas: histórico e ajustes têm a própria liberação.
        assert!(!do_avaliador("GET", "/api/alerts/history"));
        assert!(!do_avaliador("PUT", "/api/alerts/delete"));
    }

    #[test]
    fn publicar_nunca_liberada_sem_prova_e_acao_de_container_liberada_com_prova() {
        // Alteram o servidor: só entram na lista com teste de paridade e decisão explícita.
        // POST /api/publish segue pendente, sem prova completa.
        assert!(!liberada("POST", "/api/publish"));
        // POST /api/containers/{}/action: paridade provada no job Compose do CI
        // (harness confere_containers_action), promovida para liberadas.
        assert!(liberada("POST", "/api/containers/web/action"));
        assert!(!pendente("POST", "/api/containers/web/action"));
    }
}

#[cfg(test)]
mod dav_portao {
    use super::*;

    const CAMINHOS: [&str; 2] = ["/dav/fotos", "/dav/fotos/ano/foto.jpg"];

    #[test]
    fn leitura_do_dav_liberadas_com_paridade_provada() {
        // GET, HEAD, OPTIONS e PROPFIND: liberados com paridade provada no CI.
        for metodo in ["GET", "HEAD", "OPTIONS", "PROPFIND"] {
            for caminho in CAMINHOS {
                assert!(liberada(metodo, caminho), "{metodo} {caminho} deveria estar em liberadas");
                assert!(!pendente(metodo, caminho), "{metodo} {caminho} não deveria estar em pendentes");
                assert!(!so_no_rust(metodo, caminho));
            }
        }
    }

    #[test]
    fn escritas_do_dav_liberadas_em_qualquer_nivel() {
        // PUT, DELETE e MKCOL: liberados com paridade provada no CI, em qualquer nível (/dav/{}/{*}).
        // Em /dav/{} o Rust responde 405 como o FastAPI, sem gravar nada.
        for metodo in ["PUT", "DELETE", "MKCOL"] {
            for caminho in ["/dav/fotos", "/dav/fotos/foto.jpg", "/dav/fotos/ano/mes/foto.jpg"] {
                assert!(liberada(metodo, caminho), "{metodo} {caminho} deveria estar em liberadas");
                assert!(!pendente(metodo, caminho), "{metodo} {caminho} não deveria estar em pendentes");
                assert!(!so_no_rust(metodo, caminho));
            }
        }
    }

    #[test]
    fn mover_copiar_bloquear_e_alterar_propriedades_nunca_vao_ao_rust() {
        for metodo in ["MOVE", "COPY", "LOCK", "UNLOCK", "PROPPATCH"] {
            for caminho in CAMINHOS {
                assert!(!liberada(metodo, caminho), "{metodo} {caminho} liberada indevidamente");
                assert!(!so_no_rust(metodo, caminho));
                assert!(!pendente(metodo, caminho), "{metodo} {caminho} não deveria estar em pendentes");
                assert!(!paridade_pedida(true, Some("rust"), metodo, caminho));
            }
        }
    }
}
