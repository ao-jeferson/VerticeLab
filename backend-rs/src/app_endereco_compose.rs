//! Endereço do app dentro do compose gerado: _app_url, _fill_address e repair_yaml (app/main.py e app/app_options.py).
//! LAN_IP entra como parâmetro (vem de infra_env.rs no handler). Casos: tests/gerar_endereco_compose_casos.py.

use crate::app_options::ler;
use serde_json::Value;

/// Endereço do app para mostrar e para trocar {endereco} e {host} (_app_url). Vazio se não houver como saber.
pub fn url_do_app(compose: &str, app: &str, sub: &str, dominio: &str, lan: &str, https_port: Option<i64>, porta: i64) -> String {
    let ip = if lan.is_empty() { "IP-DO-SERVIDOR" } else { lan };
    let rede_host = serde_yaml_ng::from_str::<Value>(compose)
        .ok()
        .and_then(|r| r.get("services").and_then(|s| s.get(app)).and_then(|s| s.get("network_mode")).and_then(Value::as_str).map(String::from))
        .as_deref()
        == Some("host");
    if rede_host {
        return format!("http://{ip}:{porta}");
    }
    if !dominio.is_empty() {
        return format!("https://{sub}.{dominio}");
    }
    let portas = crate::portas_host::portas_do_compose(compose);
    let Some(primeira) = portas.first() else { return String::new() };
    let atual = ler(compose, app, &[], "").and_then(|f| f["port"].as_i64());
    let esquema = match (atual, https_port) {
        (Some(a), Some(h)) if a == h => "https",
        _ => "http",
    };
    format!("{esquema}://{ip}:{primeira}")
}

/// Troca {endereco} e {host} pelo endereço (_fill_address). None: sem endereço do servidor (o Python responde 400).
pub fn preenche_endereco(texto: &str, tem_marcador: bool, url: &str) -> Option<String> {
    if !tem_marcador {
        return Some(texto.to_string());
    }
    if url.is_empty() || url.contains("IP-DO-SERVIDOR") {
        return None;
    }
    let host = url.split_once("://").map(|(_, h)| h).unwrap_or("");
    Some(texto.replace("{endereco}", url).replace("{host}", host))
}

/// Desfaz quebras de linha no meio do YAML (repair_yaml). Devolve o texto e quantas linhas foram juntadas.
pub fn repara_yaml(texto: &str) -> (String, usize) {
    let normal = texto.replace("\r\n", "\n").replace('\r', "\n");
    let linhas: Vec<&str> = normal.split('\n').collect();
    let mut saida: Vec<String> = Vec::new();
    let mut juntadas = 0usize;
    let mut i = 0usize;
    while i < linhas.len() {
        let mut linha = linhas[i].to_string();
        let eh_traco = linha.trim_end().trim_start().starts_with('-') && linha.trim() == "-";
        if eh_traco && i + 1 < linhas.len() && (linhas[i + 1].trim().starts_with('"') || linhas[i + 1].trim().starts_with('\'')) {
            let recuo: String = linha.chars().take_while(|c| c.is_whitespace()).collect();
            linha = format!("{recuo}- {}", linhas[i + 1].trim());
            i += 1;
            juntadas += 1;
        }
        for _ in 0..8 {
            if linha.matches('"').count() % 2 == 0 || i + 1 >= linhas.len() {
                break;
            }
            linha.push_str(linhas[i + 1].trim());
            i += 1;
            juntadas += 1;
        }
        saida.push(linha);
        i += 1;
    }
    (saida.join("\n"), juntadas)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn endereco_e_reparo_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/endereco_compose_casos.json")).unwrap();
        for c in f["url"].as_array().unwrap() {
            let https = c["https_port"].as_i64();
            let obtido = url_do_app(
                c["compose"].as_str().unwrap(),
                c["app"].as_str().unwrap(),
                c["sub"].as_str().unwrap(),
                c["dominio"].as_str().unwrap(),
                c["lan"].as_str().unwrap(),
                https,
                c["port"].as_i64().unwrap(),
            );
            assert_eq!(obtido, c["esperado"].as_str().unwrap(), "{}", c["nome"]);
        }
        for c in f["preenche"].as_array().unwrap() {
            let texto = c["texto"].as_str().unwrap();
            let url = url_do_app(texto, "meuapp", "app", "exemplo.com", c["lan"].as_str().unwrap(), None, 80);
            let obtido = preenche_endereco(texto, true, &url);
            let esperado = c["esperado"].as_str().map(String::from);
            assert_eq!(obtido, esperado);
        }
        for c in f["repara"].as_array().unwrap() {
            let (texto, n) = repara_yaml(c["entrada"].as_str().unwrap());
            assert_eq!(texto, c["esperado"][0].as_str().unwrap());
            assert_eq!(n as i64, c["esperado"][1].as_i64().unwrap());
        }
    }
}
