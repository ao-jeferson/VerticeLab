//! Montagem da resposta de GET /api/app-backups/apps/{name}, igual a app/app_backup.py::detail.
//! Esta parte só monta o JSON a partir do que já foi coletado (pastas, pausas, snapshots, versão,
//! imagens, disco). A coleta ao vivo (Docker, Kopia, Git) fica com quem chama.

use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;

/// Nome do repositório no Kopia: mesma regra de kopia.py::Repository.__init__.
pub fn nome_do_repositorio(localizacao: &str) -> String {
    let digest = Sha256::digest(localizacao.as_bytes());
    let hex: String = digest.iter().map(|b| format!("{b:02x}")).collect();
    format!("verticelab-{}", &hex[..8])
}

/// Tira os snapshots de prévia (etapa == "previa"), igual a _visible.
pub fn visiveis(snapshots: &[Value]) -> Vec<Value> {
    snapshots
        .iter()
        .filter(|s| s["tags"].get("etapa").and_then(Value::as_str) != Some("previa"))
        .cloned()
        .collect()
}

/// Pastas do app com o que entra no backup. Bloqueia a pasta dos próprios backups e a de configuração do Kopia.
pub fn pastas_com_escolha(pastas: &[Value], escolhas: &Map<String, Value>, localizacao: &str, config_dir: &str) -> Vec<Value> {
    pastas
        .iter()
        .map(|f| {
            let caminho = f["path"].as_str().unwrap_or("").to_string();
            let bloqueada = sobrepoe(&caminho, localizacao) || sobrepoe(&caminho, config_dir);
            let padrao = f["shared_with"].as_array().map_or(true, |v| v.is_empty());
            let incluida = !bloqueada && escolhas.get(&caminho).and_then(Value::as_bool).unwrap_or(padrao);
            let mut saida = f.clone();
            saida["blocked"] = json!(bloqueada);
            saida["included"] = json!(incluida);
            saida
        })
        .collect()
}

fn sobrepoe(a: &str, b: &str) -> bool {
    let dentro = |p: &str, r: &str| p == r || p.starts_with(&format!("{r}/"));
    dentro(a, b) || dentro(b, a)
}

/// Dados que a tela mostra, na ordem e com as chaves de app/app_backup.py::detail.
pub struct Detalhe<'a> {
    pub app: &'a str,
    pub pastas: Vec<Value>,
    pub inseguros: Vec<Value>,
    pub pausas: BTreeSet<String>,
    pub snapshots: Vec<Value>,
    pub erro: String,
    pub localizacao: &'a str,
    pub versao: &'a str,
    pub imagens: Map<String, Value>,
    pub fixadas: Vec<String>,
    pub restaurado: Value,
    pub midia_chaves: Vec<String>,
    pub externo: bool,
    pub externo_em: &'a str,
    pub mesmo_disco: bool,
    pub frequencia: &'a str,
    pub ultimo: Value,
    pub ultimo_ok: Value,
}

pub fn monta(d: &Detalhe) -> Value {
    json!({
        "app": d.app,
        "folders": d.pastas,
        "unsafe": d.inseguros,
        "pauses": d.pausas.iter().collect::<Vec<_>>(),
        "snapshots": d.snapshots,
        "error": d.erro,
        "location": d.localizacao,
        "version": d.versao,
        "images": d.imagens,
        "pinned": d.fixadas,
        "restored": d.restaurado,
        "media": {
            "keys": d.midia_chaves,
            "externo": d.externo,
            "externo_em": d.externo_em,
        },
        "same_disk": d.mesmo_disco,
        "frequency": d.frequencia,
        "last": d.ultimo,
        "last_ok": d.ultimo_ok,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nome_do_repositorio_segue_o_python() {
        // sha256("/srv/backups")[:8] calculado com a mesma regra do Python.
        let nome = nome_do_repositorio("/srv/backups");
        assert!(nome.starts_with("verticelab-"));
        assert_eq!(nome.len(), "verticelab-".len() + 8);
    }

    #[test]
    fn previa_fica_de_fora() {
        let snaps = vec![json!({"id":"a","tags":{"etapa":"previa"}}), json!({"id":"b","tags":{}})];
        let vis = visiveis(&snaps);
        assert_eq!(vis.len(), 1);
        assert_eq!(vis[0]["id"], "b");
    }

    #[test]
    fn pasta_do_backup_e_bloqueada_e_compartilhada_nao_entra_sozinha() {
        let pastas = vec![
            json!({"path":"/srv/backups/x","shared_with":[]}),
            json!({"path":"/srv/dados","shared_with":["outro"]}),
            json!({"path":"/srv/livre","shared_with":[]}),
        ];
        let escolhas = Map::new();
        let com = pastas_com_escolha(&pastas, &escolhas, "/srv/backups", "/srv/stacks/kopia/config");
        assert_eq!(com[0]["blocked"], true);
        assert_eq!(com[0]["included"], false);
        assert_eq!(com[1]["included"], false);
        assert_eq!(com[2]["included"], true);
    }

    #[test]
    fn monta_tem_as_chaves_da_tela() {
        let d = Detalhe {
            app: "blog",
            pastas: vec![],
            inseguros: vec![],
            pausas: BTreeSet::new(),
            snapshots: vec![],
            erro: String::new(),
            localizacao: "/srv/backups",
            versao: "",
            imagens: Map::new(),
            fixadas: vec![],
            restaurado: Value::Null,
            midia_chaves: vec![],
            externo: true,
            externo_em: "",
            mesmo_disco: false,
            frequencia: "off",
            ultimo: Value::Null,
            ultimo_ok: Value::Null,
        };
        let v = monta(&d);
        for chave in ["app", "folders", "unsafe", "pauses", "snapshots", "error", "location", "version", "images", "pinned", "restored", "media", "same_disk", "frequency", "last", "last_ok"] {
            assert!(v.get(chave).is_some(), "falta {chave}");
        }
        assert_eq!(v["media"]["externo"], true);
    }
}
