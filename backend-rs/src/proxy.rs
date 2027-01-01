//! Repasse de HTTP e WebSocket para o backend Python, enquanto ele ainda existe.
//!
//! O Rust fica na frente: rotas já portadas são respondidas aqui, e o resto passa por
//! este módulo para o Python (`upstream`). O repasse não olha login nem permissão: isso
//! fica nas rotas, com o caminho real da requisição (`uri`), nunca com o cabeçalho Host.
//! Ainda não está ligado ao servidor: o container continua executando só o Python.

use axum::{
    body::Body,
    extract::ws::{CloseFrame as AxCloseFrame, Message as AxMessage, WebSocket, WebSocketUpgrade},
    http::{header, HeaderMap, HeaderName, HeaderValue, Request, Response, StatusCode, Uri},
    response::IntoResponse,
};
use futures_util::{SinkExt, StreamExt};
use std::time::Duration;
use tokio_tungstenite::tungstenite::{
    client::IntoClientRequest, protocol::CloseFrame as TgCloseFrame, Message as TgMessage,
};

/// Cabeçalhos que pertencem a uma conexão só e não podem ser repassados (RFC 7230, seção 6.1).
const HOP_BY_HOP: [&str; 8] = [
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
];

/// Endereço do backend Python, ex.: `http://127.0.0.1:8000`.
#[derive(Clone, Debug)]
pub struct Upstream {
    base: String,
    client: reqwest::Client,
    /// Cliente sem normalização de URL: o `reqwest` resolve `..` e `%2e%2e` ao montar a URL,
    /// e o Python recebia `/etc` no lugar de `/dav/x/../../etc`.
    cru: HyperCliente,
    /// Com `VERTICELAB_SEM_PROXY=1`, nada é repassado ao Python: rota não portada responde 404.
    desligado: bool,
}

type HyperCliente = hyper_util::client::legacy::Client<
    hyper_util::client::legacy::connect::HttpConnector,
    Body,
>;

impl Upstream {
    pub fn new(base: &str) -> Self {
        let client = reqwest::Client::builder()
            .redirect(reqwest::redirect::Policy::none())
            .timeout(Duration::from_secs(120))
            .build()
            .expect("cliente HTTP do repasse");
        let cru = hyper_util::client::legacy::Client::builder(hyper_util::rt::TokioExecutor::new())
            .build_http();
        let desligado = std::env::var("VERTICELAB_SEM_PROXY")
            .map(|v| matches!(v.trim(), "1" | "true" | "sim"))
            .unwrap_or(false);
        Self { base: base.trim_end_matches('/').to_string(), client, cru, desligado }
    }

    /// GET de um JSON do Python, com prazo curto. Qualquer falha vira None.
    pub async fn get_json(&self, caminho: &str) -> Option<serde_json::Value> {
        let resposta = self
            .client
            .get(format!("{}{}", self.base, caminho))
            .timeout(Duration::from_secs(5))
            .send()
            .await
            .ok()?;
        if !resposta.status().is_success() {
            return None;
        }
        resposta.json::<serde_json::Value>().await.ok()
    }

    pub fn base(&self) -> &str {
        &self.base
    }
}

/// Endereço completo no backend: mesmo caminho e mesma query da requisição original.
pub fn target_url(base: &str, uri: &Uri) -> String {
    let path_and_query = uri.path_and_query().map(|pq| pq.as_str()).unwrap_or("/");
    format!("{base}{path_and_query}")
}

pub fn is_hop_by_hop(name: &HeaderName) -> bool {
    HOP_BY_HOP.iter().any(|h| name.as_str().eq_ignore_ascii_case(h))
}

/// Cabeçalhos de requisição que seguem para o Python. Host segue como o cliente mandou: o Python
/// compara com o Host e o Origin (anti cross-site no terminal), então precisa do valor original.
pub fn request_headers(incoming: &HeaderMap) -> HeaderMap {
    let mut out = HeaderMap::new();
    for (name, value) in incoming {
        if is_hop_by_hop(name) {
            continue;
        }
        out.append(name.clone(), value.clone());
    }
    out
}

/// Cabeçalhos de resposta que voltam ao navegador.
pub fn response_headers(upstream: &HeaderMap) -> HeaderMap {
    let mut out = HeaderMap::new();
    for (name, value) in upstream {
        if is_hop_by_hop(name) {
            continue;
        }
        out.append(name.clone(), value.clone());
    }
    out
}

/// Repassa uma requisição HTTP e devolve a resposta do backend, em fluxo (sem juntar tudo na memória).
/// Prazo total do repasse, como o `timeout` do `reqwest` que existia antes: cobre o envio,
/// os cabeçalhos e o corpo da resposta inteira.
const PRAZO_DO_REPASSE: Duration = Duration::from_secs(120);

pub async fn forward(upstream: &Upstream, req: Request<Body>) -> Response<Body> {
    forward_com_prazo(upstream, req, PRAZO_DO_REPASSE).await
}

async fn forward_com_prazo(upstream: &Upstream, req: Request<Body>, prazo: Duration) -> Response<Body> {
    if upstream.desligado {
        return StatusCode::NOT_FOUND.into_response();
    }
    let (parts, body) = req.into_parts();
    let url = target_url(&upstream.base, &parts.uri);
    let Ok(uri) = url.parse::<Uri>() else {
        return (StatusCode::BAD_REQUEST, "Caminho inválido.").into_response();
    };
    let limite = tokio::time::Instant::now() + prazo;
    let mut pedido = Request::new(body);
    *pedido.method_mut() = parts.method.clone();
    *pedido.uri_mut() = uri;
    *pedido.headers_mut() = request_headers(&parts.headers);
    match tokio::time::timeout_at(limite, upstream.cru.request(pedido)).await {
        Ok(Ok(resp)) => {
            let (partes, corpo) = resp.into_parts();
            let mut out = Response::new(limita_ate(Body::new(corpo), limite));
            *out.status_mut() = partes.status;
            *out.headers_mut() = response_headers(&partes.headers);
            out
        }
        _ => (StatusCode::BAD_GATEWAY, "O backend não respondeu.").into_response(),
    }
}

/// Corta o corpo da resposta quando o prazo total acaba, mesmo no meio do fluxo.
fn limita_ate(corpo: Body, limite: tokio::time::Instant) -> Body {
    let fluxo = Box::pin(corpo.into_data_stream());
    let estado = (fluxo, false);
    Body::from_stream(futures_util::stream::unfold(estado, move |(mut fluxo, parou)| async move {
        if parou {
            return None;
        }
        match tokio::time::timeout_at(limite, fluxo.next()).await {
            Ok(Some(Ok(pedaco))) => Some((Ok::<_, std::io::Error>(pedaco), (fluxo, false))),
            Ok(Some(Err(erro))) => Some((Err(std::io::Error::other(erro)), (fluxo, true))),
            Ok(None) => None,
            Err(_) => Some((
                Err(std::io::Error::new(std::io::ErrorKind::TimedOut, "prazo do repasse")),
                (fluxo, true),
            )),
        }
    }))
}

fn to_tungstenite(msg: AxMessage) -> TgMessage {
    match msg {
        AxMessage::Text(t) => TgMessage::Text(t),
        AxMessage::Binary(b) => TgMessage::Binary(b),
        AxMessage::Ping(p) => TgMessage::Ping(p),
        AxMessage::Pong(p) => TgMessage::Pong(p),
        AxMessage::Close(c) => TgMessage::Close(c.map(|c| TgCloseFrame {
            code: c.code.into(),
            reason: c.reason.into(),
        })),
    }
}

fn to_axum(msg: TgMessage) -> Option<AxMessage> {
    Some(match msg {
        TgMessage::Text(t) => AxMessage::Text(t),
        TgMessage::Binary(b) => AxMessage::Binary(b),
        TgMessage::Ping(p) => AxMessage::Ping(p),
        TgMessage::Pong(p) => AxMessage::Pong(p),
        TgMessage::Close(c) => AxMessage::Close(c.map(|c| AxCloseFrame {
            code: c.code.into(),
            reason: c.reason.to_string().into(),
        })),
        TgMessage::Frame(_) => return None,
    })
}

/// Atualiza o WebSocket do navegador e o do backend, mensagem por mensagem, nos dois sentidos.
/// `path_and_query` é o caminho real (ex.: `/ws/terminal/web`). O cookie de sessão segue junto.
pub async fn ws_forward(
    upstream: &Upstream,
    ws: WebSocketUpgrade,
    path_and_query: &str,
    headers: &HeaderMap,
) -> Response<Body> {
    if upstream.desligado {
        return StatusCode::NOT_FOUND.into_response();
    }
    let ws_base = if let Some(rest) = upstream.base.strip_prefix("https://") {
        format!("wss://{rest}")
    } else if let Some(rest) = upstream.base.strip_prefix("http://") {
        format!("ws://{rest}")
    } else {
        return (StatusCode::BAD_GATEWAY, "Endereço do backend inválido.").into_response();
    };
    let url = format!("{ws_base}{path_and_query}");
    let mut req = match url.into_client_request() {
        Ok(r) => r,
        Err(_) => return (StatusCode::BAD_GATEWAY, "Endereço do backend inválido.").into_response(),
    };
    // Cookie de sessão, Host e Origin do navegador: o terminal do Python confere a origem.
    for name in [header::COOKIE, header::HOST, header::ORIGIN] {
        if let Some(v) = headers.get(&name) {
            req.headers_mut().insert(name, v.clone());
        }
    }
    // Conecta ao backend antes de aceitar o navegador: se o Python recusar (origem, sessão),
    // o navegador também não abre, como aconteceria sem o Rust na frente.
    let Ok((backend, _)) = tokio_tungstenite::connect_async(req).await else {
        return (StatusCode::BAD_GATEWAY, "O backend recusou o terminal.").into_response();
    };
    ws.on_upgrade(move |client| async move {
        bridge(client, backend).await;
    })
}

async fn bridge<B>(client: WebSocket, backend: tokio_tungstenite::WebSocketStream<B>)
where
    B: tokio::io::AsyncRead + tokio::io::AsyncWrite + Unpin,
{
    let (mut client_tx, mut client_rx) = client.split();
    let (mut backend_tx, mut backend_rx) = backend.split();
    let to_backend = async {
        while let Some(Ok(msg)) = client_rx.next().await {
            let close = matches!(msg, AxMessage::Close(_));
            if backend_tx.send(to_tungstenite(msg)).await.is_err() || close {
                break;
            }
        }
        let _ = backend_tx.close().await;
    };
    let to_client = async {
        while let Some(Ok(msg)) = backend_rx.next().await {
            let Some(out) = to_axum(msg) else { continue };
            let close = matches!(out, AxMessage::Close(_));
            if client_tx.send(out).await.is_err() || close {
                break;
            }
        }
        let _ = client_tx.close().await;
    };
    tokio::select! {
        _ = to_backend => {}
        _ = to_client => {}
    }
}


#[cfg(test)]
mod tests {
    use super::*;
    use axum::{
        extract::ws::Message,
        routing::{any, get},
        Router,
    };
    use serde_json::{json, Value};
    use tokio::net::TcpListener;

    /// Backend de teste: devolve o que recebeu, para conferir o repasse.
    async fn echo_http(req: Request<Body>) -> Response<Body> {
        let (parts, body) = req.into_parts();
        let bytes = axum::body::to_bytes(body, usize::MAX).await.unwrap();
        let body_text = String::from_utf8_lossy(&bytes).to_string();
        let cookie = parts
            .headers
            .get(header::COOKIE)
            .and_then(|v| v.to_str().ok())
            .unwrap_or("")
            .to_string();
        let host = parts.headers.get(header::HOST).and_then(|v| v.to_str().ok()).unwrap_or("").to_string();
        let payload = json!({
            "method": parts.method.as_str(),
            "path": parts.uri.to_string(),
            "body": body_text,
            "cookie": cookie,
            "host": host,
        });
        let mut resp = Response::new(Body::from(payload.to_string()));
        resp.headers_mut().insert(header::SET_COOKIE, HeaderValue::from_static("s=1; HttpOnly"));
        resp.headers_mut().insert(header::CONNECTION, HeaderValue::from_static("close"));
        resp
    }

    async fn spawn(app: Router) -> String {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        tokio::spawn(async move { axum::serve(listener, app).await.unwrap() });
        format!("http://{addr}")
    }

    #[test]
    fn monta_o_endereco_com_caminho_e_query() {
        let uri: Uri = "/api/x?y=1&z=2".parse().unwrap();
        assert_eq!(target_url("http://127.0.0.1:8000", &uri), "http://127.0.0.1:8000/api/x?y=1&z=2");
    }

    #[test]
    fn descarta_cabecalhos_de_conexao_mas_mantem_host() {
        let mut h = HeaderMap::new();
        h.insert(header::HOST, HeaderValue::from_static("evil.example"));
        h.insert(header::CONNECTION, HeaderValue::from_static("keep-alive"));
        h.insert(header::COOKIE, HeaderValue::from_static("s=abc"));
        let out = request_headers(&h);
        assert_eq!(out.get(header::HOST).unwrap(), "evil.example");
        assert!(out.get(header::CONNECTION).is_none());
        assert_eq!(out.get(header::COOKIE).unwrap(), "s=abc");
    }

    /// Socket cru: manda a linha de requisição exata e devolve o corpo da resposta.
    async fn cru(addr: &str, linha: &str) -> String {
        use tokio::io::{AsyncReadExt, AsyncWriteExt};
        let mut s = tokio::net::TcpStream::connect(addr.trim_start_matches("http://")).await.unwrap();
        s.write_all(format!("{linha}\r\nHost: t\r\nConnection: close\r\n\r\n").as_bytes()).await.unwrap();
        let mut bruto = Vec::new();
        s.read_to_end(&mut bruto).await.unwrap();
        String::from_utf8_lossy(&bruto).into_owned()
    }

    #[tokio::test]
    async fn caminho_com_voltar_chega_ao_backend_cru() {
        let upstream = spawn(Router::new().fallback(any(echo_http))).await;
        let up = Upstream::new(&upstream);
        let front = spawn(Router::new().fallback(any(move |req: Request<Body>| {
            let up = up.clone();
            async move { forward(&up, req).await }
        })))
        .await;
        for (enviado, esperado) in [
            ("/dav/paridade-fotos/../../etc", "/dav/paridade-fotos/../../etc"),
            ("/dav/paridade-fotos/%2e%2e/%2e%2e/etc", "/dav/paridade-fotos/%2e%2e/%2e%2e/etc"),
            ("/dav/x/..", "/dav/x/.."),
        ] {
            let resp = cru(&front, &format!("GET {enviado} HTTP/1.1")).await;
            let corpo = resp.split("\r\n\r\n").nth(1).unwrap_or("");
            let v: Value = serde_json::from_str(corpo).unwrap();
            assert_eq!(v["path"], esperado, "{enviado}");
        }
    }

    #[tokio::test]
    async fn repasse_nao_segue_redirecionamento() {
        use std::sync::atomic::{AtomicUsize, Ordering};
        use std::sync::Arc;
        let hits = Arc::new(AtomicUsize::new(0));
        let h = hits.clone();
        let base = spawn(Router::new().route(
            "/r",
            any(move || {
                let h = h.clone();
                async move {
                    h.fetch_add(1, Ordering::SeqCst);
                    (StatusCode::FOUND, [(header::LOCATION, "/destino")], "")
                }
            }),
        ))
        .await;
        let up = Upstream::new(&base);
        let req = Request::builder().uri("/r").body(Body::empty()).unwrap();
        let resp = forward(&up, req).await;
        assert_eq!(resp.status(), StatusCode::FOUND);
        assert_eq!(resp.headers().get(header::LOCATION).unwrap(), "/destino");
        assert_eq!(hits.load(Ordering::SeqCst), 1, "não pode seguir o redirecionamento");
    }

    #[tokio::test]
    async fn repasse_mantem_cabecalhos_repetidos() {
        let base = spawn(Router::new().route(
            "/c",
            any(|| async {
                let mut r = Response::new(Body::empty());
                r.headers_mut().append(header::SET_COOKIE, HeaderValue::from_static("a=1; HttpOnly"));
                r.headers_mut().append(header::SET_COOKIE, HeaderValue::from_static("b=2; HttpOnly"));
                r
            }),
        ))
        .await;
        let up = Upstream::new(&base);
        let resp = forward(&up, Request::builder().uri("/c").body(Body::empty()).unwrap()).await;
        let cookies: Vec<_> = resp.headers().get_all(header::SET_COOKIE).iter().collect();
        assert_eq!(cookies.len(), 2);
    }

    #[tokio::test]
    async fn prazo_total_corta_corpo_lento() {
        let base = spawn(Router::new().route(
            "/lento",
            any(|| async {
                let partes = futures_util::stream::unfold(0u32, |n| async move {
                    if n >= 50 {
                        return None;
                    }
                    tokio::time::sleep(Duration::from_millis(100)).await;
                    Some((Ok::<_, std::io::Error>(axum::body::Bytes::from("x")), n + 1))
                });
                Response::new(Body::from_stream(partes))
            }),
        ))
        .await;
        let up = Upstream::new(&base);
        let req = Request::builder().uri("/lento").body(Body::empty()).unwrap();
        let resp = forward_com_prazo(&up, req, Duration::from_millis(500)).await;
        assert_eq!(resp.status(), StatusCode::OK);
        let r = axum::body::to_bytes(resp.into_body(), usize::MAX).await;
        assert!(r.is_err(), "o corpo lento tem de ser cortado pelo prazo total");
    }

    #[tokio::test]
    async fn repasse_envia_upload_grande_em_fluxo() {
        let base = spawn(Router::new().route(
            "/eco",
            any(|req: Request<Body>| async move { Response::new(req.into_body()) }),
        ))
        .await;
        let up = Upstream::new(&base);
        let corpo = vec![7u8; 3 * 1024 * 1024];
        let req = Request::builder().method("POST").uri("/eco").body(Body::from(corpo.clone())).unwrap();
        let resp = forward(&up, req).await;
        let bytes = axum::body::to_bytes(resp.into_body(), usize::MAX).await.unwrap();
        assert_eq!(bytes.len(), corpo.len());
        assert!(bytes.iter().all(|b| *b == 7));
    }

    #[tokio::test]
    async fn repasse_devolve_resposta_em_pedacos() {
        use futures_util::stream;
        let base = spawn(Router::new().route(
            "/s",
            any(|| async {
                let partes = stream::iter(vec![
                    Ok::<_, std::io::Error>(axum::body::Bytes::from("data: um\n\n")),
                    Ok(axum::body::Bytes::from("data: dois\n\n")),
                ]);
                Response::new(Body::from_stream(partes))
            }),
        ))
        .await;
        let up = Upstream::new(&base);
        let resp = forward(&up, Request::builder().uri("/s").body(Body::empty()).unwrap()).await;
        let bytes = axum::body::to_bytes(resp.into_body(), usize::MAX).await.unwrap();
        assert_eq!(&bytes[..], b"data: um\n\ndata: dois\n\n");
    }

    #[tokio::test]
    async fn python_fora_do_ar_vira_502() {
        let up = Upstream::new("http://127.0.0.1:1");
        let resp = forward(&up, Request::builder().uri("/api/x").body(Body::empty()).unwrap()).await;
        assert_eq!(resp.status(), StatusCode::BAD_GATEWAY);
    }

    #[tokio::test]
    async fn repassa_metodo_caminho_corpo_e_cookie() {
        let base = spawn(Router::new().fallback(any(echo_http))).await;
        let up = Upstream::new(&base);
        let req = Request::builder()
            .method("POST")
            .uri("/api/x?y=1")
            .header(header::HOST, "painel.local")
            .header(header::COOKIE, "s=abc")
            .body(Body::from("oi"))
            .unwrap();
        let resp = forward(&up, req).await;
        assert_eq!(resp.status(), StatusCode::OK);
        assert_eq!(resp.headers().get(header::SET_COOKIE).unwrap(), "s=1; HttpOnly");
        assert!(resp.headers().get(header::CONNECTION).is_none());
        let bytes = axum::body::to_bytes(resp.into_body(), usize::MAX).await.unwrap();
        let v: Value = serde_json::from_slice(&bytes).unwrap();
        assert_eq!(v["method"], "POST");
        assert_eq!(v["path"], "/api/x?y=1");
        assert_eq!(v["body"], "oi");
        assert_eq!(v["cookie"], "s=abc");
        assert_eq!(v["host"], "painel.local");
    }

    #[tokio::test]
    async fn backend_fora_do_ar_vira_502() {
        let up = Upstream::new("http://127.0.0.1:9");
        let req = Request::builder().uri("/api/health").body(Body::empty()).unwrap();
        assert_eq!(forward(&up, req).await.status(), StatusCode::BAD_GATEWAY);
    }

    #[tokio::test]
    async fn repassa_websocket_nos_dois_sentidos() {
        // Backend: ecoa cada mensagem de texto.
        let backend_app = Router::new().route(
            "/ws/terminal/web",
            get(|ws: axum::extract::ws::WebSocketUpgrade| async move {
                ws.on_upgrade(|mut socket| async move {
                    while let Some(Ok(msg)) = socket.recv().await {
                        if let Message::Text(t) = msg {
                            let _ = socket.send(Message::Text(format!("eco:{t}"))).await;
                        }
                    }
                })
            }),
        );
        let backend = spawn(backend_app).await;
        let up = Upstream::new(&backend);

        // Proxy: o mesmo caminho, repassado ao backend.
        let proxy_app = Router::new().route(
            "/ws/terminal/web",
            get(move |ws: WebSocketUpgrade, headers: HeaderMap| {
                let up = up.clone();
                async move { ws_forward(&up, ws, "/ws/terminal/web", &headers).await }
            }),
        );
        let proxy = spawn(proxy_app).await;

        let (mut client, _) = tokio_tungstenite::connect_async(format!("{}/ws/terminal/web", proxy.replacen("http", "ws", 1)))
            .await
            .unwrap();
        client.send(TgMessage::Text("ls".into())).await.unwrap();
        let got = client.next().await.unwrap().unwrap();
        assert_eq!(got, TgMessage::Text("eco:ls".into()));
    }
}
