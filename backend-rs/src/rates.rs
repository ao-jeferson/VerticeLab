//! Cotações do dólar, do euro e da libra pela PTAX, do Banco Central do Brasil.
//!
//! Porta de app/rates.py. Dado público e sem chave. Guarda por 6 horas, porque a
//! PTAX sai uma vez por dia útil. Busca dia a dia para trás (até 7 dias) para
//! atravessar fins de semana e feriados.

use chrono::{Duration as ChronoDuration, Local, NaiveDate};
use serde::Serialize;
use serde_json::Value;
use std::sync::Mutex;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const URL: &str = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/CotacaoMoedaDia(moeda=@moeda,dataCotacao=@dataCotacao)";
pub const CURRENCIES: [&str; 3] = ["USD", "EUR", "GBP"];
const FRESH: Duration = Duration::from_secs(6 * 3600);
const LOOKBACK: i64 = 7;

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Rate {
    pub moeda: String,
    pub compra: f64,
    pub venda: f64,
    pub data: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct RatesView {
    pub rates: Vec<Rate>,
    /// Quando a cotação foi lida (epoch), como o Python devolve.
    pub at: f64,
}

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

#[derive(Debug)]
pub struct RatesError(pub String);

struct Cached {
    at: Instant,
    view: RatesView,
}

static CACHE: Mutex<Option<Cached>> = Mutex::new(None);

/// Data no formato que a PTAX espera: mês-dia-ano entre aspas simples.
pub fn ptax_date(day: NaiveDate) -> String {
    format!("'{}'", day.format("%m-%d-%Y"))
}

/// Pega a última linha de `value` (a PTAX devolve uma lista por dia).
/// Devolve None quando não há linhas.
pub fn last_row(body: &Value) -> Option<&Value> {
    body.get("value")?.as_array()?.last()
}

/// Converte uma linha da PTAX em `Rate`. None se faltar campo.
pub fn parse_row(currency: &str, row: &Value) -> Option<Rate> {
    let compra = row.get("cotacaoCompra")?.as_f64()?;
    let venda = row.get("cotacaoVenda")?.as_f64()?;
    let stamp = row.get("dataHoraCotacao")?.as_str()?;
    let data: String = stamp.chars().take(10).collect();
    Some(Rate { moeda: currency.to_string(), compra, venda, data })
}

/// Monta a visão final na ordem fixa de CURRENCIES, só com as moedas encontradas.
pub fn assemble(found: &[(String, Rate)]) -> RatesView {
    let rates = CURRENCIES
        .iter()
        .filter_map(|c| found.iter().find(|(k, _)| k == c).map(|(_, r)| r.clone()))
        .collect();
    RatesView { rates, at: now() }
}

async fn day_row(client: &reqwest::Client, currency: &str, day: NaiveDate) -> Result<Option<Value>, RatesError> {
    let resp = client
        .get(URL)
        .query(&[
            ("@moeda", format!("'{currency}'")),
            ("@dataCotacao", ptax_date(day)),
            ("$format", "json".to_string()),
        ])
        .send()
        .await
        .and_then(|r| r.error_for_status());
    let body: Value = match resp {
        Ok(r) => r.json().await.map_err(|_| unavailable())?,
        Err(_) => return Err(unavailable()),
    };
    Ok(last_row(&body).cloned())
}

fn unavailable() -> RatesError {
    RatesError("O Banco Central não respondeu. Tente de novo daqui a pouco.".into())
}

/// Cotação mais recente das três moedas, com cache de 6 horas.
pub async fn latest() -> Result<RatesView, RatesError> {
    if let Some(hit) = CACHE.lock().unwrap().as_ref() {
        if hit.at.elapsed() < FRESH {
            return Ok(hit.view.clone());
        }
    }
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(8))
        .build()
        .map_err(|_| unavailable())?;
    let mut found: Vec<(String, Rate)> = Vec::new();
    let today = Local::now().date_naive();
    for back in 0..LOOKBACK {
        let wanted: Vec<&str> = CURRENCIES
            .iter()
            .copied()
            .filter(|c| !found.iter().any(|(k, _)| k == c))
            .collect();
        if wanted.is_empty() {
            break;
        }
        let current = today - ChronoDuration::days(back);
        for currency in wanted {
            if let Some(row) = day_row(&client, currency, current).await? {
                if let Some(rate) = parse_row(currency, &row) {
                    found.push((currency.to_string(), rate));
                }
            }
        }
    }
    if found.is_empty() {
        return Err(RatesError("Sem cotação recente na PTAX.".into()));
    }
    let view = assemble(&found);
    *CACHE.lock().unwrap() = Some(Cached { at: Instant::now(), view: view.clone() });
    Ok(view)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn data_no_formato_da_ptax() {
        let d = NaiveDate::from_ymd_opt(2026, 12, 30).unwrap();
        assert_eq!(ptax_date(d), "'12-30-2026'");
    }

    #[test]
    fn pega_a_ultima_linha() {
        let body = json!({"value": [{"cotacaoCompra": 1.0}, {"cotacaoCompra": 2.0}]});
        assert_eq!(last_row(&body).unwrap()["cotacaoCompra"], 2.0);
        assert!(last_row(&json!({"value": []})).is_none());
        assert!(last_row(&json!({})).is_none());
    }

    #[test]
    fn converte_linha_e_corta_a_data() {
        let row = json!({
            "cotacaoCompra": 5.1234,
            "cotacaoVenda": 5.1240,
            "dataHoraCotacao": "2026-12-29 13:08:00.000"
        });
        let r = parse_row("USD", &row).unwrap();
        assert_eq!(r.moeda, "USD");
        assert_eq!(r.data, "2026-12-29");
        assert_eq!(r.compra, 5.1234);
        assert_eq!(r.venda, 5.1240);
    }

    #[test]
    fn linha_sem_campo_e_descartada() {
        assert!(parse_row("EUR", &json!({"cotacaoCompra": 1.0})).is_none());
    }

    #[test]
    fn monta_na_ordem_fixa_e_so_com_o_que_achou() {
        let r = |m: &str| Rate { moeda: m.into(), compra: 1.0, venda: 2.0, data: "2026-12-29".into() };
        let found = vec![("GBP".to_string(), r("GBP")), ("USD".to_string(), r("USD"))];
        let view = assemble(&found);
        let moedas: Vec<&str> = view.rates.iter().map(|x| x.moeda.as_str()).collect();
        assert_eq!(moedas, vec!["USD", "GBP"]);
    }
}
