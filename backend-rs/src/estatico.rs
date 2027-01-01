//! [R12] Serve o front compilado (frontend/dist) direto pelo Rust, com as mesmas regras do
//! `frontend_fallback` de app/main.py: `/` e rotas da SPA recebem index.html; arquivo que existe
//! vai com o cache certo; caminho com extensão que não existe é 404 em JSON, nunca HTML.
//! Só responde GET e HEAD. Rotas da API, /static, /legado e WebSocket seguem para o Python
//! (retorno `None`), assim como qualquer caminho quando o dist não está compilado (o Python dá 503).

use std::path::{Component, Path, PathBuf};

use axum::{
    http::{header, HeaderValue, Method, StatusCode},
    response::{IntoResponse, Response},
    Json,
};
use serde_json::json;

/// Arquivos que apontam para a versão atual: nunca presos em cache.
const SEM_CACHE: [&str; 3] = ["sw.js", "manifest.webmanifest", "index.html"];

/// Prefixos que nunca são do front: vão para o Python como antes.
const DO_PYTHON: [&str; 4] = ["api/", "static/", "legado", "ws/"];

/// Tipo MIME pela extensão, só para o que o front compilado usa.
pub fn tipo_mime(caminho: &Path) -> &'static str {
    match caminho.extension().and_then(|e| e.to_str()).unwrap_or("") {
        "html" => "text/html; charset=utf-8",
        "js" | "mjs" => "text/javascript; charset=utf-8",
        "css" => "text/css; charset=utf-8",
        "json" | "webmanifest" => "application/json",
        "svg" => "image/svg+xml",
        "png" => "image/png",
        "jpg" | "jpeg" => "image/jpeg",
        "gif" => "image/gif",
        "webp" => "image/webp",
        "ico" => "image/x-icon",
        "woff" => "font/woff",
        "woff2" => "font/woff2",
        "txt" => "text/plain; charset=utf-8",
        _ => "application/octet-stream",
    }
}

fn cache_do_arquivo(caminho: &Path) -> Option<&'static str> {
    let nome = caminho.file_name().and_then(|n| n.to_str()).unwrap_or("");
    if SEM_CACHE.contains(&nome) {
        return Some("no-cache");
    }
    let pai = caminho.parent().and_then(|p| p.file_name()).and_then(|n| n.to_str()).unwrap_or("");
    if pai == "assets" {
        return Some("public, max-age=31536000, immutable");
    }
    None
}

fn nao_encontrado() -> Response {
    (StatusCode::NOT_FOUND, Json(json!({"detail": "Não encontrado."}))).into_response()
}

/// Caminho relativo seguro dentro do dist: sem `..`, sem raiz, sem barra invertida.
fn caminho_seguro(relativo: &str) -> Option<PathBuf> {
    if relativo.contains('\\') || relativo.contains('\0') {
        return None;
    }
    let mut saida = PathBuf::new();
    for parte in Path::new(relativo).components() {
        match parte {
            Component::Normal(p) => saida.push(p),
            Component::CurDir => {}
            _ => return None,
        }
    }
    Some(saida)
}

/// Decide a resposta do front. `None` = não é caso do front: encaminhar ao Python.
/// `caminho` é o path da requisição sem a barra inicial (`""` para `/`).
pub fn resposta(dist: &Path, metodo: &Method, caminho: &str) -> Option<Response> {
    if metodo != Method::GET && metodo != Method::HEAD {
        return None;
    }
    if DO_PYTHON.iter().any(|p| caminho == p.trim_end_matches('/') || caminho.starts_with(p)) {
        return None;
    }
    let index = dist.join("index.html");
    if !index.is_file() {
        return None;
    }
    let Some(relativo) = caminho_seguro(caminho) else {
        return Some(nao_encontrado());
    };
    let candidato = dist.join(&relativo);
    if candidato.is_file() {
        return Some(arquivo(&candidato));
    }
    if relativo.extension().is_some() && !caminho.is_empty() {
        return Some(nao_encontrado());
    }
    Some(arquivo(&index))
}

fn arquivo(caminho: &PathBuf) -> Response {
    match std::fs::read(caminho) {
        Ok(corpo) => {
            let mut resp = Response::new(axum::body::Body::from(corpo));
            let headers = resp.headers_mut();
            headers.insert(header::CONTENT_TYPE, HeaderValue::from_static(tipo_mime(caminho)));
            if let Some(cache) = cache_do_arquivo(caminho) {
                headers.insert(header::CACHE_CONTROL, HeaderValue::from_static(cache));
            }
            resp
        }
        Err(_) => nao_encontrado(),
    }
}

#[cfg(test)]
mod testes {
    use super::*;
    use std::fs;

    fn dist_de_teste(nome: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("vl-estatico-{nome}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("assets")).unwrap();
        fs::write(dir.join("index.html"), "<html>painel</html>").unwrap();
        fs::write(dir.join("sw.js"), "self").unwrap();
        fs::write(dir.join("assets/app-1a2b.js"), "console.log(1)").unwrap();
        fs::write(dir.join("favicon.svg"), "<svg/>").unwrap();
        dir
    }

    fn status(r: &Option<Response>) -> Option<u16> {
        r.as_ref().map(|x| x.status().as_u16())
    }

    #[test]
    fn raiz_e_rota_da_spa_recebem_index_sem_cache() {
        let d = dist_de_teste("raiz");
        for caminho in ["", "apps", "host/disco/1"] {
            let r = resposta(&d, &Method::GET, caminho).unwrap();
            assert_eq!(r.status(), StatusCode::OK);
            assert_eq!(r.headers()[header::CACHE_CONTROL], "no-cache");
            assert!(r.headers()[header::CONTENT_TYPE].to_str().unwrap().starts_with("text/html"));
        }
    }

    #[test]
    fn asset_com_hash_vai_com_cache_longo() {
        let d = dist_de_teste("asset");
        let r = resposta(&d, &Method::GET, "assets/app-1a2b.js").unwrap();
        assert_eq!(r.status(), StatusCode::OK);
        assert_eq!(r.headers()[header::CACHE_CONTROL], "public, max-age=31536000, immutable");
        assert!(r.headers()[header::CONTENT_TYPE].to_str().unwrap().starts_with("text/javascript"));
    }

    #[test]
    fn sw_js_nunca_vai_com_cache() {
        let d = dist_de_teste("sw");
        let r = resposta(&d, &Method::GET, "sw.js").unwrap();
        assert_eq!(r.headers()[header::CACHE_CONTROL], "no-cache");
    }

    #[test]
    fn arquivo_sem_cache_definido_nao_recebe_cabecalho() {
        let d = dist_de_teste("svg");
        let r = resposta(&d, &Method::GET, "favicon.svg").unwrap();
        assert!(r.headers().get(header::CACHE_CONTROL).is_none());
        assert_eq!(r.headers()[header::CONTENT_TYPE], "image/svg+xml");
    }

    #[test]
    fn extensao_inexistente_e_404_json_nao_html() {
        let d = dist_de_teste("404");
        let r = resposta(&d, &Method::GET, "assets/nao-existe.js").unwrap();
        assert_eq!(r.status(), StatusCode::NOT_FOUND);
    }

    #[test]
    fn api_static_legado_e_ws_seguem_para_o_python() {
        let d = dist_de_teste("python");
        for caminho in ["api/apps", "api", "static/x.js", "legado", "ws/terminal/a"] {
            assert!(resposta(&d, &Method::GET, caminho).is_none(), "{caminho}");
        }
    }

    #[test]
    fn metodo_que_nao_e_get_segue_para_o_python() {
        let d = dist_de_teste("metodo");
        assert!(resposta(&d, &Method::POST, "apps").is_none());
    }

    #[test]
    fn sem_dist_compilado_segue_para_o_python_que_da_503() {
        let vazio = std::env::temp_dir().join(format!("vl-estatico-vazio-{}", std::process::id()));
        let _ = fs::remove_dir_all(&vazio);
        fs::create_dir_all(&vazio).unwrap();
        assert!(resposta(&vazio, &Method::GET, "").is_none());
    }

    #[test]
    fn travessia_de_diretorio_e_negada() {
        let d = dist_de_teste("travessia");
        assert_eq!(status(&resposta(&d, &Method::GET, "../etc/passwd")), Some(404));
        assert_eq!(status(&resposta(&d, &Method::GET, "a\\b")), Some(404));
    }
}
