//! Escritas de servidores no Komodo: POST e DELETE /api/servidores, como app/komodo_setup.py
//! (add_server e remove_server). Só criam ou apagam o registro do servidor; não mexem em containers
//! nem em pastas do servidor removido.
//!
//! Credenciais: só a chave gravada no infra/.env. Diferente do Python, o Rust NUNCA cria chave:
//! sem chave gravada, responde 503. A criação de chave segue no Python (_ensure_key).
//! Chave e segredo nunca entram em log, erro ou resposta.
//!
//! Erros: como o Python, falha de HTTP do Komodo vira 400 com "<Tipo> falhou (HTTP n) <trecho>";
//! falha de conexão vira 503. Toda escrita passa por uma trava, como o _lock do Python.
use crate::{infra_env, komodo_cliente::Credenciais, validacao};
use axum::{extract::Path, http::StatusCode, response::{IntoResponse, Response}, Json};
use regex::Regex;
use serde_json::{json, Value};
use std::sync::OnceLock;

/// Endereço do periphery deste host: o servidor dele não é removido por aqui.
pub const PERIPHERY_ADDRESS: &str = "https://verticelab-komodo-periphery:8120";

/// Erro com o status que a rota devolve, como KomodoError (400), httpx (503) e o texto do Python.
#[derive(Debug, PartialEq)]
pub struct Erro {
    pub status: u16,
    pub detalhe: String,
}

fn nome_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}$").expect("regex válida"))
}

fn endereco_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^https?://[^\s/]+(:\d{1,5})?$").expect("regex válida"))
}

/// Trava das escritas, como o _lock do Python: uma criação ou remoção por vez.
fn trava() -> &'static tokio::sync::Mutex<()> {
    static T: OnceLock<tokio::sync::Mutex<()>> = OnceLock::new();
    T.get_or_init(|| tokio::sync::Mutex::new(()))
}

/// Nome e endereço limpos (sem espaços nem barra final), ou a mensagem de validação do Python.
pub fn valida(nome: &str, endereco: &str) -> Result<(String, String), String> {
    let nome = nome.trim().to_string();
    let endereco = endereco.trim().trim_end_matches('/').to_string();
    if !nome_re().is_match(&nome) {
        return Err("o nome aceita letras, números, espaço, ponto, traço e sublinhado, até 40 caracteres".into());
    }
    if !endereco_re().is_match(&endereco) {
        return Err("o endereço precisa começar com http:// ou https:// e ter o IP ou domínio e a porta do periphery, por exemplo https://192.168.1.20:8120".into());
    }
    Ok((nome, endereco))
}

/// Primeiro conflito com os servidores já cadastrados: mesmo nome, ou mesmo endereço (sem barra final).
pub fn conflito(servidores: &[Value], nome: &str, endereco: &str) -> Option<String> {
    for s in servidores {
        if s["name"].as_str() == Some(nome) {
            return Some(format!("já existe um servidor chamado {nome}"));
        }
        let atual = s["info"]["address"].as_str().unwrap_or("").trim_end_matches('/');
        if atual == endereco {
            let outro = s["name"].as_str().unwrap_or("None");
            return Some(format!("o endereço {endereco} já está cadastrado como {outro}"));
        }
    }
    None
}

/// Chamada ao Komodo (`/read/<Tipo>` ou `/write/<Tipo>`) com a chave gravada.
/// Igual a _call do Python: HTTP >= 400 vira 400 com o início da resposta (200 caracteres).
async fn chama(base: &str, cred: &Credenciais, kind: &str, tipo: &str, params: &Value) -> Result<Value, Erro> {
    let cliente = reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(15))
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .map_err(|_| sem_conexao(base))?;
    let url = format!("{}/{}/{}", base.trim_end_matches('/'), kind, tipo);
    let resposta = cliente
        .post(url)
        .header("X-API-KEY", &cred.chave)
        .header("X-API-SECRET", &cred.segredo)
        .json(params)
        .send()
        .await
        .map_err(|_| sem_conexao(base))?;
    let codigo = resposta.status().as_u16();
    let texto = resposta.text().await.unwrap_or_default();
    if codigo >= 400 {
        let trecho: String = texto.chars().take(200).collect();
        return Err(Erro { status: 400, detalhe: format!("{tipo} falhou (HTTP {codigo}) {trecho}") });
    }
    Ok(serde_json::from_str(&texto).unwrap_or(Value::String(texto)))
}

fn sem_conexao(base: &str) -> Erro {
    Erro { status: 503, detalhe: format!("Komodo inacessível em {base}") }
}

/// Cria o servidor e devolve o id dele no Komodo. Mesma ordem do add_server: lê, confere, grava.
pub async fn cria(base: &str, cred: &Credenciais, nome: &str, endereco: &str) -> Result<String, Erro> {
    let _guarda = trava().lock().await;
    let lidos = chama(base, cred, "read", "ListServers", &json!({})).await?;
    let servidores = lidos.as_array().cloned().unwrap_or_default();
    if let Some(motivo) = conflito(&servidores, nome, endereco) {
        return Err(Erro { status: 400, detalhe: motivo });
    }
    let params = json!({"name": nome, "config": {"address": endereco, "enabled": true}});
    let criado = chama(base, cred, "write", "CreateServer", &params).await?;
    criado["_id"]["$oid"]
        .as_str()
        .map(String::from)
        .ok_or(Erro { status: 500, detalhe: "Internal Server Error".into() })
}

/// Remove o registro de um servidor (id ou nome). Recusa o deste host e servidores com apps.
pub async fn remove(base: &str, cred: &Credenciais, referencia: &str) -> Result<(), Erro> {
    let _guarda = trava().lock().await;
    let lidos = chama(base, cred, "read", "ListServers", &json!({})).await?;
    let servidores = lidos.as_array().cloned().unwrap_or_default();
    let alvo = servidores
        .iter()
        .find(|s| s["id"].as_str() == Some(referencia) || s["name"].as_str() == Some(referencia))
        .cloned()
        .ok_or_else(|| Erro { status: 400, detalhe: format!("servidor {referencia} não encontrado no Komodo") })?;
    let endereco = alvo["info"]["address"].as_str().unwrap_or("").trim_end_matches('/');
    if endereco == PERIPHERY_ADDRESS {
        return Err(Erro { status: 400, detalhe: "o servidor deste host não pode ser removido por aqui".into() });
    }
    let id = alvo["id"].as_str().unwrap_or("").to_string();
    let stacks = chama(base, cred, "read", "ListStacks", &json!({})).await?;
    let usados: Vec<&str> = stacks
        .as_array()
        .map(|a| a.as_slice())
        .unwrap_or(&[])
        .iter()
        .filter(|s| s["info"]["server_id"].as_str() == Some(id.as_str()))
        .map(|s| s["name"].as_str().unwrap_or(""))
        .collect();
    if !usados.is_empty() {
        return Err(Erro {
            status: 400,
            detalhe: format!("ainda há apps neste servidor: {}. Remova-os antes", usados.join(", ")),
        });
    }
    chama(base, cred, "write", "DeleteServer", &json!({"id": id})).await?;
    Ok(())
}

fn base() -> String {
    std::env::var("KOMODO_API_URL").unwrap_or_else(|_| "http://verticelab-komodo-core:9120".into())
}

/// Chave e segredo gravados no infra/.env. Sem eles, o Rust não cria: responde 503.
fn credenciais_guardadas() -> Option<Credenciais> {
    let pares = infra_env::caminho()
        .ok()
        .and_then(|c| std::fs::read_to_string(c).ok())
        .map(|t| infra_env::le_pares(&t))
        .unwrap_or_default();
    let chave = pares.get("KOMODO_API_KEY").cloned().filter(|s| !s.is_empty())?;
    let segredo = pares.get("KOMODO_API_SECRET").cloned().filter(|s| !s.is_empty())?;
    Some(Credenciais { chave, segredo })
}

fn sem_credenciais() -> Response {
    crate::err(StatusCode::SERVICE_UNAVAILABLE, "Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env")
}

fn resposta_erro(e: Erro) -> Response {
    crate::err(StatusCode::from_u16(e.status).unwrap_or(StatusCode::BAD_GATEWAY), e.detalhe)
}

fn registra(detalhe: &str) {
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".into());
    if let Err(e) = crate::historico_atividade::registra(std::path::Path::new(&dir), "servidor", detalhe) {
        eprintln!("[historico] não gravou servidor: {e}");
    }
}

/// POST /api/servidores: validação 422 do corpo, depois 400 de regra, depois o Komodo.
pub async fn cria_servidor(Json(corpo): Json<Value>) -> Response {
    let mut erros = Vec::new();
    let campos = validacao::objeto(&corpo);
    let (nome, endereco) = match campos {
        Ok(obj) => {
            let nome = validacao::texto(obj, &[json!("body")], "name", None, None, &mut erros);
            let endereco = validacao::texto(obj, &[json!("body")], "address", None, None, &mut erros);
            (nome, endereco)
        }
        Err(e) => {
            erros.extend(e);
            (None, None)
        }
    };
    let (Some(nome), Some(endereco)) = (nome, endereco) else {
        let (status, corpo) = validacao::resposta(erros);
        return (status, Json(corpo)).into_response();
    };
    let (nome, endereco) = match valida(&nome, &endereco) {
        Ok(v) => v,
        Err(m) => return crate::err(StatusCode::BAD_REQUEST, m),
    };
    let Some(cred) = credenciais_guardadas() else { return sem_credenciais() };
    match cria(&base(), &cred, &nome, &endereco).await {
        Ok(id) => {
            registra(&format!("{nome} cadastrado"));
            Json(json!({"id": id})).into_response()
        }
        Err(e) => resposta_erro(e),
    }
}

/// DELETE /api/servidores/{ref}: id ou nome do servidor no Komodo.
pub async fn remove_servidor(Path(referencia): Path<String>) -> Response {
    let Some(cred) = credenciais_guardadas() else { return sem_credenciais() };
    match remove(&base(), &cred, &referencia).await {
        Ok(()) => {
            registra(&format!("{referencia} removido do Komodo"));
            Json(json!({"ok": true})).into_response()
        }
        Err(e) => resposta_erro(e),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn casos() -> Vec<Value> {
        let t: Value = serde_json::from_str(include_str!("../../tests/fixtures/servidores_criar_casos.json")).unwrap();
        t["casos"].as_array().unwrap().clone()
    }

    #[test]
    fn validacao_e_conflito_batem_com_o_python() {
        for caso in casos() {
            let nome = caso["nome"].as_str().unwrap();
            let endereco = caso["endereco"].as_str().unwrap();
            let esperado = &caso["resultado"];
            match valida(nome, endereco) {
                Err(m) => assert_eq!(esperado["erro_400"].as_str(), Some(m.as_str()), "{}", caso["titulo"]),
                Ok((n, e)) => {
                    let servidores = caso["servidores"].as_array().unwrap();
                    match conflito(servidores, &n, &e) {
                        Some(m) => assert_eq!(esperado["erro_400"].as_str(), Some(m.as_str()), "{}", caso["titulo"]),
                        None => assert!(esperado.get("id").is_some(), "{}", caso["titulo"]),
                    }
                }
            }
        }
    }

    /// Komodo falso em 127.0.0.1: responde a lista de servidores e de apps dados e anota cada corpo de escrita.
    /// Um só fallback por caminho, para o teste não declarar rotas que o contrato não conhece.
    async fn komodo_falso(servidores: Value, stacks: Value) -> (String, std::sync::Arc<std::sync::Mutex<Vec<Value>>>) {
        use axum::{http::Uri, response::IntoResponse, Router};
        let gravados = std::sync::Arc::new(std::sync::Mutex::new(Vec::<Value>::new()));
        let g = gravados.clone();
        let app = Router::new().fallback(move |uri: Uri, corpo: String| {
            let g = g.clone();
            let servidores = servidores.clone();
            let stacks = stacks.clone();
            async move {
                let c: Value = serde_json::from_str(&corpo).unwrap_or(Value::Null);
                match uri.path() {
                    "/read/ListServers" => Json(servidores).into_response(),
                    "/read/ListStacks" => Json(stacks).into_response(),
                    "/write/CreateServer" => {
                        g.lock().unwrap().push(c);
                        Json(json!({"_id": {"$oid": "novo-id"}})).into_response()
                    }
                    "/write/DeleteServer" => {
                        g.lock().unwrap().push(c);
                        Json(json!({})).into_response()
                    }
                    _ => (StatusCode::NOT_FOUND, "nao existe").into_response(),
                }
            }
        });
        let ouvinte = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let endereco = format!("http://{}", ouvinte.local_addr().unwrap());
        tokio::spawn(async move { axum::serve(ouvinte, app).await.unwrap() });
        (endereco, gravados)
    }

    fn cred() -> Credenciais {
        Credenciais { chave: "chave-ci".into(), segredo: "segredo-ci".into() }
    }

    #[tokio::test]
    async fn criacao_grava_o_mesmo_corpo_do_python() {
        for caso in casos() {
            let servidores = caso["servidores"].clone();
            let (base, gravados) = komodo_falso(servidores, json!([])).await;
            let nome = caso["nome"].as_str().unwrap();
            let endereco = caso["endereco"].as_str().unwrap();
            let esperado = &caso["resultado"];
            let resultado = match valida(nome, endereco) {
                Err(m) => Err(Erro { status: 400, detalhe: m }),
                Ok((n, e)) => cria(&base, &cred(), &n, &e).await,
            };
            match resultado {
                Ok(id) => assert_eq!(Some(id.as_str()), esperado["id"].as_str(), "{}", caso["titulo"]),
                Err(e) => {
                    assert_eq!(e.status, 400, "{}", caso["titulo"]);
                    assert_eq!(Some(e.detalhe.as_str()), esperado["erro_400"].as_str(), "{}", caso["titulo"]);
                }
            }
            assert_eq!(gravados.lock().unwrap().clone(), esperado["gravado"].as_array().unwrap().clone(), "{}", caso["titulo"]);
        }
    }

    #[tokio::test]
    async fn remocao_bate_com_o_python() {
        let t: Value = serde_json::from_str(include_str!("../../tests/fixtures/servidores_remover_casos.json")).unwrap();
        for caso in t["casos"].as_array().unwrap() {
            let (base, gravados) = komodo_falso(caso["servidores"].clone(), caso["stacks"].clone()).await;
            let referencia = caso["ref"].as_str().unwrap();
            let esperado = &caso["resultado"];
            match remove(&base, &cred(), referencia).await {
                Ok(()) => assert!(esperado.get("ok").is_some(), "{}", caso["titulo"]),
                Err(e) => {
                    assert_eq!(e.status, 400, "{}", caso["titulo"]);
                    assert_eq!(Some(e.detalhe.as_str()), esperado["erro_400"].as_str(), "{}", caso["titulo"]);
                }
            }
            assert_eq!(gravados.lock().unwrap().clone(), esperado["gravado"].as_array().unwrap().clone(), "{}", caso["titulo"]);
        }
    }

    #[tokio::test]
    async fn conexao_recusada_da_503_sem_expor_a_chave() {
        let morto = cria("http://127.0.0.1:9", &cred(), "Servidor Y", "https://192.168.1.31:8120").await;
        let e = morto.unwrap_err();
        assert_eq!(e.status, 503);
        assert!(!e.detalhe.contains("segredo-ci"));
        assert!(!e.detalhe.contains("chave-ci"));
    }
}
