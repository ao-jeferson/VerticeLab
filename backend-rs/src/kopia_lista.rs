//! Lista de snapshots do Kopia, igual a app/kopia.py::Repository.snapshots e _entry/_reason.
//! Só interpreta a saída do CLI (`snapshot list --all --json`). Quem roda o CLI no auxiliar é o chamador.

use serde_json::{json, Value};

/// Args do `kopia snapshot list`, na mesma ordem do Python.
pub fn argumentos(app: &str) -> Vec<String> {
    let mut args = vec!["snapshot".to_string(), "list".to_string(), "--all".to_string(), "--json".to_string()];
    if !app.is_empty() {
        args.push(format!("--tags=app:{app}"));
    }
    args
}

/// Motivo curto de uma falha, com os casos comuns explicados. Mesmo texto de kopia.py::_reason.
pub fn motivo(texto: &str) -> String {
    let baixo = texto.to_lowercase();
    if baixo.contains("no space left on device") {
        return "o disco de destino ficou sem espaço".to_string();
    }
    if baixo.contains("invalid repository password") || baixo.contains("invalid password") {
        return "a chave de recuperação não abre este repositório".to_string();
    }
    if baixo.contains("not initialized") || baixo.contains("cannot access storage path") {
        return "não há backups no destino. Se ele fica em outro disco, confira se o disco está montado".to_string();
    }
    if baixo.contains("bind source path does not exist") {
        return "a pasta de destino não existe no servidor. Se ela fica em outro disco, confira se o disco está montado".to_string();
    }
    let limpo = sem_cores(texto);
    let linhas: Vec<&str> = limpo.lines().map(str::trim).filter(|l| !l.is_empty()).collect();
    let erros: Vec<&str> = linhas
        .iter()
        .copied()
        .filter(|l| {
            let b = l.to_lowercase();
            b.contains("error") || b.contains("unable") || b.contains("failed") || b.contains("denied")
        })
        .collect();
    let escolhida = erros.last().or(linhas.last()).copied().unwrap_or("o Kopia não informou o motivo");
    let cortada: Vec<char> = escolhida.chars().collect();
    let inicio = cortada.len().saturating_sub(300);
    cortada[inicio..].iter().collect()
}

/// Tira as sequências de cor ESC[...m, como o re.sub do Python.
fn sem_cores(texto: &str) -> String {
    let mut saida = String::new();
    let mut resto = texto;
    while let Some(i) = resto.find('\u{1b}') {
        saida.push_str(&resto[..i]);
        let depois = &resto[i + 1..];
        if let Some(rel) = depois.strip_prefix('[') {
            if let Some(fim) = rel.find(|c: char| !(c.is_ascii_digit() || c == ';')) {
                if rel[fim..].starts_with('m') {
                    resto = &rel[fim + 1..];
                    continue;
                }
            }
        }
        resto = depois;
    }
    saida.push_str(resto);
    saida
}

/// Valor "verdadeiro" como no Python: nulo, falso, zero e texto vazio são falsos; o resto é verdadeiro.
fn verdadeiro(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Number(n)) => n.as_f64().map_or(false, |f| f != 0.0),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

/// Uma entrada da lista, no formato de kopia.py::_entry.
fn entrada(bruto: &Value) -> Value {
    let raiz = bruto.get("rootEntry").cloned().unwrap_or_else(|| json!({}));
    let info: Value = bruto
        .get("description")
        .and_then(Value::as_str)
        .and_then(|d| serde_json::from_str(d).ok())
        .filter(Value::is_object)
        .unwrap_or_else(|| json!({}));
    let tags: serde_json::Map<String, Value> = bruto
        .get("tags")
        .and_then(Value::as_object)
        .map(|t| t.iter().map(|(k, v)| (k.strip_prefix("tag:").unwrap_or(k).to_string(), v.clone())).collect())
        .unwrap_or_default();
    let resumo = raiz.get("summ").cloned().unwrap_or_else(|| json!({}));
    json!({
        "id": bruto.get("id").cloned().unwrap_or(Value::Null),
        "root": raiz.get("obj").and_then(Value::as_str).unwrap_or(""),
        "at": bruto.get("startTime").and_then(Value::as_str).unwrap_or(""),
        "size": resumo.get("size").cloned().unwrap_or_else(|| json!(0)),
        "files": resumo.get("files").cloned().unwrap_or_else(|| json!(0)),
        "tags": tags,
        "info": info,
    })
}

/// Interpreta a saída do CLI: código, stdout e stderr. Vazio conta como lista vazia; snapshot incompleto fica de fora;
/// a lista sai do mais novo para o mais antigo. Erro de código diferente de zero vira o motivo curto.
pub fn interpreta(codigo: i64, stdout: &str, stderr: &str) -> Result<Vec<Value>, String> {
    if codigo != 0 {
        let texto = if stderr.is_empty() { stdout } else { stderr };
        return Err(motivo(texto));
    }
    let texto = if stdout.trim().is_empty() { "[]" } else { stdout };
    let bruto: Value = serde_json::from_str(texto).map_err(|e| format!("saída ilegível: {e}"))?;
    let lista = bruto.as_array().cloned().unwrap_or_default();
    let mut achados: Vec<Value> = lista
        .iter()
        .filter(|s| !verdadeiro(s.get("incomplete")))
        .map(entrada)
        .collect();
    achados.sort_by(|a, b| {
        let at_a = a["at"].as_str().unwrap_or("");
        let at_b = b["at"].as_str().unwrap_or("");
        at_b.cmp(at_a)
    });
    Ok(achados)
}

#[cfg(test)]
mod tests {
    use super::*;

    const LISTA_CHEIA: &str = r#"[
      {"id":"k1","startTime":"2026-12-29T03:00:00Z","rootEntry":{"obj":"o1","summ":{"size":100,"files":3}},
       "tags":{"tag:app":"blog","tag:etapa":"final"},"description":"{\"versao\":\"1\"}"},
      {"id":"k2","startTime":"2026-12-30T03:00:00Z","rootEntry":{"obj":"o2","summ":{"size":200,"files":5}},
       "tags":{"tag:app":"blog"},"description":"não é json"},
      {"id":"k3","startTime":"2026-12-31T03:00:00Z","incomplete":"falhou","rootEntry":{"obj":"o3"},"tags":{}}
    ]"#;

    #[test]
    fn lista_cheia_sai_do_mais_novo_e_deixa_incompleto_de_fora() {
        let lista = interpreta(0, LISTA_CHEIA, "").unwrap();
        let ids: Vec<&str> = lista.iter().map(|s| s["id"].as_str().unwrap()).collect();
        assert_eq!(ids, vec!["k2", "k1"]);
        assert_eq!(lista[0]["size"], 200);
        assert_eq!(lista[0]["info"], json!({}));
        assert_eq!(lista[1]["info"], json!({"versao": "1"}));
        assert_eq!(lista[1]["tags"]["app"], "blog");
        assert_eq!(lista[1]["tags"]["etapa"], "final");
    }

    #[test]
    fn saida_vazia_ou_lista_vazia_sai_vazia() {
        assert!(interpreta(0, "", "").unwrap().is_empty());
        assert!(interpreta(0, "[]\n", "").unwrap().is_empty());
    }

    #[test]
    fn erro_do_cli_vira_motivo_curto() {
        let erro = interpreta(1, "", "ERROR: repository not initialized").unwrap_err();
        assert_eq!(erro, "não há backups no destino. Se ele fica em outro disco, confira se o disco está montado");
        let senha = interpreta(1, "", "\u{1b}[31mERROR\u{1b}[0m invalid repository password").unwrap_err();
        assert_eq!(senha, "a chave de recuperação não abre este repositório");
        let outro = interpreta(2, "", "linha comum\nunable to open the config file").unwrap_err();
        assert_eq!(outro, "unable to open the config file");
    }

    #[test]
    fn argumentos_filtram_pelo_app_quando_informado() {
        assert_eq!(argumentos("blog").last().unwrap(), "--tags=app:blog");
        assert_eq!(argumentos("").len(), 4);
    }
}
