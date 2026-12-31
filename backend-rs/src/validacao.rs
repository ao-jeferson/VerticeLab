//! Validação de corpo de requisição no formato de erro do FastAPI/Pydantic (422).
//!
//! As fixtures de `tests/fixtures/erros_pydantic.json` foram geradas pelo próprio Pydantic
//! do projeto (`gerar_erros_pydantic.py`). Cada função aqui devolve a mesma lista de erros
//! que o FastAPI devolveria para o mesmo corpo, com `type`, `loc`, `msg`, `input` e `ctx`.

use axum::http::StatusCode;
use serde_json::{json, Map, Value};

pub type Erros = Vec<Value>;

pub fn erro(tipo: &str, loc: Vec<Value>, msg: &str, input: &Value, ctx: Option<Value>) -> Value {
    let mut e = json!({"type": tipo, "loc": loc, "msg": msg, "input": input});
    if let Some(c) = ctx {
        e["ctx"] = c;
    }
    e
}

/// Resposta 422 com a lista de erros, como o FastAPI.
pub fn resposta(erros: Erros) -> (StatusCode, Value) {
    (StatusCode::UNPROCESSABLE_ENTITY, json!({"detail": erros}))
}

/// Corpo que não é objeto (lista, texto, nulo): o modelo não consegue ler os campos.
pub fn objeto(corpo: &Value) -> Result<&Map<String, Value>, Erros> {
    match corpo.as_object() {
        Some(m) => Ok(m),
        None if corpo.is_null() => Err(vec![erro("missing", vec![json!("body")], "Field required", corpo, None)]),
        None => Err(vec![erro(
            "model_attributes_type",
            vec![json!("body")],
            "Input should be a valid dictionary or object to extract fields from",
            corpo,
            None,
        )]),
    }
}

/// JSON que não se lê: o FastAPI devolve `json_invalid` com a posição do erro.
pub fn json_invalido(pos: usize, detalhe: &str) -> Erros {
    vec![erro(
        "json_invalid",
        vec![json!("body"), json!(pos)],
        "JSON decode error",
        &json!({}),
        Some(json!({"error": detalhe})),
    )]
}

fn caminho(pai: &[Value], campo: &str) -> Vec<Value> {
    let mut loc = pai.to_vec();
    loc.push(json!(campo));
    loc
}

fn ausente(obj: &Map<String, Value>, pai: &[Value], campo: &str, erros: &mut Erros) {
    erros.push(erro("missing", caminho(pai, campo), "Field required", &Value::Object(obj.clone()), None));
}

/// Inteiro com limites opcionais (lax, como o Pydantic: aceita bool, texto numérico e float inteiro).
pub fn inteiro(obj: &Map<String, Value>, pai: &[Value], campo: &str, ge: Option<i64>, le: Option<i64>, erros: &mut Erros) -> Option<i64> {
    let Some(v) = obj.get(campo) else {
        ausente(obj, pai, campo, erros);
        return None;
    };
    let loc = caminho(pai, campo);
    let n = match v {
        Value::Bool(b) => Some(*b as i64),
        Value::Number(num) => match num.as_i64() {
            Some(i) => Some(i),
            None => match num.as_f64() {
                Some(f) if f.fract() == 0.0 => Some(f as i64),
                Some(_) => {
                    erros.push(erro("int_from_float", loc.clone(), "Input should be a valid integer, got a number with a fractional part", v, None));
                    return None;
                }
                None => None,
            },
        },
        Value::String(s) => s.trim().parse::<i64>().ok(),
        _ => None,
    };
    let Some(n) = n else {
        erros.push(erro(
            "int_parsing",
            loc.clone(),
            "Input should be a valid integer, unable to parse string as an integer",
            v,
            None,
        ));
        return None;
    };
    if let Some(min) = ge {
        if n < min {
            erros.push(erro("greater_than_equal", loc.clone(), &format!("Input should be greater than or equal to {min}"), v, Some(json!({"ge": min}))));
            return None;
        }
    }
    if let Some(max) = le {
        if n > max {
            erros.push(erro("less_than_equal", loc.clone(), &format!("Input should be less than or equal to {max}"), v, Some(json!({"le": max}))));
            return None;
        }
    }
    Some(n)
}

/// Texto (`str`) com limite de tamanho; campo ausente usa `padrao` quando há padrão.
pub fn texto(obj: &Map<String, Value>, pai: &[Value], campo: &str, max: Option<usize>, padrao: Option<&str>, erros: &mut Erros) -> Option<String> {
    let loc = caminho(pai, campo);
    let v = match obj.get(campo) {
        Some(v) => v,
        None => {
            return match padrao {
                Some(p) => Some(p.to_string()),
                None => {
                    ausente(obj, pai, campo, erros);
                    None
                }
            };
        }
    };
    let Some(s) = v.as_str() else {
        erros.push(erro("string_type", loc.clone(), "Input should be a valid string", v, None));
        return None;
    };
    if let Some(m) = max {
        if s.chars().count() > m {
            erros.push(erro("string_too_long", loc.clone(), &format!("String should have at most {m} characters"), v, Some(json!({"max_length": m}))));
            return None;
        }
    }
    Some(s.to_string())
}

/// Booleano (lax: aceita 0/1 e "true"/"false"), campo ausente usa `padrao`.
pub fn booleano(obj: &Map<String, Value>, pai: &[Value], campo: &str, padrao: bool, erros: &mut Erros) -> Option<bool> {
    let loc = caminho(pai, campo);
    let Some(v) = obj.get(campo) else {
        return Some(padrao);
    };
    let r = match v {
        Value::Bool(b) => Some(*b),
        Value::Number(n) if n.as_i64() == Some(0) => Some(false),
        Value::Number(n) if n.as_i64() == Some(1) => Some(true),
        Value::String(s) => match s.to_ascii_lowercase().as_str() {
            "true" | "1" | "yes" | "on" => Some(true),
            "false" | "0" | "no" | "off" => Some(false),
            _ => None,
        },
        _ => None,
    };
    if r.is_none() {
        erros.push(erro("bool_parsing", loc.clone(), "Input should be a valid boolean, unable to interpret input", v, None));
    }
    r
}

/// Lista de itens com limite de tamanho. Itens são validados pela função `item`.
pub fn lista<T>(
    obj: &Map<String, Value>,
    pai: &[Value],
    campo: &str,
    max: usize,
    erros: &mut Erros,
    mut item: impl FnMut(&Value, &[Value], &mut Erros) -> Option<T>,
) -> Option<Vec<T>> {
    let loc = caminho(pai, campo);
    let Some(v) = obj.get(campo) else {
        ausente(obj, pai, campo, erros);
        return None;
    };
    let Some(itens) = v.as_array() else {
        erros.push(erro("list_type", loc.clone(), "Input should be a valid list", v, None));
        return None;
    };
    if itens.len() > max {
        erros.push(erro("too_long", loc.clone(), &format!("List should have at most {max} items after validation, not {}", itens.len()), v, Some(json!({"field_type": "List", "max_length": max, "actual_length": itens.len()}))));
        return None;
    }
    let mut saida = Vec::new();
    let antes = erros.len();
    let base = caminho(pai, campo);
    for (i, x) in itens.iter().enumerate() {
        let mut sub = base.clone();
        sub.push(json!(i));
        if let Some(t) = item(x, &sub, erros) {
            saida.push(t);
        }
    }
    if erros.len() != antes {
        return None;
    }
    Some(saida)
}

/// Número real (lax, como o Pydantic: aceita bool e texto numérico, recusa inf/nan).
pub fn real(obj: &Map<String, Value>, pai: &[Value], campo: &str, erros: &mut Erros) -> Option<f64> {
    let loc = caminho(pai, campo);
    let Some(v) = obj.get(campo) else {
        ausente(obj, pai, campo, erros);
        return None;
    };
    let n = match v {
        Value::Bool(b) => Some(if *b { 1.0 } else { 0.0 }),
        Value::Number(num) => num.as_f64(),
        Value::String(s) => match s.trim().parse::<f64>() {
            Ok(f) => Some(f),
            Err(_) => {
                erros.push(erro("float_parsing", loc, "Input should be a valid number, unable to parse string as a number", v, None));
                return None;
            }
        },
        _ => {
            erros.push(erro("float_type", loc, "Input should be a valid number", v, None));
            return None;
        }
    };
    n.filter(|f| f.is_finite())
}

/// Texto solto (item de lista): precisa ser `str`, sem limite.
pub fn texto_solto(valor: &Value, pai: &[Value], erros: &mut Erros) -> Option<String> {
    match valor.as_str() {
        Some(s) => Some(s.to_string()),
        None => {
            erros.push(erro("string_type", pai.to_vec(), "Input should be a valid string", valor, None));
            None
        }
    }
}

/// Fecha a validação: sem erro, devolve o valor; com erro, devolve a resposta 422.
pub fn fim<T>(valor: T, erros: Erros) -> Result<T, (StatusCode, Value)> {
    if erros.is_empty() {
        Ok(valor)
    } else {
        Err(resposta(erros))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn inteiro_recusa_texto_como_o_pydantic() {
        let corpo = json!({"rev": "x"});
        let mut e = Vec::new();
        assert_eq!(inteiro(corpo.as_object().unwrap(), &[json!("body")], "rev", None, None, &mut e), None);
        assert_eq!(e[0]["type"], "int_parsing");
        assert_eq!(e[0]["msg"], "Input should be a valid integer, unable to parse string as an integer");
        assert_eq!(e[0]["loc"], json!(["body", "rev"]));
    }

    #[test]
    fn inteiro_ausente_usa_o_objeto_inteiro_como_input() {
        let corpo = json!({"title": "a"});
        let mut e = Vec::new();
        inteiro(corpo.as_object().unwrap(), &[json!("body")], "rev", None, None, &mut e);
        assert_eq!(e[0]["type"], "missing");
        assert_eq!(e[0]["input"], corpo);
    }

    #[test]
    fn limite_de_altura_tem_ctx() {
        let corpo = json!({"height": 99999});
        let mut e = Vec::new();
        inteiro(corpo.as_object().unwrap(), &[json!("body")], "height", Some(0), Some(800), &mut e);
        assert_eq!(e[0]["type"], "less_than_equal");
        assert_eq!(e[0]["ctx"], json!({"le": 800}));
    }

    #[test]
    fn corpo_que_nao_e_objeto_vira_model_attributes_type() {
        let e = objeto(&json!([1, 2])).unwrap_err();
        assert_eq!(e[0]["type"], "model_attributes_type");
        assert_eq!(e[0]["loc"], json!(["body"]));
    }
}
