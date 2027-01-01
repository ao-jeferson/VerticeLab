//! Cliente de leitura da API do Komodo, igual a app/komodo_cliente.py.
//! Só chamadas de leitura (`/read/<Tipo>`). Nenhuma escrita (`/execute/...`) entra aqui.
//! As chaves nunca aparecem em Debug, log ou mensagem de erro.
use serde_json::Value;
use std::fmt;

/// Chave e segredo do Komodo. Debug não mostra os valores.
#[derive(Clone)]
pub struct Credenciais {
    pub chave: String,
    pub segredo: String,
}

impl fmt::Debug for Credenciais {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("Credenciais { chave: <oculta>, segredo: <oculto> }")
    }
}

/// Erro de leitura, com a mesma mensagem e o mesmo status do Python.
#[derive(Debug, PartialEq)]
pub struct ErroKomodo {
    pub status: u16,
    pub detalhe: String,
}

/// Endereço da chamada: base sem barra final, depois `/read/<Tipo>`. Só `read` é aceito aqui.
pub fn url_de_leitura(base: &str, tipo: &str) -> String {
    format!("{}/read/{}", base.trim_end_matches('/'), tipo)
}

/// Igual ao texto de erro de _komodo_call: HTTP >= 400 vira 502 com o início da resposta (200 caracteres).
pub fn erro_http(tipo: &str, codigo: u16, corpo: &str) -> ErroKomodo {
    let trecho: String = corpo.chars().take(200).collect();
    ErroKomodo { status: 502, detalhe: format!("Komodo {tipo} falhou: HTTP {codigo} {trecho}") }
}

/// Lê a resposta como JSON; se não for JSON, devolve o texto, como o Python.
pub fn corpo_da_resposta(texto: &str) -> Value {
    serde_json::from_str(texto).unwrap_or_else(|_| Value::String(texto.to_string()))
}

/// Chamada de leitura de fato. Sem credenciais, o caller responde 503 antes de chegar aqui.
pub async fn le(base: &str, cred: &Credenciais, tipo: &str, params: &Value) -> Result<Value, ErroKomodo> {
    let cliente = reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(10))
        .build()
        .map_err(|_| ErroKomodo { status: 503, detalhe: format!("Komodo inacessível em {base}") })?;
    let resposta = cliente
        .post(url_de_leitura(base, tipo))
        .header("X-API-KEY", &cred.chave)
        .header("X-API-SECRET", &cred.segredo)
        .json(params)
        .send()
        .await
        .map_err(|_| ErroKomodo { status: 503, detalhe: format!("Komodo inacessível em {base}") })?;
    let codigo = resposta.status().as_u16();
    let texto = resposta.text().await.unwrap_or_default();
    if codigo >= 400 {
        return Err(erro_http(tipo, codigo, &texto));
    }
    Ok(corpo_da_resposta(&texto))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn endereco_de_leitura_bate_com_o_python() {
        assert_eq!(url_de_leitura("http://verticelab-komodo-core:9120", "ListServers"), "http://verticelab-komodo-core:9120/read/ListServers");
        assert_eq!(url_de_leitura("http://x:9120/", "GetUpdate"), "http://x:9120/read/GetUpdate");
    }

    #[test]
    fn erro_http_tem_o_mesmo_texto_e_corta_em_200_caracteres() {
        let corpo = "é".repeat(300);
        let e = erro_http("GetUpdate", 500, &corpo);
        assert_eq!(e.status, 502);
        assert_eq!(e.detalhe, format!("Komodo GetUpdate falhou: HTTP 500 {}", "é".repeat(200)));
    }

    #[test]
    fn credencial_nunca_aparece_no_debug() {
        let c = Credenciais { chave: "chave-secreta".into(), segredo: "segredo-secreto".into() };
        let texto = format!("{c:?}");
        assert!(!texto.contains("chave-secreta"));
        assert!(!texto.contains("segredo-secreto"));
    }

    #[test]
    fn casos_do_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/komodo_leitura_casos.json")).unwrap();
        for c in casos {
            match c["tipo"].as_str().unwrap() {
                "url" => assert_eq!(url_de_leitura(c["base"].as_str().unwrap(), c["entrada"].as_str().unwrap()), c["saida"].as_str().unwrap()),
                "erro" => assert_eq!(erro_http(c["tipo_rpc"].as_str().unwrap(), c["codigo"].as_u64().unwrap() as u16, c["corpo"].as_str().unwrap()).detalhe, c["saida"].as_str().unwrap()),
                "corpo" => assert_eq!(corpo_da_resposta(c["texto"].as_str().unwrap()), c["saida"]),
                _ => panic!("caso desconhecido"),
            }
        }
    }

    #[test]
    fn corpo_que_nao_e_json_vira_texto() {
        assert_eq!(corpo_da_resposta("[1,2]"), serde_json::json!([1, 2]));
        assert_eq!(corpo_da_resposta("oi"), Value::String("oi".into()));
    }
}
