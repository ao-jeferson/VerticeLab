//! Corpo JSON que não se lê, nas rotas do Início e dos widgets: a mesma resposta do FastAPI.
//!
//! Antes, todo corpo JSON ilegível ou vazio ia ao Python, que gerava o 422 com a mensagem do
//! módulo `json` do CPython. Aqui o Rust faz o mesmo nas rotas da família Início/widgets:
//! acha o primeiro erro como o leitor do CPython 3.12 (mesma mensagem, posição em caracteres),
//! devolve 400 para UTF-8 inválido e `missing` para corpo vazio. O que o Python aceitaria e o
//! `serde_json` não (NaN, Infinity, BOM, UTF-16/32, surrogate solto, aninhamento fundo) segue
//! para o Python, como antes. Fixture gerada pelo FastAPI da imagem: `json_invalido_casos.json`.

use axum::http::StatusCode;
use serde_json::{json, Value};

use crate::validacao;

/// Rotas da família com corpo JSON no Python (um modelo só, sem `embed`).
const COM_CORPO: &[(&str, &str)] = &[
    ("POST", "/api/todos"),
    ("POST", "/api/shortcuts"),
    ("POST", "/api/widgets"),
    ("PUT", "/api/widgets/order"),
    ("PUT", "/api/widgets/{}/place"),
    ("PUT", "/api/widgets/{}/tasks"),
    ("PUT", "/api/widgets/{}/span"),
    ("PUT", "/api/widgets/{}/height"),
    ("PUT", "/api/widgets/{}/note"),
    ("PUT", "/api/home-layout"),
];

/// Rotas da família sem corpo no Python: o FastAPI nem lê o corpo, então o Rust também não.
const SEM_CORPO: &[(&str, &str)] = &[
    ("GET", "/api/todos"),
    ("GET", "/api/shortcuts"),
    ("DELETE", "/api/shortcuts/{}"),
    ("GET", "/api/widgets"),
    ("GET", "/api/widgets/places"),
    ("DELETE", "/api/widgets/{}"),
    ("GET", "/api/widgets/{}/weather"),
    ("GET", "/api/widgets/{}/feed"),
    ("GET", "/api/widgets/{}/minecraft"),
    ("GET", "/api/widgets/{}/rates"),
    ("GET", "/api/widgets/{}/calendar"),
    ("GET", "/api/widgets/{}/uptime-kuma"),
    ("GET", "/api/widgets/{}/github"),
    ("GET", "/api/widgets/{}/vikunja"),
    ("GET", "/api/widgets/{}/trello"),
    ("GET", "/api/weather"),
    ("GET", "/api/home-layout"),
];

/// Aninhamento até onde a resposta foi conferida com o Python. Mais fundo, o Python decide.
const FUNDO_MAXIMO: usize = 300;
/// Limite de dígitos de inteiro do CPython (`sys.get_int_max_str_digits`): acima, ele falha de outro jeito.
const DIGITOS_MAXIMOS: usize = 4300;

#[derive(Debug, PartialEq, Eq)]
pub enum Familia {
    ComCorpo,
    SemCorpo,
}

fn casa(padrao: &str, caminho: &str) -> bool {
    let p: Vec<&str> = padrao.split('/').collect();
    let c: Vec<&str> = caminho.trim_end_matches('/').split('/').collect();
    p.len() == c.len() && p.iter().zip(&c).all(|(ps, cs)| ps == cs || (*ps == "{}" && !cs.is_empty()))
}

/// A rota é da família Início/widgets? Diz também se o Python lê corpo nela.
pub fn familia(metodo: &str, caminho: &str) -> Option<Familia> {
    let na = |lista: &[(&str, &str)]| lista.iter().any(|(m, p)| m.eq_ignore_ascii_case(metodo) && casa(p, caminho));
    // Com corpo primeiro: PUT /api/widgets/order não pode cair no DELETE /api/widgets/{}.
    if na(COM_CORPO) {
        Some(Familia::ComCorpo)
    } else if na(SEM_CORPO) {
        Some(Familia::SemCorpo)
    } else {
        None
    }
}

/// O FastAPI só lê como JSON `application/json` e `application/*+json` (maiúsculas à parte).
pub fn tipo_json(tipo: &str) -> bool {
    let essencia = tipo.split(';').next().unwrap_or("").trim().to_ascii_lowercase();
    match essencia.split_once('/') {
        Some(("application", sub)) => sub == "json" || sub.ends_with("+json"),
        _ => false,
    }
}

#[derive(Debug, PartialEq)]
pub enum Decisao {
    /// Resposta igual à do FastAPI.
    Responde(StatusCode, Value),
    /// O Python aceitaria ou a resposta não foi conferida: segue para ele.
    Repassa,
}

/// Corpo que o `serde_json` não leu (ou vazio), numa rota com corpo: o que o FastAPI responderia.
pub fn recusa(bytes: &[u8]) -> Decisao {
    if bytes.is_empty() {
        let erros = vec![validacao::erro("missing", vec![json!("body")], "Field required", &Value::Null, None)];
        let (st, corpo) = validacao::resposta(erros);
        return Decisao::Responde(st, corpo);
    }
    if !utf8_no_python(bytes) {
        return Decisao::Repassa;
    }
    let texto = match std::str::from_utf8(bytes) {
        Ok(t) => t,
        Err(e) => {
            let resto = &bytes[e.valid_up_to()..];
            if is_surrogate_well_formed(resto) {
                return Decisao::Repassa;
            }
            return Decisao::Responde(StatusCode::BAD_REQUEST, json!({"detail": "There was an error parsing the body"}));
        }
    };
    let chars: Vec<char> = texto.chars().collect();
    match (Leitor { s: &chars }).documento() {
        Ok(()) | Err(Falha::Desiste) => Decisao::Repassa,
        Err(Falha::Erro(msg, pos)) => {
            let (st, corpo) = validacao::resposta(validacao::json_invalido(pos, msg));
            Decisao::Responde(st, corpo)
        }
    }
}

fn is_surrogate_well_formed(resto: &[u8]) -> bool {
    if resto.len() < 3 {
        return false;
    }
    let is_surrogate = resto[0] == 0xed && (0xa0..=0xbf).contains(&resto[1]) && (0x80..=0xbf).contains(&resto[2]);
    if !is_surrogate {
        return false;
    }
    if resto.len() == 3 {
        return true;
    }
    let after_surrogate = &resto[3..];
    std::str::from_utf8(after_surrogate).is_ok()
}

/// `json.detect_encoding` do Python: só segue aqui o que ele leria como UTF-8 sem BOM.
fn utf8_no_python(b: &[u8]) -> bool {
    const BOMS: [&[u8]; 5] = [b"\x00\x00\xfe\xff", b"\xff\xfe\x00\x00", b"\xfe\xff", b"\xff\xfe", b"\xef\xbb\xbf"];
    if BOMS.iter().any(|bom| b.starts_with(bom)) {
        return false;
    }
    match b.len() {
        n if n >= 4 => b[0] != 0 && b[1] != 0,
        2 => b[0] != 0 && b[1] != 0,
        _ => true,
    }
}


enum Falha {
    Erro(&'static str, usize),
    Desiste,
}

type Passo = Result<usize, Falha>;

/// Leitor com as regras do `_json.c` do CPython 3.12: só acha onde e por que falha.
struct Leitor<'a> {
    s: &'a [char],
}

impl Leitor<'_> {
    fn em(&self, i: usize) -> Option<char> {
        self.s.get(i).copied()
    }

    fn espaco(&self, mut i: usize) -> usize {
        while matches!(self.em(i), Some(' ' | '\t' | '\n' | '\r')) {
            i += 1;
        }
        i
    }

    fn documento(&self) -> Result<(), Falha> {
        let fim = self.valor(self.espaco(0), 0)?;
        let fim = self.espaco(fim);
        if fim != self.s.len() {
            return Err(Falha::Erro("Extra data", fim));
        }
        Ok(())
    }

    fn palavra(&self, i: usize, p: &str) -> bool {
        let n = p.chars().count();
        // Como o C (`idx + n - 1 < length`): palavra cortada no fim cai no número e vira "Expecting value".
        i + n <= self.s.len() && self.s[i..i + n].iter().copied().eq(p.chars())
    }

    fn valor(&self, i: usize, fundo: usize) -> Passo {
        let Some(c) = self.em(i) else {
            return Err(Falha::Erro("Expecting value", i));
        };
        match c {
            '"' => return self.texto(i + 1),
            '{' | '[' if fundo >= FUNDO_MAXIMO => return Err(Falha::Desiste),
            '{' => return self.objeto(i + 1, fundo + 1),
            '[' => return self.lista(i + 1, fundo + 1),
            _ => {}
        }
        for p in ["null", "true", "false", "NaN", "Infinity", "-Infinity"] {
            if p.starts_with(c) && self.palavra(i, p) {
                return Ok(i + p.chars().count());
            }
        }
        self.numero(i)
    }

    fn objeto(&self, i: usize, fundo: usize) -> Passo {
        let mut i = self.espaco(i);
        if self.em(i) == Some('}') {
            return Ok(i + 1);
        }
        loop {
            if self.em(i) != Some('"') {
                return Err(Falha::Erro("Expecting property name enclosed in double quotes", i));
            }
            i = self.espaco(self.texto(i + 1)?);
            if self.em(i) != Some(':') {
                return Err(Falha::Erro("Expecting ':' delimiter", i));
            }
            i = self.espaco(self.valor(self.espaco(i + 1), fundo)?);
            match self.em(i) {
                Some('}') => return Ok(i + 1),
                Some(',') => i = self.espaco(i + 1),
                _ => return Err(Falha::Erro("Expecting ',' delimiter", i)),
            }
        }
    }

    fn lista(&self, i: usize, fundo: usize) -> Passo {
        let mut i = self.espaco(i);
        if self.em(i) == Some(']') {
            return Ok(i + 1);
        }
        loop {
            i = self.espaco(self.valor(i, fundo)?);
            match self.em(i) {
                Some(']') => return Ok(i + 1),
                Some(',') => i = self.espaco(i + 1),
                _ => return Err(Falha::Erro("Expecting ',' delimiter", i)),
            }
        }
    }

    fn hex4(&self, de: usize) -> Option<u32> {
        let mut v = 0;
        for i in de..de + 4 {
            v = v * 16 + self.em(i)?.to_digit(16)?;
        }
        Some(v)
    }

    /// `scanstring_unicode`: `fim` aponta logo depois da aspa de abertura.
    fn texto(&self, mut fim: usize) -> Passo {
        let inicio = fim - 1;
        let n = self.s.len();
        loop {
            let mut prox = fim;
            while prox < n && !matches!(self.s[prox], '"' | '\\') {
                if (self.s[prox] as u32) <= 0x1f {
                    return Err(Falha::Erro("Invalid control character at", prox));
                }
                prox += 1;
            }
            match self.em(prox) {
                None => return Err(Falha::Erro("Unterminated string starting at", inicio)),
                Some('"') => return Ok(prox + 1),
                _ => {}
            }
            prox += 1;
            let Some(c) = self.em(prox) else {
                return Err(Falha::Erro("Unterminated string starting at", inicio));
            };
            if c != 'u' {
                fim = prox + 1;
                if !matches!(c, '"' | '\\' | '/' | 'b' | 'f' | 'n' | 'r' | 't') {
                    return Err(Falha::Erro("Invalid \\escape", fim - 2));
                }
                continue;
            }
            prox += 1;
            fim = prox + 4;
            if fim >= n {
                return Err(Falha::Erro("Invalid \\uXXXX escape", prox - 1));
            }
            let Some(alto) = self.hex4(prox) else {
                return Err(Falha::Erro("Invalid \\uXXXX escape", fim - 5));
            };
            if (0xd800..=0xdbff).contains(&alto) && fim + 6 < n && self.s[fim] == '\\' && self.s[fim + 1] == 'u' {
                match self.hex4(fim + 2) {
                    None => return Err(Falha::Erro("Invalid \\uXXXX escape", fim + 1)),
                    Some(baixo) if (0xdc00..=0xdfff).contains(&baixo) => fim += 6,
                    Some(_) => {}
                }
            }
        }
    }

    /// `_match_number_unicode`: sem número, o erro é "Expecting value" no começo.
    fn numero(&self, inicio: usize) -> Passo {
        let digito = |i: usize| self.em(i).is_some_and(|c| c.is_ascii_digit());
        let ultimo = self.s.len().saturating_sub(1);
        let mut i = inicio;
        if self.em(i) == Some('-') {
            i += 1;
        }
        match self.em(i) {
            Some('1'..='9') => {
                while digito(i) {
                    i += 1;
                }
            }
            Some('0') => i += 1,
            _ => return Err(Falha::Erro("Expecting value", inicio)),
        }
        let mut real = false;
        if i < ultimo && self.s[i] == '.' && digito(i + 1) {
            real = true;
            i += 2;
            while digito(i) {
                i += 1;
            }
        }
        if i < ultimo && matches!(self.s[i], 'e' | 'E') {
            let e = i;
            i += 1;
            if i < ultimo && matches!(self.s[i], '-' | '+') {
                i += 1;
            }
            while digito(i) {
                i += 1;
            }
            if digito(i - 1) {
                real = true;
            } else {
                i = e;
            }
        }
        let digitos = self.s[inicio..i].iter().filter(|c| c.is_ascii_digit()).count();
        if !real && digitos > DIGITOS_MAXIMOS {
            return Err(Falha::Desiste);
        }
        Ok(i)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[derive(serde::Deserialize)]
    struct Caso {
        caminho: String,
        tipo: String,
        corpo_hex: String,
        status: u16,
        resposta: Value,
    }

    fn bytes(hex: &str) -> Vec<u8> {
        (0..hex.len()).step_by(2).map(|i| u8::from_str_radix(&hex[i..i + 2], 16).unwrap()).collect()
    }

    /// Cada caso gerado pelo FastAPI: mesma resposta, ou repasse quando o Python aceitou o corpo.
    #[test]
    fn mesma_resposta_do_fastapi() {
        let fixture: Value = serde_json::from_str(include_str!("../tests/fixtures/json_invalido_casos.json")).unwrap();
        assert!(fixture["python"].as_str().unwrap().starts_with("3.12."));
        let casos: Vec<Caso> = serde_json::from_value(fixture["casos"].clone()).unwrap();
        let mut respondidos = 0;
        for c in &casos {
            let corpo = bytes(&c.corpo_hex);
            let rotulo = format!("{} {:?} ({})", c.caminho, String::from_utf8_lossy(&corpo), c.tipo);
            if !tipo_json(&c.tipo) {
                // O Python não leu como JSON: quem responde é ele.
                assert_ne!(c.resposta["detail"][0]["type"], "json_invalid", "{rotulo}");
                continue;
            }
            assert!(serde_json::from_slice::<Value>(&corpo).is_err(), "serde leu {rotulo}");
            let python_recusou_corpo = c.status == 400
                || c.resposta["detail"][0]["type"] == "json_invalid"
                || (corpo.is_empty() && c.resposta["detail"][0]["type"] == "missing");
            match recusa(&corpo) {
                Decisao::Responde(st, v) => {
                    assert_eq!(st.as_u16(), c.status, "{rotulo}");
                    assert_eq!(v, c.resposta, "{rotulo}");
                    respondidos += 1;
                }
                Decisao::Repassa => assert!(
                    !python_recusou_corpo || !utf8_no_python(&corpo),
                    "repassou o que o Rust devia responder: {rotulo} -> {}",
                    c.resposta
                ),
            }
        }
        assert!(respondidos >= 80, "só {respondidos} casos respondidos pelo Rust");
    }

    #[test]
    fn rotas_da_familia() {
        assert_eq!(familia("PUT", "/api/widgets/order"), Some(Familia::ComCorpo));
        assert_eq!(familia("put", "/api/widgets/abc/span"), Some(Familia::ComCorpo));
        assert_eq!(familia("POST", "/api/todos"), Some(Familia::ComCorpo));
        assert_eq!(familia("DELETE", "/api/widgets/abc"), Some(Familia::SemCorpo));
        assert_eq!(familia("GET", "/api/widgets/abc/feed"), Some(Familia::SemCorpo));
        assert_eq!(familia("DELETE", "/api/widgets/"), None);
        assert_eq!(familia("PUT", "/api/widgets/abc/outra"), None);
        // Outras famílias seguem como antes.
        assert_eq!(familia("PUT", "/api/alerts/settings"), None);
        assert_eq!(familia("POST", "/api/groups"), None);
    }

    #[test]
    fn tipo_json_como_o_fastapi() {
        assert!(tipo_json("application/json"));
        assert!(tipo_json("Application/JSON; charset=utf-8"));
        assert!(tipo_json("application/vnd.api+json"));
        assert!(!tipo_json("text/json"));
        assert!(!tipo_json("application/x-json"));
        assert!(!tipo_json(""));
    }

    #[test]
    fn fundo_demais_e_numero_gigante_ficam_com_o_python() {
        let fundo = "[".repeat(FUNDO_MAXIMO + 1);
        assert_eq!(recusa(fundo.as_bytes()), Decisao::Repassa);
        let gigante = format!("[{}", "9".repeat(DIGITOS_MAXIMOS + 1));
        assert_eq!(recusa(gigante.as_bytes()), Decisao::Repassa);
        let no_limite = format!("[{}", "9".repeat(DIGITOS_MAXIMOS));
        assert!(matches!(recusa(no_limite.as_bytes()), Decisao::Responde(..)));
    }
}
