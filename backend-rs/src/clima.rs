//! Clima do Início (`GET /api/weather`), igual a app/api/clima.py: tempo atual pelo wttr.in,
//! 10 minutos de cache por cidade, erro sem cache. Paridade: tests/fixtures/clima_casos.json,
//! gerado por tests/gerar_clima_casos.py. A chamada ao wttr.in fica de fora do fixture.

use axum::{
    extract::State,
    http::Uri,
    response::{IntoResponse, Response},
    Json,
};
use serde_json::{json, Value};
use std::{
    collections::HashMap,
    sync::{Mutex, OnceLock},
    time::Duration,
};

use crate::{leituras, metricas, AppState};

const TTL: f64 = 600.0;
/// Texto fixo, igual ao Python: a mensagem da biblioteca difere entre os lados.
const ERRO: &str = "Não foi possível ler o clima agora.";

static CACHE: Mutex<Option<HashMap<String, (f64, Value)>>> = Mutex::new(None);

fn erro(city: &str) -> Value {
    json!({"city": city, "error": ERRO})
}

/// Resposta da rota a partir do JSON do wttr.in, como `_weather_from` do Python.
/// Campo que falta ou tipo trocado vira o erro fixo (no Python, KeyError, IndexError ou TypeError).
pub fn clima_de(city: &str, dados: &Value) -> Value {
    let montar = || -> Option<Value> {
        let cur = dados.get("current_condition")?.as_array()?.first()?.as_object()?;
        let desc = cur.get("weatherDesc")?.as_array()?.first()?.as_object()?.get("value")?;
        Some(json!({
            "city": city,
            "temp_c": cur.get("temp_C")?,
            "desc": desc,
            "humidity": cur.get("humidity")?,
        }))
    };
    montar().unwrap_or_else(|| erro(city))
}

/// Cidade no caminho do wttr.in. Tudo fora do conjunto sem reserva vai codificado, então `/`, `?`
/// e `#` ficam dentro do nome (o httpx do Python os deixaria passar como caminho ou consulta).
fn segmento(texto: &str) -> String {
    let mut out = String::new();
    for b in texto.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'.' | b'_' | b'~') {
            out.push(b as char);
        } else {
            out.push_str(&format!("%{b:02X}"));
        }
    }
    out
}

/// Sem seguir redirecionamento, como o httpx: resposta 3xx é erro nos dois lados.
fn cliente(padrao: &reqwest::Client) -> reqwest::Client {
    static CLIENTE: OnceLock<Option<reqwest::Client>> = OnceLock::new();
    CLIENTE
        .get_or_init(|| reqwest::Client::builder().redirect(reqwest::redirect::Policy::none()).build().ok())
        .clone()
        .unwrap_or_else(|| padrao.clone())
}

async fn buscar(http: &reqwest::Client, city: &str) -> Value {
    let lido = async {
        let resp = cliente(http)
            .get(format!("https://wttr.in/{}?format=j1", segmento(city)))
            .timeout(Duration::from_secs(4))
            .send()
            .await
            .ok()?;
        if !resp.status().is_success() {
            return None;
        }
        resp.json::<Value>().await.ok()
    }
    .await;
    match lido {
        Some(dados) => clima_de(city, &dados),
        None => erro(city),
    }
}

pub async fn weather(State(st): State<AppState>, uri: Uri) -> Response {
    let q = leituras::query(&uri);
    let city = q.get("city").cloned().unwrap_or_else(|| "Sao Paulo".into());
    {
        let guard = CACHE.lock().unwrap_or_else(|p| p.into_inner());
        if let Some((em, valor)) = guard.as_ref().and_then(|m| m.get(&city)) {
            if metricas::agora() - em < TTL {
                return Json(valor.clone()).into_response();
            }
        }
    }
    let valor = buscar(&st.http, &city).await;
    // Como _cached_async: só guarda o que não é erro.
    if valor.get("error").is_none() {
        let mut guard = CACHE.lock().unwrap_or_else(|p| p.into_inner());
        guard.get_or_insert_with(HashMap::new).insert(city, (metricas::agora(), valor.clone()));
    }
    Json(valor).into_response()
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn casos_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/clima_casos.json")).unwrap();
        let casos = f["casos"].as_array().unwrap();
        assert!(casos.len() > 10);
        for caso in casos {
            let city = caso["city"].as_str().unwrap();
            assert_eq!(clima_de(city, &caso["entrada"]), caso["esperado"], "caso {}", caso["nome"]);
        }
    }

    #[test]
    fn cidade_vai_codificada_no_caminho() {
        assert_eq!(segmento("São Paulo"), "S%C3%A3o%20Paulo");
        assert_eq!(segmento("a/b?c#d"), "a%2Fb%3Fc%23d");
        assert_eq!(segmento("Sao-Paulo_1.~"), "Sao-Paulo_1.~");
    }
}
