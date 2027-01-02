//! [R11] Item 2: handlers HTTP de auth em Rust, SÓ PARA TESTE. Este arquivo é compilado apenas com
//! `cfg(test)`. Não há roteador de produção: o main.rs não monta nada daqui. O teste de paridade
//! sobe este roteador numa porta local e compara cada resposta com a seção "http" do fixture,
//! gerada pelo app Python com TestClient (scripts/gerar_auth_r11_http.py).

use axum::{
    extract::{Path, State},
    http::{HeaderMap, StatusCode},
    response::{IntoResponse, Response},
    routing::{delete, get, post},
    Json, Router,
};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use rand::{rngs::OsRng, RngCore};
use serde::Deserialize;
use serde_json::{json, Map, Value};
use std::{collections::HashMap, sync::{Arc, Mutex}};

use crate::auth::{hash_password, verify_password};
use crate::auth_r11::{
    bloqueado, chave_sessao, codigo_em, confirma_ativacao, confirma_recuperacao, envia_codigo,
    gera_recuperacao, pede_recuperacao, tenta_pendente, usuario_da_sessao, valida_criacao, valida_remocao,
    valida_troca_senha, Envio, Pendente, Recuperacao, SegundoFator,
};

const COOKIE: &str = "vl_session";
const SESSAO_TTL: f64 = 12.0 * 3600.0;
const MENSAGEM_SO_ADMIN_ROTA: &str = "Só administradores podem fazer isto.";
const IDIOMAS: [&str; 3] = ["en", "pt-BR", "es"];

pub struct Estado {
    pub store: Map<String, Value>,
    pub sessoes: HashMap<String, (String, f64)>,
    pub falhas: Vec<f64>,
    pub pendentes: HashMap<String, Pendente>,
    pub recuperacao: HashMap<String, Recuperacao>,
    pub agora: f64,
    pub segredo_teste: String,
}

type Est = Arc<Mutex<Estado>>;

/// Canal de envio sem nenhum canal ligado: o código não sai daqui e não vai para log.
struct SemCanal;
impl Envio for SemCanal {
    fn envia(&mut self, _usuario: &str, _texto: &str) -> bool {
        false
    }
}

fn aleatorio_urlsafe(n: usize) -> String {
    let mut b = vec![0u8; n];
    OsRng.fill_bytes(&mut b);
    URL_SAFE_NO_PAD.encode(b)
}

fn detalhe(status: u16, msg: &str) -> Response {
    (StatusCode::from_u16(status).unwrap(), Json(json!({ "detail": msg }))).into_response()
}

fn token_do_cabecalho(headers: &HeaderMap) -> Option<String> {
    let texto = headers.get("cookie")?.to_str().ok()?;
    texto
        .split(';')
        .map(str::trim)
        .find_map(|p| p.strip_prefix(&format!("{}=", COOKIE)).map(str::to_string))
        .filter(|t| !t.is_empty())
}

fn usuario_da_requisicao(e: &Estado, headers: &HeaderMap) -> Option<String> {
    usuario_da_sessao(&e.sessoes, &token_do_cabecalho(headers)?, e.agora)
}

fn papel(e: &Estado, usuario: &str) -> String {
    e.store
        .get(usuario)
        .and_then(|r| r.get("role").and_then(|x| x.as_str()))
        .unwrap_or("admin")
        .to_string()
}

fn cria_sessao(e: &mut Estado, usuario: &str) -> String {
    let token = aleatorio_urlsafe(32);
    let expira = e.agora + SESSAO_TTL;
    e.sessoes.insert(chave_sessao(&token), (usuario.to_string(), expira));
    token
}

fn com_cookie(corpo: Value, token: &str) -> Response {
    let mut r = Json(corpo).into_response();
    let valor = format!("{}={}; Max-Age=43200; HttpOnly; Path=/; SameSite=Strict", COOKIE, token);
    r.headers_mut().insert("set-cookie", valor.parse().unwrap());
    r
}

fn lista_usuarios(e: &Estado) -> Value {
    let mut nomes: Vec<&String> = e.store.keys().collect();
    nomes.sort();
    Value::Array(
        nomes
            .into_iter()
            .map(|n| {
                let r = &e.store[n];
                json!({
                    "username": n,
                    "role": r.get("role").and_then(|x| x.as_str()).unwrap_or("admin"),
                    "language": r.get("language").and_then(|x| x.as_str()).unwrap_or("pt-BR"),
                    "created_at": r.get("created_at").cloned().unwrap_or(Value::Null),
                    "must_change_password": r.get("must_change_password").and_then(|x| x.as_bool()).unwrap_or(false),
                })
            })
            .collect(),
    )
}

fn segundo_fator_de(store: &Map<String, Value>, usuario: &str) -> Option<SegundoFator> {
    let t = store.get(usuario)?.get("totp")?;
    Some(SegundoFator {
        segredo: t["secret"].as_str()?.to_string(),
        ultimo: t["last_counter"].as_i64().unwrap_or(-1),
        recuperacao: t["recovery"].as_array()?.iter().filter_map(|h| h.as_str().map(str::to_string)).collect(),
    })
}

fn grava_segundo_fator(store: &mut Map<String, Value>, usuario: &str, sf: &SegundoFator) {
    if let Some(conta) = store.get_mut(usuario).and_then(|c| c.as_object_mut()) {
        if let Some(t) = conta.get_mut("totp").and_then(|t| t.as_object_mut()) {
            t.insert("last_counter".into(), json!(sf.ultimo));
            t.insert("recovery".into(), json!(sf.recuperacao));
        }
    }
}

fn bloqueio(e: &Estado) -> Option<Response> {
    bloqueado(&e.falhas, e.agora).then(|| detalhe(429, "Muitas tentativas. Aguarde 5 minutos."))
}

#[derive(Deserialize)]
struct Login {
    username: String,
    password: String,
}

async fn login(State(est): State<Est>, Json(req): Json<Login>) -> Response {
    let mut e = est.lock().unwrap();
    if let Some(r) = bloqueio(&e) {
        return r;
    }
    let usuario = req.username.trim().to_string();
    let confere = e
        .store
        .get(&usuario)
        .and_then(|r| r.get("password").and_then(|p| p.as_str()))
        .is_some_and(|h| verify_password(&req.password, h));
    if !confere {
        let agora = e.agora;
        e.falhas.push(agora);
        return detalhe(401, "Usuário ou senha inválidos.");
    }
    e.falhas.clear();
    let tem_segundo_fator = e.store[&usuario].get("totp").is_some();
    if tem_segundo_fator {
        let token = aleatorio_urlsafe(32);
        let expira = e.agora + 300.0;
        e.pendentes.insert(chave_sessao(&token), Pendente { usuario: usuario.clone(), expira, tentativas: 0 });
        return Json(json!({ "status": "totp_required", "pending": token })).into_response();
    }
    let token = cria_sessao(&mut e, &usuario);
    let must = e.store[&usuario].get("must_change_password").and_then(|x| x.as_bool()).unwrap_or(false);
    com_cookie(json!({ "username": usuario, "must_change_password": must }), &token)
}

#[derive(Deserialize)]
struct SegundaEtapa {
    pending: String,
    code: String,
}

async fn login_totp(State(est): State<Est>, Json(req): Json<SegundaEtapa>) -> Response {
    let mut e = est.lock().unwrap();
    if let Some(r) = bloqueio(&e) {
        return r;
    }
    let chave = chave_sessao(&req.pending);
    let mut slot = e.pendentes.remove(&chave);
    let mut resultado = None;
    if let Some(usuario) = slot.as_ref().map(|p| p.usuario.clone()) {
        if let Some(mut sf) = segundo_fator_de(&e.store, &usuario) {
            let agora = e.agora;
            resultado = tenta_pendente(&mut slot, &req.code, agora as i64, &mut sf);
            grava_segundo_fator(&mut e.store, &usuario, &sf);
        }
    }
    if let Some(p) = slot {
        e.pendentes.insert(chave, p);
    }
    let Some(usuario) = resultado else {
        let agora = e.agora;
        e.falhas.push(agora);
        return detalhe(401, "Código inválido ou expirado. Volte e entre de novo.");
    };
    e.falhas.clear();
    let token = cria_sessao(&mut e, &usuario);
    let must = e.store[&usuario].get("must_change_password").and_then(|x| x.as_bool()).unwrap_or(false);
    let papel = papel(&e, &usuario);
    com_cookie(json!({ "username": usuario, "must_change_password": must, "role": papel }), &token)
}

async fn totp_status(State(est): State<Est>, headers: HeaderMap) -> Response {
    let e = est.lock().unwrap();
    let Some(u) = usuario_da_requisicao(&e, &headers) else { return detalhe(401, "Não autenticado.") };
    Json(json!({ "enabled": e.store[&u].get("totp").is_some() })).into_response()
}

async fn totp_setup(State(est): State<Est>, headers: HeaderMap) -> Response {
    let mut e = est.lock().unwrap();
    let Some(u) = usuario_da_requisicao(&e, &headers) else { return detalhe(401, "Não autenticado.") };
    if e.store[&u].get("totp").is_some() {
        return detalhe(400, "O segundo fator já está ativo nesta conta.");
    }
    let segredo = e.segredo_teste.clone();
    e.store.get_mut(&u).unwrap().as_object_mut().unwrap().insert("totp_pending".into(), json!(segredo));
    let uri = format!(
        "otpauth://totp/VerticeLab%3A{}?secret={}&issuer=VerticeLab&algorithm=SHA1&digits=6&period=30",
        u, segredo
    );
    Json(json!({ "secret": segredo, "uri": uri })).into_response()
}

#[derive(Deserialize)]
struct Codigo {
    code: String,
}

async fn totp_enable(State(est): State<Est>, headers: HeaderMap, Json(req): Json<Codigo>) -> Response {
    let mut e = est.lock().unwrap();
    let Some(u) = usuario_da_requisicao(&e, &headers) else { return detalhe(401, "Não autenticado.") };
    let pendente = e.store[&u].get("totp_pending").and_then(|x| x.as_str()).map(str::to_string);
    let contador = match confirma_ativacao(pendente.as_deref(), &req.code, e.agora as i64) {
        Ok(c) => c,
        Err(m) => return detalhe(400, m),
    };
    let codigos = gera_recuperacao(8);
    let hashes: Vec<String> = codigos.iter().map(|(_, h)| h.clone()).collect();
    let conta = e.store.get_mut(&u).unwrap().as_object_mut().unwrap();
    conta.insert(
        "totp".into(),
        json!({ "secret": pendente.unwrap(), "last_counter": contador, "recovery": hashes }),
    );
    conta.remove("totp_pending");
    let textos: Vec<String> = codigos.into_iter().map(|(t, _)| t).collect();
    Json(json!({ "recovery_codes": textos })).into_response()
}

#[derive(Deserialize)]
struct SenhaAtual {
    password: String,
}

async fn totp_disable(State(est): State<Est>, headers: HeaderMap, Json(req): Json<SenhaAtual>) -> Response {
    let mut e = est.lock().unwrap();
    let Some(u) = usuario_da_requisicao(&e, &headers) else { return detalhe(401, "Não autenticado.") };
    let hash = e.store[&u]["password"].as_str().unwrap_or("").to_string();
    if !verify_password(&req.password, &hash) {
        return detalhe(400, "Senha atual incorreta.");
    }
    let conta = e.store.get_mut(&u).unwrap().as_object_mut().unwrap();
    conta.remove("totp");
    conta.remove("totp_pending");
    Json(json!({ "status": "ok" })).into_response()
}

async fn me(State(est): State<Est>, headers: HeaderMap) -> Response {
    let e = est.lock().unwrap();
    let Some(u) = usuario_da_requisicao(&e, &headers) else { return detalhe(401, "Não autenticado.") };
    let r = &e.store[&u];
    Json(json!({
        "username": u,
        "must_change_password": r.get("must_change_password").and_then(|x| x.as_bool()).unwrap_or(false),
        "role": papel(&e, &u),
        "language": r.get("language").and_then(|x| x.as_str()).unwrap_or("pt-BR"),
    }))
    .into_response()
}

async fn logout(State(est): State<Est>, headers: HeaderMap) -> Response {
    let mut e = est.lock().unwrap();
    if let Some(t) = token_do_cabecalho(&headers) {
        e.sessoes.remove(&chave_sessao(&t));
    }
    let mut r = Json(json!({ "status": "logged_out" })).into_response();
    r.headers_mut().insert("set-cookie", "vl_session=; Max-Age=0; Path=/; SameSite=Lax".parse().unwrap());
    r
}

#[derive(Deserialize)]
struct Language {
    language: String,
}

async fn language(State(est): State<Est>, headers: HeaderMap, Json(req): Json<Language>) -> Response {
    let mut e = est.lock().unwrap();
    let Some(u) = usuario_da_requisicao(&e, &headers) else { return detalhe(401, "Não autenticado.") };
    if !IDIOMAS.contains(&req.language.as_str()) {
        return detalhe(400, "Idioma não suportado.");
    }
    e.store.get_mut(&u).unwrap().as_object_mut().unwrap().insert("language".into(), json!(req.language));
    Json(json!({ "language": req.language })).into_response()
}

#[derive(Deserialize)]
struct Troca {
    current: String,
    new: String,
}

async fn password(State(est): State<Est>, headers: HeaderMap, Json(req): Json<Troca>) -> Response {
    let mut e = est.lock().unwrap();
    let Some(u) = usuario_da_requisicao(&e, &headers) else { return detalhe(401, "Não autenticado.") };
    let hash = e.store[&u]["password"].as_str().unwrap_or("").to_string();
    let confere = verify_password(&req.current, &hash);
    if let Err(m) = valida_troca_senha(confere, &req.current, &req.new, &u) {
        return detalhe(400, m);
    }
    let agora = e.agora as i64;
    let conta = e.store.get_mut(&u).unwrap().as_object_mut().unwrap();
    conta.insert("password".into(), json!(hash_password(&req.new)));
    conta.insert("must_change_password".into(), json!(false));
    conta.insert("password_changed_at".into(), json!(agora));
    conta.remove("authelia_hash");
    let token_atual = token_do_cabecalho(&headers).map(|t| chave_sessao(&t));
    e.sessoes.retain(|k, (usuario, _)| usuario != &u || Some(k) == token_atual.as_ref());
    Json(json!({
        "status": "saved",
        "message": "Senha alterada com sucesso. Outras sessões foram encerradas.",
        "warnings": []
    }))
    .into_response()
}

/// Regra de rota de administrador (access.py): conta comum não chega às rotas /api/users.
fn barra_usuario_comum(e: &Estado, headers: &HeaderMap) -> Option<Response> {
    let u = usuario_da_requisicao(e, headers)?;
    (papel(e, &u) != "admin").then(|| detalhe(403, MENSAGEM_SO_ADMIN_ROTA))
}

const IDIOMAS_NOMES: [(&str, &str); 3] = [("en", "English"), ("pt-BR", "Português (Brasil)"), ("es", "Español")];

async fn users_list(State(est): State<Est>, headers: HeaderMap) -> Response {
    let e = est.lock().unwrap();
    if let Some(r) = barra_usuario_comum(&e, &headers) {
        return r;
    }
    if usuario_da_requisicao(&e, &headers).is_none() {
        return detalhe(401, "Não autenticado.");
    }
    let idiomas: Map<String, Value> = IDIOMAS_NOMES.iter().map(|(k, v)| (k.to_string(), json!(v))).collect();
    Json(json!({ "users": lista_usuarios(&e), "languages": idiomas })).into_response()
}

#[derive(Deserialize)]
struct NovoUsuario {
    username: String,
    password: String,
    #[serde(default = "papel_padrao")]
    role: String,
    #[serde(default)]
    language: String,
}

fn papel_padrao() -> String {
    "user".into()
}

async fn users_create(State(est): State<Est>, headers: HeaderMap, Json(req): Json<NovoUsuario>) -> Response {
    let mut e = est.lock().unwrap();
    if let Some(r) = barra_usuario_comum(&e, &headers) {
        return r;
    }
    let Some(ator) = usuario_da_requisicao(&e, &headers) else { return detalhe(401, "Não autenticado.") };
    if papel(&e, &ator) != "admin" {
        return detalhe(403, "Só administradores criam usuários.");
    }
    let usuario = req.username.trim().to_string();
    let idioma = if req.language.is_empty() { "en".to_string() } else { req.language.clone() };
    let ja = e.store.contains_key(&usuario);
    if let Err(m) = valida_criacao(&usuario, &req.password, &req.role, IDIOMAS.contains(&idioma.as_str()), ja) {
        return detalhe(400, m);
    }
    let agora = e.agora as i64;
    e.store.insert(
        usuario,
        json!({
            "password": hash_password(&req.password),
            "role": req.role,
            "must_change_password": false,
            "created_at": agora,
            "language": idioma,
        }),
    );
    Json(lista_usuarios(&e)).into_response()
}

async fn users_delete(State(est): State<Est>, headers: HeaderMap, Path(alvo): Path<String>) -> Response {
    let mut e = est.lock().unwrap();
    if let Some(r) = barra_usuario_comum(&e, &headers) {
        return r;
    }
    let Some(ator) = usuario_da_requisicao(&e, &headers) else { return detalhe(401, "Não autenticado.") };
    if papel(&e, &ator) != "admin" {
        return detalhe(403, "Só administradores removem usuários.");
    }
    let existe = e.store.contains_key(&alvo);
    let alvo_admin = existe && papel(&e, &alvo) == "admin";
    let admins = e.store.keys().filter(|n| papel(&e, n) == "admin").count();
    match valida_remocao(&alvo, &ator, existe, alvo_admin, admins) {
        Err("nao_encontrado") => return detalhe(404, "Usuário não encontrado."),
        Err(m) => return detalhe(400, m),
        Ok(()) => {}
    }
    e.store.remove(&alvo);
    e.sessoes.retain(|_, (u, _)| u != &alvo);
    Json(lista_usuarios(&e)).into_response()
}

#[derive(Deserialize)]
struct PedeRecuperacao {
    username: String,
}

async fn recover_request(State(est): State<Est>, Json(req): Json<PedeRecuperacao>) -> Response {
    let mut e = est.lock().unwrap();
    let usuario = req.username.trim().to_string();
    let existe = e.store.contains_key(&usuario);
    let mut sorteio = [0u8; 4];
    OsRng.fill_bytes(&mut sorteio);
    let codigo = format!("{:06}", u32::from_le_bytes(sorteio) % 1_000_000);
    let agora = e.agora;
    let atual = e.recuperacao.remove(&usuario);
    match pede_recuperacao(existe, agora, &atual, &codigo) {
        Some(novo) => {
            // Sem canal ligado no teste: o código não sai, e nada vai para log.
            envia_codigo(&mut SemCanal, &usuario, &codigo);
            e.recuperacao.insert(usuario, novo);
        }
        None => {
            if let Some(a) = atual {
                e.recuperacao.insert(usuario, a);
            }
        }
    }
    Json(json!({
        "status": "sent",
        "message": "Se a conta existir, um código foi enviado pelos canais de notificação ligados."
    }))
    .into_response()
}

#[derive(Deserialize)]
struct Confirma {
    username: String,
    code: String,
    new_password: String,
}

async fn recover_confirm(State(est): State<Est>, Json(req): Json<Confirma>) -> Response {
    let mut e = est.lock().unwrap();
    let usuario = req.username.trim().to_string();
    let existe = e.store.contains_key(&usuario);
    let agora = e.agora;
    let mut slot = e.recuperacao.remove(&usuario);
    let res = confirma_recuperacao(&usuario, &req.code, &req.new_password, existe, agora, &mut slot);
    if let Some(r) = slot {
        e.recuperacao.insert(usuario.clone(), r);
    }
    if let Err(m) = res {
        return detalhe(400, m);
    }
    let conta = e.store.get_mut(&usuario).unwrap().as_object_mut().unwrap();
    conta.insert("password".into(), json!(hash_password(&req.new_password)));
    conta.insert("must_change_password".into(), json!(false));
    e.recuperacao.remove(&usuario);
    e.sessoes.retain(|_, (u, _)| u != &usuario);
    Json(json!({ "status": "ok" })).into_response()
}

/// Roteador de teste. Não é montado no main.rs.
pub fn roteador(est: Est) -> Router {
    Router::new()
        .route("/api/auth/login", post(login))
        .route("/api/auth/login/totp", post(login_totp))
        .route("/api/auth/totp", get(totp_status))
        .route("/api/auth/totp/setup", post(totp_setup))
        .route("/api/auth/totp/enable", post(totp_enable))
        .route("/api/auth/totp/disable", post(totp_disable))
        .route("/api/auth/me", get(me))
        .route("/api/auth/logout", post(logout))
        .route("/api/auth/language", post(language))
        .route("/api/auth/password", post(password))
        .route("/api/users", get(users_list).post(users_create))
        .route("/api/users/:username", delete(users_delete))
        .route("/api/auth/recover/request", post(recover_request))
        .route("/api/auth/recover/confirm", post(recover_confirm))
        .with_state(est)
}

pub fn estado_inicial(store: Map<String, Value>, agora: f64, segredo: &str) -> Est {
    Arc::new(Mutex::new(Estado {
        store,
        sessoes: HashMap::new(),
        falhas: vec![],
        pendentes: HashMap::new(),
        recuperacao: HashMap::new(),
        agora,
        segredo_teste: segredo.to_string(),
    }))
}

#[cfg(test)]
mod testes {
    use super::*;

    fn fixture() -> Value {
        serde_json::from_str(include_str!("../../../tests/fixtures/auth_r11_casos.json")).unwrap()
    }

    /// Mesma forma de scripts/gerar_auth_r11_http.py:cookie_resumo.
    fn resumo_cookie(valor: Option<&str>) -> Value {
        let Some(v) = valor else { return Value::Null };
        let partes: Vec<&str> = v.split(';').map(str::trim).collect();
        let nome = partes[0].split('=').next().unwrap_or("").to_string();
        let mut max_age = Value::Null;
        let mut httponly = false;
        let mut path = Value::Null;
        let mut samesite = Value::Null;
        for a in &partes[1..] {
            let (k, val) = a.split_once('=').map(|(k, v)| (k, v)).unwrap_or((a, ""));
            match k.to_ascii_lowercase().as_str() {
                "max-age" => max_age = json!(val.parse::<i64>().unwrap()),
                "httponly" => httponly = true,
                "path" => path = json!(val),
                "samesite" => samesite = json!(val.to_ascii_lowercase()),
                _ => {}
            }
        }
        json!({ "nome": nome, "max_age": max_age, "httponly": httponly, "path": path, "samesite": samesite })
    }

    fn valor_do_cookie(valor: &str) -> String {
        valor.split(';').next().unwrap().split_once('=').unwrap().1.to_string()
    }

    /// Mesma normalização do Python: "pending" vira "<token>"; "recovery_codes" vira a quantidade.
    fn normaliza(mut corpo: Value) -> Value {
        if let Some(o) = corpo.as_object_mut() {
            if o.contains_key("pending") {
                o.insert("pending".into(), json!("<token>"));
            }
            if let Some(arr) = o.get("recovery_codes").and_then(|x| x.as_array()).map(|a| a.len()) {
                o.insert("recovery_codes".into(), json!({ "quantidade": arr }));
            }
        }
        corpo
    }

    #[tokio::test]
    async fn paridade_http_com_o_python() {
        let f = fixture();
        let h = &f["http"];
        let agora = h["agora"].as_f64().unwrap();
        let segredo = h["segredo"].as_str().unwrap();
        let contador = h["contador"].as_i64().unwrap();

        let mut store = Map::new();
        for (nome, dados) in h["estado_inicial"].as_object().unwrap() {
            let senha = h["senhas_de_teste"][nome].as_str().unwrap();
            store.insert(
                nome.clone(),
                json!({
                    "password": hash_password(senha),
                    "role": dados["role"],
                    "must_change_password": false,
                    "created_at": dados["created_at"],
                    "language": dados["language"],
                }),
            );
        }
        let est = estado_inicial(store, agora, segredo);
        let ouvinte = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let endereco = ouvinte.local_addr().unwrap();
        tokio::spawn(async move {
            axum::serve(ouvinte, roteador(est)).await.unwrap();
        });
        let cliente = reqwest::Client::new();
        let cod_atual = codigo_em(segredo, contador).unwrap();
        let cod_proximo = codigo_em(segredo, contador + 1).unwrap();

        let mut rotulos: HashMap<String, String> = HashMap::new();
        let mut pendente = String::new();
        for passo in h["passos"].as_array().unwrap() {
            let nome = passo["nome"].as_str().unwrap();
            let e = &passo["entrada"];
            let metodo = reqwest::Method::from_bytes(e["metodo"].as_str().unwrap().as_bytes()).unwrap();
            let url = format!("http://{}{}", endereco, e["caminho"].as_str().unwrap());
            let mut req = cliente.request(metodo, url);
            match e["sessao"].as_str() {
                Some("falso") => req = req.header("cookie", "vl_session=token-falso-r11"),
                Some(rotulo) => req = req.header("cookie", format!("vl_session={}", rotulos[rotulo])),
                None => {}
            }
            if !e["corpo"].is_null() {
                let bruto = serde_json::to_string(&e["corpo"]).unwrap()
                    .replace("$codigo_atual", &cod_atual)
                    .replace("$codigo_proximo", &cod_proximo)
                    .replace("$pendente", &pendente);
                req = req.header("content-type", "application/json").body(bruto);
            }
            let resp = req.send().await.unwrap();
            let status = resp.status().as_u16();
            let cookie = resp.headers().get("set-cookie").map(|v| v.to_str().unwrap().to_string());
            let texto = resp.text().await.unwrap();
            let bruto: Value = serde_json::from_str(&texto).unwrap_or(Value::String(texto));
            if let (Some(rotulo), Some(c)) = (e["guarda_como"].as_str(), cookie.as_deref()) {
                rotulos.insert(rotulo.to_string(), valor_do_cookie(c));
            }
            if e["guarda_pendente"].as_bool().unwrap_or(false) {
                pendente = bruto["pending"].as_str().unwrap().to_string();
            }
            let obtido_corpo = normaliza(bruto);
            let obtido_cookie = resumo_cookie(cookie.as_deref());
            assert_eq!(status as u64, passo["status"].as_u64().unwrap(), "status em {nome}");
            assert_eq!(obtido_corpo, passo["corpo"], "corpo em {nome}");
            assert_eq!(obtido_cookie, passo["cookie"], "cookie em {nome}");
        }
    }
}
