//! Pré-visualização da limpeza de disco, igual a host_admin.cleanup_preview.
//! Só lê: o que cada ação apagaria, sem apagar nada. A execução
//! (POST /api/host/cleanup/run) segue no Python nesta etapa.

use serde_json::{json, Value};

pub const JOURNAL_DAYS: u32 = 14;
pub const TMP_DAYS: u32 = 10;

const SUM_BYTES: &str = "awk '{ s += $1; n++ } END { print \"bytes=\" s + 0; print \"count=\" n + 0 }'";

/// Itens na mesma ordem do dicionário CLEANUPS do Python: id, título, detalhe.
pub fn itens() -> Vec<(&'static str, String, String)> {
    vec![
        (
            "journal",
            "Logs antigos do sistema".to_string(),
            format!("Logs do systemd com mais de {JOURNAL_DAYS} dias. Logs dos containers e dos apps não entram."),
        ),
        (
            "apt",
            "Cache de pacotes do apt".to_string(),
            "Pacotes baixados para instalação que já foram instalados. Não remove programa algum.".to_string(),
        ),
        (
            "tmp",
            "Arquivos temporários antigos".to_string(),
            format!("Arquivos em /tmp e /var/tmp sem mudança nem leitura há mais de {TMP_DAYS} dias."),
        ),
        (
            "docker",
            "Cache de build e imagens sem nome do Docker".to_string(),
            "Só camadas que nenhum container usa. Volumes e containers não são tocados.".to_string(),
        ),
    ]
}

/// Mesmo PREVIEWS de host_admin.py. O item docker não tem script: vem do /system/df.
pub fn script_previa(item: &str) -> Option<String> {
    match item {
        "journal" => Some(format!(
            "find /var/log/journal -type f -name '*@*.journal*' -mtime +{JOURNAL_DAYS} -printf '%s\\n' 2>/dev/null | {SUM_BYTES}"
        )),
        "apt" => Some(format!(
            "find /var/cache/apt/archives -maxdepth 1 -name '*.deb' -printf '%s\\n' 2>/dev/null | {SUM_BYTES}"
        )),
        "tmp" => Some(format!(
            "find /tmp /var/tmp -xdev -type f -mtime +{TMP_DAYS} -atime +{TMP_DAYS} \
             -not -path '*/systemd-private-*' -printf '%s %p\\n' 2>/dev/null | sort -rn | \
             awk '{{ s += $1; n++; if (n <= 20) print \"item=\" $0 }} END {{ print \"bytes=\" s + 0; print \"count=\" n + 0 }}'"
        )),
        _ => None,
    }
}

/// Igual a host_admin._parse_preview.
pub fn analisa_previa(texto: &str) -> Value {
    let mut bytes: i64 = 0;
    let mut count: i64 = 0;
    let mut sample: Vec<Value> = Vec::new();
    for linha in texto.lines() {
        if let Some(resto) = linha.strip_prefix("item=") {
            let (tamanho, caminho) = match resto.split_once(' ') {
                Some((t, c)) => (t, c),
                None => (resto, ""),
            };
            if !tamanho.is_empty() && tamanho.bytes().all(|b| b.is_ascii_digit()) {
                if let Ok(size) = tamanho.parse::<i64>() {
                    sample.push(json!({"size": size, "path": caminho}));
                }
            }
        } else if let Some(v) = linha.strip_prefix("bytes=") {
            if !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()) {
                bytes = v.parse().unwrap_or(0);
            }
        } else if let Some(v) = linha.strip_prefix("count=") {
            if !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit()) {
                count = v.parse().unwrap_or(0);
            }
        }
    }
    json!({"bytes": bytes, "count": count, "sample": sample})
}

/// Entrada de um item, igual ao dicionário que cleanup_preview monta.
pub fn entrada(id: &str, titulo: &str, detalhe: &str, previa: &Value, erro: &str) -> Value {
    json!({
        "id": id,
        "title": titulo,
        "detail": detalhe,
        "bytes": previa["bytes"].as_i64().unwrap_or(0),
        "count": previa["count"].as_i64().unwrap_or(0),
        "sample": previa["sample"].clone(),
        "error": erro,
    })
}

/// Prévia do item docker a partir de host_servicos::uso_docker (igual ao Python).
pub fn previa_docker(uso: &Value) -> Value {
    json!({
        "bytes": uso["leftovers"]["size"].as_i64().unwrap_or(0) + uso["cache"].as_i64().unwrap_or(0),
        "count": uso["leftovers"]["count"].as_i64().unwrap_or(0),
        "sample": [],
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn previa_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_logs_limpeza_casos.json")).unwrap();
        for caso in f["limpeza"].as_array().unwrap() {
            // Reconstrói os itens como o chamador faz: script ou docker, erro por item.
            let mut resultado = Vec::new();
            for (id, titulo, detalhe) in itens() {
                let dado = &caso["itens"][id];
                let (previa, erro) = if let Some(erro) = dado["erro"].as_str() {
                    (json!({"bytes": 0, "count": 0, "sample": []}), erro.to_string())
                } else if id == "docker" {
                    (previa_docker(&dado["uso"]), String::new())
                } else {
                    (analisa_previa(dado["saida"].as_str().unwrap()), String::new())
                };
                resultado.push(entrada(id, &titulo, &detalhe, &previa, &erro));
            }
            assert_eq!(Value::Array(resultado), caso["resultado"], "caso: {}", caso["nome"]);
        }
    }

    #[test]
    fn scripts_iguais_aos_do_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/host_logs_limpeza_casos.json")).unwrap();
        for (item, script) in f["scripts"].as_object().unwrap() {
            assert_eq!(script_previa(item).as_deref(), script.as_str(), "item {item}");
        }
        assert!(script_previa("docker").is_none());
    }
}
