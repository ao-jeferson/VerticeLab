//! Previsão do tempo pelo Open-Meteo, igual a app/weather.py. O servidor consulta e guarda 15 minutos.

use serde_json::{json, Value};
use std::{
    sync::Mutex,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

const FORECAST_URL: &str = "https://api.open-meteo.com/v1/forecast";
const PLACES_URL: &str = "https://geocoding-api.open-meteo.com/v1/search";
const FRESH: f64 = 15.0 * 60.0;
const USABLE: f64 = 6.0 * 3600.0;
const DAYS: u32 = 4;
const MAX_CACHED: usize = 200;
const NO_RESPONSE: &str = "O serviço de previsão do tempo não respondeu. Confira a internet do servidor.";
const UNEXPECTED: &str = "O serviço de previsão do tempo respondeu algo inesperado.";

/// Ordem de inserção, como o dict do Python: ao encher, sai o mais antigo.
static CACHE: Mutex<Vec<(String, f64, Value)>> = Mutex::new(Vec::new());

#[derive(Debug)]
pub struct WeatherError(pub String);

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

async fn get_json(http: &reqwest::Client, url: &str, params: &[(&str, String)]) -> Result<Value, WeatherError> {
    let response = http
        .get(url)
        .query(params)
        .timeout(Duration::from_secs(8))
        .send()
        .await
        .and_then(|r| r.error_for_status())
        .map_err(|_| WeatherError(NO_RESPONSE.into()))?;
    response.json::<Value>().await.map_err(|_| WeatherError(NO_RESPONSE.into()))
}

/// Lugares da resposta do geocoding, no formato do widget.
pub fn places_from(data: &Value) -> Value {
    let results = data.get("results").and_then(Value::as_array).cloned().unwrap_or_default();
    let items: Vec<Value> = results
        .iter()
        .map(|p| {
            let region: Vec<String> = ["admin1", "country"]
                .iter()
                .filter_map(|k| p.get(*k).and_then(Value::as_str))
                .filter(|s| !s.is_empty())
                .map(String::from)
                .collect();
            json!({
                "name": p.get("name").cloned().unwrap_or(Value::Null),
                "region": region.join(", "),
                "lat": p.get("latitude").cloned().unwrap_or(Value::Null),
                "lon": p.get("longitude").cloned().unwrap_or(Value::Null),
            })
        })
        .collect();
    Value::Array(items)
}

pub async fn places(http: &reqwest::Client, query: &str) -> Result<Value, WeatherError> {
    let data = get_json(
        http,
        PLACES_URL,
        &[
            ("name", query.to_string()),
            ("count", "8".into()),
            ("language", "pt".into()),
            ("format", "json".into()),
        ],
    )
    .await?;
    Ok(json!({"places": places_from(&data)}))
}

fn field<'a>(v: &'a Value, key: &str) -> Option<&'a Value> {
    v.get(key)
}

/// Previsão montada a partir da resposta; formato inesperado vira erro para a pessoa.
pub fn forecast_from(data: &Value) -> Result<Value, WeatherError> {
    let build = || -> Option<Value> {
        let now = field(data, "current")?;
        let daily = field(data, "daily")?;
        let times = daily.get("time")?.as_array()?;
        let codes = daily.get("weather_code")?.as_array()?;
        let highs = daily.get("temperature_2m_max")?.as_array()?;
        let lows = daily.get("temperature_2m_min")?.as_array()?;
        let rains = daily.get("precipitation_probability_max")?.as_array()?;
        let n = times.len().min(codes.len()).min(highs.len()).min(lows.len()).min(rains.len());
        let days: Vec<Value> = (0..n)
            .map(|i| {
                json!({
                    "date": times[i], "code": codes[i], "max": highs[i],
                    "min": lows[i], "rain": rains[i],
                })
            })
            .collect();
        let truthy = |v: &Value| match v {
            Value::Bool(b) => *b,
            Value::Number(x) => x.as_f64().map(|f| f != 0.0).unwrap_or(true),
            Value::Null => false,
            Value::String(s) => !s.is_empty(),
            _ => true,
        };
        Some(json!({
            "temp": now.get("temperature_2m")?.clone(),
            "feels_like": now.get("apparent_temperature")?.clone(),
            "humidity": now.get("relative_humidity_2m")?.clone(),
            "wind_kmh": now.get("wind_speed_10m")?.clone(),
            "code": now.get("weather_code")?.clone(),
            "is_day": truthy(now.get("is_day")?),
            "days": days,
        }))
    };
    build().ok_or_else(|| WeatherError(UNEXPECTED.into()))
}

/// Coordenada com duas casas, como round(x, 2) do Python.
fn round2(x: f64) -> f64 {
    format!("{x:.2}").parse().unwrap_or(x)
}

fn cache_get(key: &str) -> Option<(f64, Value)> {
    CACHE.lock().unwrap().iter().find(|(k, _, _)| k == key).map(|(_, at, v)| (*at, v.clone()))
}

fn cache_put(key: &str, value: Value) {
    let mut cache = CACHE.lock().unwrap();
    if let Some(slot) = cache.iter_mut().find(|(k, _, _)| k == key) {
        slot.1 = now();
        slot.2 = value;
        return;
    }
    if cache.len() >= MAX_CACHED {
        cache.remove(0);
    }
    cache.push((key.to_string(), now(), value));
}

/// Previsão do lugar, com cache de 15 minutos. Sem internet, a última leitura serve por 6 horas.
pub async fn forecast(http: &reqwest::Client, lat: f64, lon: f64) -> Result<Value, WeatherError> {
    let (lat, lon) = (round2(lat), round2(lon));
    let key = format!("{lat},{lon}");
    let hit = cache_get(&key);
    if let Some((at, value)) = &hit {
        if now() - at < FRESH {
            return Ok(with_at(value.clone(), *at));
        }
    }
    let fetched = async {
        let data = get_json(
            http,
            FORECAST_URL,
            &[
                ("latitude", lat.to_string()),
                ("longitude", lon.to_string()),
                ("timezone", "auto".into()),
                ("forecast_days", DAYS.to_string()),
                ("current", "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,is_day,wind_speed_10m".into()),
                ("daily", "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max".into()),
            ],
        )
        .await?;
        forecast_from(&data)
    }
    .await;
    match fetched {
        Ok(view) => {
            cache_put(&key, view.clone());
            Ok(cache_get(&key).map(|(at, v)| with_at(v, at)).unwrap_or(view))
        }
        Err(err) => match hit {
            Some((at, value)) if now() - at < USABLE => Ok(with_at(value, at)),
            _ => Err(err),
        },
    }
}

fn with_at(mut value: Value, at: f64) -> Value {
    value["at"] = json!(at);
    value
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Os mesmos casos que o Python lê de tests/fixtures/weather_casos.json.
    #[test]
    fn casos_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/weather_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            let entrada = &caso["entrada"];
            if caso["tipo"] == "previsao" {
                match caso.get("esperado_erro") {
                    Some(erro) => assert_eq!(forecast_from(entrada).unwrap_err().0, erro.as_str().unwrap(), "{nome}"),
                    None => assert_eq!(forecast_from(entrada).unwrap(), caso["esperado"], "{nome}"),
                }
            } else {
                assert_eq!(places_from(entrada), caso["esperado"], "{nome}");
            }
        }
    }

    #[test]
    fn arredonda_como_o_python() {
        assert_eq!(round2(-25.4321), -25.43);
        assert_eq!(round2(2.675), 2.67);
    }
}
