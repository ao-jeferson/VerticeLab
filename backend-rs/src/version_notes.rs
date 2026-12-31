//! O que cada versão traz: texto do commit e resumo (version_notes no Python). Valores de variáveis ficam de fora.

use crate::app_options::{montagem, rotulos, texto};
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, BTreeSet};

pub const INSTALADO: &str = "Instalado antes:";
pub const ENTRANDO: &str = "Vai entrar:";
pub const MUDANCAS: &str = "O que muda:";

struct Servico {
    imagem: String,
    variaveis: BTreeSet<String>,
    pastas: BTreeSet<String>,
    portas: BTreeSet<String>,
    enderecos: BTreeSet<String>,
    resto: Map<String, Value>,
    valores: Value,
}

/// Como _pairs: mapa ou lista KEY=VALOR; None vira "".
fn pares(env: &Value) -> BTreeMap<String, String> {
    let mut m = BTreeMap::new();
    match env {
        Value::Object(o) => {
            for (k, v) in o {
                m.insert(k.clone(), if v.is_null() { String::new() } else { texto(v) });
            }
        }
        Value::Array(a) => {
            for item in a {
                let t = texto(item);
                let (k, v) = t.split_once('=').unwrap_or((t.as_str(), ""));
                m.insert(k.to_string(), v.to_string());
            }
        }
        _ => {}
    }
    m
}

fn servicos(compose: &str) -> BTreeMap<String, Servico> {
    let Ok(raiz) = serde_yaml_ng::from_str::<Value>(compose) else { return BTreeMap::new() };
    let Some(mapa) = raiz.get("services").and_then(Value::as_object) else { return BTreeMap::new() };
    let mut saida = BTreeMap::new();
    for (nome, s) in mapa.iter().filter(|(_, s)| s.is_object()) {
        let env = s.get("environment").cloned().unwrap_or(Value::Null);
        let env = if env.is_null() || matches!(&env, Value::Bool(false)) || env.as_str() == Some("") { Value::Object(Map::new()) } else { env };
        let nomes: BTreeSet<String> = match &env {
            Value::Object(o) => o.keys().cloned().collect(),
            Value::Array(a) => a.iter().map(|e| texto(e).split('=').next().unwrap_or("").to_string()).collect(),
            _ => BTreeSet::new(),
        };
        let pastas: BTreeSet<String> = s.get("volumes").and_then(Value::as_array).cloned().unwrap_or_default().iter().map(|v| montagem(v).1).collect();
        let portas: BTreeSet<String> = s
            .get("ports")
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default()
            .iter()
            .map(|p| match p {
                Value::Object(o) => o.get("published").map(texto).unwrap_or_else(|| "None".into()),
                outro => texto(outro),
            })
            .collect();
        let enderecos: BTreeSet<String> = rotulos(s).into_iter().filter(|(k, _)| k.ends_with(".rule")).map(|(_, v)| v).collect();
        let resto: Map<String, Value> = s
            .as_object()
            .map(|o| o.iter().filter(|(k, _)| !["image", "environment", "volumes", "ports"].contains(&k.as_str())).map(|(k, v)| (k.clone(), v.clone())).collect())
            .unwrap_or_default();
        saida.insert(
            nome.clone(),
            Servico {
                imagem: s.get("image").filter(|v| !v.is_null()).map(texto).unwrap_or_default(),
                variaveis: nomes,
                pastas,
                portas,
                enderecos,
                resto,
                valores: env,
            },
        );
    }
    saida
}

/// Imagem de cada serviço que tem uma (images).
pub fn imagens(compose: &str) -> Map<String, Value> {
    servicos(compose).into_iter().filter(|(_, s)| !s.imagem.is_empty()).map(|(n, s)| (n, Value::String(s.imagem))).collect()
}

/// Diferenças entre dois composes, em frases (changes).
pub fn mudancas(antes: &str, depois: &str) -> Vec<String> {
    let velho = servicos(antes);
    let novo = servicos(depois);
    let mut achados: Vec<String> = novo.iter().filter(|(n, _)| !velho.contains_key(*n)).map(|(n, s)| format!("Entra o serviço {n} ({})", s.imagem)).collect();
    achados.extend(velho.iter().filter(|(n, _)| !novo.contains_key(*n)).map(|(n, s)| format!("Sai o serviço {n} ({})", s.imagem)));
    for (nome, b) in novo.iter().filter(|(n, _)| velho.contains_key(*n)) {
        let a = &velho[nome];
        let onde = if novo.len() > 1 || velho.len() > 1 { format!(" em {nome}") } else { String::new() };
        let tamanho = achados.len();
        if a.imagem != b.imagem {
            achados.push(format!("Imagem{onde}: {} passa a {}", a.imagem, b.imagem));
        }
        for (tipo, va, vb) in [("variável", &a.variaveis, &b.variaveis), ("pasta", &a.pastas, &b.pastas), ("porta", &a.portas, &b.portas)] {
            achados.extend(vb.difference(va).map(|i| format!("Entra a {tipo} {i}{onde}")));
            achados.extend(va.difference(vb).map(|i| format!("Sai a {tipo} {i}{onde}")));
        }
        let (pa, pb) = (pares(&a.valores), pares(&b.valores));
        for (k, v) in &pa {
            if let Some(w) = pb.get(k) {
                if v != w {
                    achados.push(format!("Muda o valor da variável {k}{onde}"));
                }
            }
        }
        if a.enderecos != b.enderecos {
            achados.push(format!("Muda o endereço{onde}"));
        }
        if achados.len() == tamanho && a.resto != b.resto {
            achados.push(format!("Mudam outras opções{onde}"));
        }
    }
    achados
}

/// Texto do commit (message). Cada item tem espaços normalizados.
pub fn mensagem(assunto: &str, quem: &str, origem: &str, instalado: &Map<String, Value>, entrando: &Map<String, Value>, mudados: &[String]) -> String {
    let mut linhas = vec![assunto.to_string(), String::new(), format!("Publicado por: {quem}"), format!("Origem: {origem}")];
    let listas: [(&str, Vec<String>); 3] = [
        (INSTALADO, if instalado.is_empty() { vec!["nada".into()] } else { instalado.iter().map(|(s, r)| format!("{s}: {}", texto(r))).collect() }),
        (ENTRANDO, entrando.iter().map(|(s, r)| format!("{s}: {}", texto(r))).collect()),
        (MUDANCAS, mudados.to_vec()),
    ];
    for (titulo, itens) in listas {
        if !itens.is_empty() {
            linhas.push(titulo.to_string());
            linhas.extend(itens.iter().map(|i| format!("- {}", i.split_whitespace().collect::<Vec<_>>().join(" "))));
        }
    }
    linhas.join("\n")
}

/// Lê de volta a descrição do commit (parse).
pub fn le(corpo: &str) -> Value {
    let mut por = "".to_string();
    let mut origem = String::new();
    let mut instalado: Value = Value::Null;
    let mut entrando: Vec<String> = Vec::new();
    let mut mudancas: Vec<String> = Vec::new();
    let mut atual: Option<&str> = None;
    for linha in corpo.lines() {
        if let Some(r) = linha.strip_prefix("Publicado por: ") {
            por = r.trim().to_string();
        } else if let Some(r) = linha.strip_prefix("Origem: ") {
            origem = r.trim().to_string();
        } else if linha == INSTALADO || linha == ENTRANDO || linha == MUDANCAS {
            atual = Some(match linha {
                INSTALADO => "instalado",
                ENTRANDO => "entrando",
                _ => "mudancas",
            });
            match atual {
                Some("instalado") => instalado = json!([]),
                Some("entrando") => entrando.clear(),
                _ => mudancas.clear(),
            }
        } else if let (Some(c), Some(r)) = (atual, linha.strip_prefix("- ")) {
            if linha != "- nada" {
                let item = r.trim().to_string();
                match c {
                    "instalado" => instalado.as_array_mut().unwrap().push(Value::String(item)),
                    "entrando" => entrando.push(item),
                    _ => mudancas.push(item),
                }
            }
        } else {
            atual = None;
        }
    }
    json!({"by": por, "origin": origem, "installed": instalado, "entering": entrando, "changes": mudancas})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn notas_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/version_notes_casos.json")).unwrap();
        for c in f["mudancas"].as_array().unwrap() {
            let obtido = mudancas(c["antes"].as_str().unwrap(), c["depois"].as_str().unwrap());
            let esperado: Vec<String> = serde_json::from_value(c["esperado"].clone()).unwrap();
            assert_eq!(obtido, esperado, "{}", c["nome"]);
        }
        for c in f["imagens"].as_array().unwrap() {
            assert_eq!(Value::Object(imagens(c["entrada"].as_str().unwrap())), c["esperado"], "imagens");
        }
        for c in f["mensagem"].as_array().unwrap() {
            let e = &c["entrada"];
            let obtido = mensagem(
                e["assunto"].as_str().unwrap(),
                e["quem"].as_str().unwrap(),
                e["origem"].as_str().unwrap(),
                e["instalado"].as_object().unwrap(),
                e["entrando"].as_object().unwrap(),
                &serde_json::from_value::<Vec<String>>(e["mudancas"].clone()).unwrap(),
            );
            assert_eq!(obtido, c["esperado"].as_str().unwrap());
        }
        for c in f["leitura"].as_array().unwrap() {
            let corpo = c["entrada"].as_str().unwrap();
            let obtido = le(corpo);
            assert_eq!(obtido["by"], c["esperado"]["by"]);
            assert_eq!(obtido["origin"], c["esperado"]["origin"]);
            assert_eq!(obtido["changes"], c["esperado"]["changes"]);
            assert_eq!(obtido["entering"], c["esperado"]["entering"]);
        }
    }
}
