//! Estado dos backups por app (`app-backups.json`), igual a app/app_backup.py::_load e às leituras
//! que a tela de detalhe usa. Só lê: quem grava continua sendo o Python.

use serde_json::{json, Map, Value};
use std::path::{Path, PathBuf};

/// Mesmo padrão de app/kopia.py::DEFAULT_LOCATION.
pub const DEFAULT_LOCATION: &str = "/srv/backups";
/// Mesmo padrão de app/app_backup.py::_load para as configurações.
pub const MEDIA_SUBDIR: &str = "midia";

/// Caminho do arquivo: VERTICELAB_DATA_DIR (padrão /var/lib/verticelab) + app-backups.json.
pub fn caminho_padrao() -> PathBuf {
    let dir = std::env::var("VERTICELAB_DATA_DIR").unwrap_or_else(|_| "/var/lib/verticelab".to_string());
    Path::new(&dir).join("app-backups.json")
}

/// Lê o arquivo. Sem arquivo, estado vazio. JSON inválido ou erro de leitura é erro, como no Python.
pub fn carrega(caminho: &Path) -> Result<Value, String> {
    match std::fs::read_to_string(caminho) {
        Ok(texto) => carrega_texto(Some(&texto)),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => carrega_texto(None),
        Err(e) => Err(e.to_string()),
    }
}

/// Mesmo que `_load`: completa as configurações e as chaves de nível de topo.
pub fn carrega_texto(texto: Option<&str>) -> Result<Value, String> {
    let mut estado: Value = match texto {
        None => json!({}),
        Some(t) => serde_json::from_str(t).map_err(|e| e.to_string())?,
    };
    let obj = estado.as_object_mut().ok_or("estado não é um objeto")?;
    let ajustes = obj.entry("settings").or_insert_with(|| json!({}));
    let ajustes = ajustes.as_object_mut().ok_or("settings não é um objeto")?;
    for (chave, padrao) in [
        ("hour", json!(3)),
        ("timezone", json!("America/Sao_Paulo")),
        ("location", json!(DEFAULT_LOCATION)),
        ("mirror", json!("")),
        ("password", json!("")),
    ] {
        ajustes.entry(chave).or_insert(padrao);
    }
    obj.entry("apps").or_insert_with(|| json!({}));
    obj.entry("journal").or_insert(Value::Null);
    obj.entry("job").or_insert(Value::Null);
    obj.entry("queue").or_insert_with(|| json!([]));
    Ok(estado)
}

/// Configurações sem a senha, com `ready` (há repositório). Igual a `overview()["settings"]`.
pub fn configuracoes_publicas(estado: &Value) -> Value {
    let mut out: Map<String, Value> = estado["settings"]
        .as_object()
        .map(|o| o.iter().filter(|(k, _)| k.as_str() != "password").map(|(k, v)| (k.clone(), v.clone())).collect())
        .unwrap_or_default();
    let pronto = estado["settings"]["password"].as_str().map_or(false, |s| !s.is_empty());
    out.insert("ready".to_string(), json!(pronto));
    Value::Object(out)
}

fn entrada(estado: &Value, app: &str) -> Value {
    estado["apps"].get(app).cloned().unwrap_or_else(|| json!({}))
}

/// Visão do app na lista: frequência (padrão "off"), último backup e se deu certo.
pub fn visao_do_app(estado: &Value, app: &str) -> Value {
    let e = entrada(estado, app);
    json!({
        "frequency": e.get("frequency").cloned().unwrap_or_else(|| json!("off")),
        "last": e.get("last").cloned().unwrap_or(Value::Null),
        "last_ok": e.get("last_ok").cloned().unwrap_or(Value::Null),
    })
}

/// Pastas escolhidas pela pessoa para o app (caminho -> incluir). Vazio se nunca escolheu.
pub fn pastas_escolhidas(estado: &Value, app: &str) -> Map<String, Value> {
    entrada(estado, app).get("folders").and_then(Value::as_object).cloned().unwrap_or_default()
}

/// Chaves das pastas que vão para o repositório de mídia próprio do app.
pub fn chaves_de_midia(estado: &Value, app: &str) -> Vec<String> {
    entrada(estado, app)
        .get("media")
        .and_then(Value::as_array)
        .map(|v| v.iter().filter_map(|x| x.as_str().map(str::to_string)).collect())
        .unwrap_or_default()
}

/// Se a mídia do app vai ao destino externo. Padrão: vai.
pub fn levar_externo(estado: &Value, app: &str) -> bool {
    entrada(estado, app).get("externo").and_then(Value::as_bool).unwrap_or(true)
}

/// Apps com repositório de mídia criado (com senha), e a pasta de cada um, em ordem de nome.
pub fn apps_com_midia(estado: &Value) -> Vec<(String, String)> {
    let localizacao = estado["settings"]["location"].as_str().unwrap_or(DEFAULT_LOCATION).to_string();
    let mut apps: Vec<(String, String)> = estado["media"]
        .as_object()
        .map(|m| {
            m.iter()
                .filter(|(_, v)| v.get("password").and_then(Value::as_str).map_or(false, |s| !s.is_empty()))
                .map(|(app, _)| (app.clone(), format!("{localizacao}/{MEDIA_SUBDIR}/{app}")))
                .collect()
        })
        .unwrap_or_default();
    apps.sort();
    apps
}

/// Status da fila de backup/restore: job em andamento e fila de espera.
/// Compatível com Python: queue é lista de nomes de apps (strings), não objetos.
pub fn status(estado: &Value) -> Value {
    let queue = estado
        .get("queue")
        .and_then(|q| q.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|item| item.get("app").and_then(|a| a.as_str()).map(|s| json!(s)))
                .collect::<Vec<_>>()
        })
        .unwrap_or_default();

    json!({
        "job": estado.get("job").cloned().unwrap_or(Value::Null),
        "queue": queue,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sem_arquivo_completa_os_padroes() {
        let e = carrega_texto(None).unwrap();
        assert_eq!(e["settings"]["hour"], 3);
        assert_eq!(e["settings"]["timezone"], "America/Sao_Paulo");
        assert_eq!(e["settings"]["location"], "/srv/backups");
        assert_eq!(e["settings"]["password"], "");
        assert_eq!(e["apps"], json!({}));
        assert_eq!(e["journal"], Value::Null);
    }

    #[test]
    fn json_invalido_e_erro() {
        assert!(carrega_texto(Some("{nao é json")).is_err());
    }

    #[test]
    fn configuracoes_publicas_escondem_a_senha_e_dizem_se_esta_pronto() {
        let e = carrega_texto(Some(r#"{"settings":{"password":"segredo","location":"/mnt/x"}}"#)).unwrap();
        let pub_ = configuracoes_publicas(&e);
        assert!(pub_.get("password").is_none());
        assert_eq!(pub_["ready"], true);
        assert_eq!(pub_["location"], "/mnt/x");
        let vazio = carrega_texto(None).unwrap();
        assert_eq!(configuracoes_publicas(&vazio)["ready"], false);
    }

    #[test]
    fn visao_usa_padroes_quando_app_nao_existe() {
        let e = carrega_texto(None).unwrap();
        let v = visao_do_app(&e, "blog");
        assert_eq!(v["frequency"], "off");
        assert_eq!(v["last"], Value::Null);
        assert_eq!(v["last_ok"], Value::Null);
    }

    #[test]
    fn externo_padrao_e_verdadeiro_e_midia_precisa_de_senha() {
        let e = carrega_texto(Some(
            r#"{"settings":{"location":"/srv/bk"},
                "apps":{"blog":{"externo":false,"media":["abc"]}},
                "media":{"blog":{"password":"x"},"loja":{"password":""}}}"#,
        ))
        .unwrap();
        assert!(!levar_externo(&e, "blog"));
        assert!(levar_externo(&e, "outro"));
        assert_eq!(chaves_de_midia(&e, "blog"), vec!["abc".to_string()]);
        assert_eq!(apps_com_midia(&e), vec![("blog".to_string(), "/srv/bk/midia/blog".to_string())]);
    }

    #[test]
    fn status_le_job_e_fila_padrao() {
        let e = carrega_texto(None).unwrap();
        let s = status(&e);
        assert_eq!(s["job"], Value::Null);
        assert_eq!(s["queue"], json!([]));
    }

    #[test]
    fn status_le_job_e_fila_do_arquivo() {
        let e = carrega_texto(Some(
            r#"{"job":{"app":"blog","kind":"backup","phase":"na fila","since":1.5,"percent":null},
                "queue":[{"app":"loja","kind":"restore","since":2.5}]}"#,
        ))
        .unwrap();
        let s = status(&e);
        assert_eq!(s["job"]["app"], "blog");
        assert_eq!(s["job"]["percent"], Value::Null);
        assert_eq!(s["queue"][0], json!("loja"));
    }
}
