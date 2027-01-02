//! Partes puras dos deploys do Komodo (app/komodo_setup.py): se a falha foi a limpeza de imagens
//! (repete o deploy) e o resumo do motivo. Sem rede. Paridade: tests/fixtures/komodo_deploy_casos.json,
//! gerada por tests/gerar_komodo_deploy.py a partir do Python.

use regex::Regex;
use serde_json::Value;
use std::sync::OnceLock;

fn re_limpeza() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"(?s)lease\b.*does not exist").expect("regex fixa"))
}

fn re_enfeite() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"\x1b\[[0-9;]*m|<[^>]+>").expect("regex fixa"))
}

fn texto<'a>(v: &'a Value, chave: &str) -> &'a str {
    v.get(chave).and_then(Value::as_str).unwrap_or("")
}

/// Igual a interrupted_by_prune: a falha veio da limpeza de imagens do Komodo (auto_prune) e repetir resolve.
pub fn interrompido_por_limpeza(update: &Value) -> bool {
    if update.get("success").and_then(Value::as_bool).unwrap_or(false) {
        return false;
    }
    let tem_alvo = update.get("target").and_then(|t| t.get("id")).and_then(Value::as_str).map_or(false, |s| !s.is_empty());
    if !tem_alvo {
        return false;
    }
    let saida: Vec<&str> = update.get("logs").and_then(Value::as_array).map(Vec::as_slice).unwrap_or(&[])
        .iter()
        .filter(|l| !l.get("success").and_then(Value::as_bool).unwrap_or(false))
        .map(|l| texto(l, "stderr"))
        .collect();
    re_limpeza().is_match(&saida.join("\n"))
}

/// Igual a failure_reason: etapa que falhou e o fim da saída (400 caracteres).
pub fn motivo_da_falha(update: &Value) -> String {
    let falha = update.get("logs").and_then(Value::as_array).and_then(|logs| {
        logs.iter().find(|l| !l.get("success").and_then(Value::as_bool).unwrap_or(false))
    });
    let Some(falha) = falha else {
        return "o Komodo não informou o motivo".into();
    };
    let etapa = Some(texto(falha, "stage")).filter(|s| !s.is_empty()).unwrap_or("deploy");
    let bruto = Some(texto(falha, "stderr")).filter(|s| !s.is_empty()).unwrap_or_else(|| texto(falha, "stdout"));
    let limpo = re_enfeite().replace_all(bruto, "").trim().to_string();
    if limpo.is_empty() {
        return format!("falha em {etapa}");
    }
    let fim: String = {
        let mut trecho: Vec<char> = limpo.chars().rev().take(400).collect();
        trecho.reverse();
        trecho.into_iter().collect()
    };
    format!("{etapa}: {fim}")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn deploy_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/komodo_deploy_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let update = &caso["update"];
            assert_eq!(interrompido_por_limpeza(update), caso["interrompido_por_limpeza"].as_bool().unwrap(), "caso: {}", caso["nome"]);
            assert_eq!(motivo_da_falha(update), caso["motivo"].as_str().unwrap(), "caso: {}", caso["nome"]);
        }
    }
}
