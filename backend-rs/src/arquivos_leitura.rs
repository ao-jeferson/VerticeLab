//! Leitura de Arquivos do servidor pelo auxiliar, em Rust. Espelha app/host_files.py:
//! list_dir (listagem), _open (pasta montada e partes) e _check (erros do agente).
//! Ainda sem rota ligada: o item 2 libera GET /api/files* só com paridade provada.

#![allow(dead_code)]

use crate::{auxiliar_host, files_rules};
use bollard::Docker;
use serde_json::{json, Value};
use std::time::Duration;

/// Pasta de primeiro nível do caminho, como `path.parts[1]` no Python. Ex.: /srv/stacks/app -> /srv.
pub fn pasta_montada(alvo: &str) -> Option<String> {
    alvo.split('/').nth(1).filter(|p| !p.is_empty()).map(|p| format!("/{p}"))
}

/// Partes depois da pasta montada (o primeiro componente), como `path.parts[2:]` com a raiz contada. Ex.: /srv/stacks/app -> ["stacks", "app"].
pub fn partes_do_caminho(alvo: &str) -> Vec<String> {
    alvo.split('/').filter(|p| !p.is_empty()).skip(1).map(String::from).collect()
}

/// Converte a resposta de `list` do agente no que o painel recebe. Erro do agente vira Err com o código.
/// Igual a host_files.list_dir: marca protegidos e ordena pastas primeiro, depois nome sem diferenciar maiúsculas.
pub fn monta_listagem(cabecalho: &Value, alvo: &str, extra_dirs: &[String]) -> Result<Value, String> {
    if let Some(erro) = cabecalho.get("error").and_then(Value::as_str) {
        return Err(erro.to_string());
    }
    let mut entradas: Vec<Value> = cabecalho["entries"]
        .as_array()
        .ok_or_else(|| "resposta sem entradas".to_string())?
        .iter()
        .map(|e| {
            let nome = e["name"].as_str().unwrap_or("").to_string();
            let caminho = format!("{}/{}", alvo.trim_end_matches('/'), nome);
            let protegido = files_rules::is_protected(&caminho, extra_dirs);
            let mut item = e.clone();
            item["protected"] = json!(protegido);
            item
        })
        .collect();
    entradas.sort_by(|a, b| {
        let pasta = |v: &Value| v["kind"].as_str() != Some("dir");
        let nome = |v: &Value| v["name"].as_str().unwrap_or("").to_lowercase();
        pasta(a).cmp(&pasta(b)).then_with(|| nome(a).cmp(&nome(b)))
    });
    Ok(json!({
        "path": alvo,
        "entries": entradas,
        "truncated": cabecalho["truncated"].as_bool().unwrap_or(false),
    }))
}

/// Lista uma pasta já conferida pelas regras (files_rules::allowed). Sem rota ainda.
pub async fn lista(docker: &Docker, imagem: &str, alvo: &str, extra_dirs: &[String]) -> Result<Value, String> {
    let montagem = pasta_montada(alvo).ok_or_else(|| "caminho sem pasta de primeiro nível".to_string())?;
    let pedido = json!({ "op": "list", "parts": partes_do_caminho(alvo) });
    let (cabecalho, _corpo) =
        auxiliar_host::troca_leitura(docker, imagem, &montagem, &pedido, Duration::from_secs(30)).await?;
    monta_listagem(&cabecalho, alvo, extra_dirs)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pasta_montada_e_partes() {
        assert_eq!(pasta_montada("/srv/stacks/app").as_deref(), Some("/srv"));
        assert_eq!(partes_do_caminho("/srv/stacks/app"), vec!["stacks", "app"]);
        assert_eq!(partes_do_caminho("/srv").len(), 0);
        assert_eq!(pasta_montada("/"), None);
    }

    #[test]
    fn listagem_ordena_pastas_primeiro_e_marca_protegidos() {
        let cab = json!({
            "entries": [
                {"name": "zeta.yml", "kind": "file", "size": 1, "mtime": 1},
                {"name": "Beta", "kind": "dir", "size": 0, "mtime": 1},
                {"name": ".env", "kind": "file", "size": 3, "mtime": 1},
                {"name": "alfa", "kind": "dir", "size": 0, "mtime": 1}
            ],
            "truncated": false
        });
        let out = monta_listagem(&cab, "/srv/stacks", &[]).unwrap();
        let nomes: Vec<&str> = out["entries"].as_array().unwrap().iter().map(|e| e["name"].as_str().unwrap()).collect();
        assert_eq!(nomes, vec!["alfa", "Beta", ".env", "zeta.yml"]);
        assert_eq!(out["entries"][2]["protected"], true);
        assert_eq!(out["entries"][0]["protected"], false);
        assert_eq!(out["truncated"], false);
    }

    #[test]
    fn erro_do_agente_vira_codigo() {
        let err = monta_listagem(&json!({"error": "link"}), "/srv/stacks", &[]).unwrap_err();
        assert_eq!(err, "link");
    }

    #[test]
    fn lista_truncada_e_repassada() {
        let cab = json!({"entries": [], "truncated": true});
        assert_eq!(monta_listagem(&cab, "/srv/stacks", &[]).unwrap()["truncated"], true);
    }
}

#[cfg(test)]
mod docker_tests {
    //! Precisam de um daemon Docker e da imagem do painel (container verticelab-ui). Rodam no CI com `--ignored`.
    use super::*;

    fn pasta_de_teste() -> std::path::PathBuf {
        let base = std::env::temp_dir().join(format!("verticelab-arquivos-{:016x}", rand::random::<u64>()));
        std::fs::create_dir_all(base.join("app")).unwrap();
        std::fs::write(base.join("app/compose.yml"), "services: {}\n").unwrap();
        std::fs::write(base.join("app/.env"), "SEGREDO=1\n").unwrap();
        std::os::unix::fs::symlink("/etc", base.join("app/fora")).unwrap();
        base
    }

    #[tokio::test]
    #[ignore]
    async fn listagem_real_marca_protegido_e_recusa_link() {
        let docker = Docker::connect_with_defaults().unwrap();
        let imagem = auxiliar_host::imagem_do_painel(&docker).await.unwrap();
        let base = pasta_de_teste();
        let montagem = base.to_string_lossy().to_string();
        let pedido = json!({ "op": "list", "parts": ["app"] });
        let (cab, _) = auxiliar_host::troca_leitura(&docker, &imagem, &montagem, &pedido, Duration::from_secs(60))
            .await
            .unwrap();
        let out = monta_listagem(&cab, "/srv/app", &[]).unwrap();
        let achados: Vec<(String, bool)> = out["entries"]
            .as_array()
            .unwrap()
            .iter()
            .map(|e| (e["name"].as_str().unwrap().to_string(), e["protected"].as_bool().unwrap()))
            .collect();
        assert!(achados.contains(&(".env".to_string(), true)));
        assert!(achados.contains(&("compose.yml".to_string(), false)));
        // Link não é seguido: o agente lista o link como entrada, nunca abre o destino.
        let link = out["entries"].as_array().unwrap().iter().find(|e| e["name"] == "fora").unwrap();
        assert_eq!(link["kind"], "link");
        let _ = std::fs::remove_dir_all(&base);
    }
}
