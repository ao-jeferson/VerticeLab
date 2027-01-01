//! Resumo semanal do servidor, igual a app/weekly_summary.py: quando sai (due), a chave da semana,
//! o texto (build) e a marca gravada (mark_sent). Só as partes puras: a coleta da série e do histórico
//! e o laço de fundo continuam no Python nesta PR (ver ressalvas do PR 513).
#![allow(dead_code)]

use chrono::{DateTime, Datelike, Duration, FixedOffset, Timelike, Weekday};
use serde_json::Value;

const SEND_HOUR: u32 = 8;

/// Chave ISO da semana, como "2026-W53".
pub fn week_key(now: &DateTime<FixedOffset>) -> String {
    let iso = now.iso_week();
    format!("{}-W{:02}", iso.year(), iso.week())
}

/// Segunda a partir das 8h, e ainda não enviado nesta semana.
pub fn due(now: &DateTime<FixedOffset>, last_key: Option<&str>) -> bool {
    now.weekday() == Weekday::Mon && now.hour() >= SEND_HOUR && last_key != Some(week_key(now).as_str())
}

/// Formato %g do Python com 6 algarismos significativos (sem zeros à direita).
fn fmt_g(v: f64) -> String {
    if v == 0.0 {
        return "0".into();
    }
    let exp = v.abs().log10().floor() as i32;
    if !(-4..6).contains(&exp) {
        return format!("{v}");
    }
    let casas = (5 - exp).max(0) as usize;
    let texto = format!("{:.*}", casas, v);
    if texto.contains('.') {
        texto.trim_end_matches('0').trim_end_matches('.').to_string()
    } else {
        texto
    }
}

/// Valor com a unidade: taxa de disco escala em KB/s, MB/s, GB/s com vírgula; o resto é %g.
pub fn valor(v: f64, unidade: &str) -> String {
    if unidade == " B/s" {
        for (escala, nome) in [(1e9, "GB/s"), (1e6, "MB/s"), (1e3, "KB/s")] {
            if v >= escala {
                return format!("{:.1} {nome}", v / escala).replace('.', ",");
            }
        }
        return format!("{:.0} B/s", v);
    }
    format!("{}{unidade}", fmt_g(v))
}

fn linha(rotulo: &str, serie: Option<&Value>, unidade: &str) -> Option<String> {
    let s = serie?;
    let media = s.get("avg")?.as_f64()?;
    let pico = s.get("max")?.as_f64()?;
    Some(format!("{rotulo}: média {}, pico {}", valor(media, unidade), valor(pico, unidade)))
}

fn quando(inicio: &str) -> Option<DateTime<FixedOffset>> {
    DateTime::parse_from_rfc3339(inicio).ok()
}

/// Texto do resumo com a semana que termina agora. Sem dados, a linha não sai.
pub fn texto(series: &Value, alertas: &[Value], uptime_s: f64, agora: &DateTime<FixedOffset>) -> String {
    let dias = (uptime_s / 86400.0).floor() as i64;
    let horas = ((uptime_s % 86400.0) / 3600.0).floor() as i64;
    let mut linhas = vec![
        format!("Resumo do servidor, semana {}", week_key(agora)),
        format!("Ligado há {dias} dias e {horas} horas."),
    ];
    for (rotulo, chave, unidade) in [
        ("Processador", "cpu", "%"),
        ("Memória", "memory", "%"),
        ("Swap", "swap", "%"),
        ("Disco", "io", " B/s"),
        ("Temperatura", "temp", " °C"),
    ] {
        if let Some(l) = linha(rotulo, series.get(chave), unidade) {
            linhas.push(l);
        }
    }
    let corte = *agora - Duration::days(7);
    let recentes = alertas
        .iter()
        .filter_map(|a| a["started"].as_str().and_then(quando))
        .filter(|d| *d >= corte)
        .count();
    linhas.push(if recentes > 0 {
        format!("Avisos na semana: {recentes}.")
    } else {
        "Nenhum aviso na semana.".into()
    });
    linhas.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn casos_batem_com_o_fixture_do_python() {
        let casos: Vec<Value> =
            serde_json::from_str(include_str!("../../tests/fixtures/resumo_semanal_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            let agora = DateTime::parse_from_rfc3339(caso["agora"].as_str().unwrap()).unwrap();
            let ultima = caso["ultima"].as_str();
            assert_eq!(due(&agora, ultima), caso["devido"].as_bool().unwrap(), "due em {nome}");
            assert_eq!(week_key(&agora), caso["semana"].as_str().unwrap(), "semana em {nome}");
            let alertas = caso["alertas"].as_array().unwrap();
            let uptime = caso["uptime"].as_f64().unwrap();
            let gerado = texto(&caso["series"], alertas, uptime, &agora);
            assert_eq!(gerado, caso["texto"].as_str().unwrap(), "texto em {nome}");
        }
    }

    #[test]
    fn valor_escala_taxa_e_mantem_percentual() {
        assert_eq!(valor(2500000.0, " B/s"), "2,5 MB/s");
        assert_eq!(valor(88.0, "%"), "88%");
        assert_eq!(valor(12.345, "%"), "12.345%");
        assert_eq!(valor(0.0, "%"), "0%");
        let _ = json!(null);
    }
}
