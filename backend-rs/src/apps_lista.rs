//! GET /api/apps, igual a app/main.py::list_apps. As pastas de stack vêm do host por um auxiliar
//! só leitura (como _build_host_stacks); os containers vêm de containers_view, como _build_containers.

use serde_json::{json, Value};

use crate::{auxiliar_host, containers_view, host_restos_leitura};

const STACKS: &str = "/srv/stacks/stacks";
const SCRIPT_PASTAS: &str = r#"for d in "$1"/*/; do [ -f "$d/compose.yaml" ] && basename "$d"; done; exit 0"#;

/// Mesmo que APP_ID_RE do Python (fullmatch): [a-z0-9][a-z0-9._-]{0,80}
fn id_de_app_valido(nome: &str) -> bool {
    let b = nome.as_bytes();
    !b.is_empty()
        && b.len() <= 81
        && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
        && nome.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, b'.' | b'_' | b'-'))
}

/// Configuração do auxiliar: lê só as pastas de /srv/stacks/stacks, sem rede e com a raiz só para leitura.
pub fn configura_pastas() -> Value {
    let mut cfg = host_restos_leitura::configura_du();
    cfg["command"] = json!(["-c", SCRIPT_PASTAS, "sh", STACKS]);
    cfg
}

/// Nomes de pasta com compose.yaml, na ordem da saída, só os que são id de app.
pub fn nomes_do_host(saida: &str) -> Vec<String> {
    saida.split_whitespace().filter(|n| id_de_app_valido(n)).map(String::from).collect()
}

/// Resposta de /api/apps. Sem Docker: lista vazia, como o Python (containers e pastas dependem dele).
pub async fn lista(docker: Option<&bollard::Docker>, catalogo: &crate::catalog::Catalog, lan_ip: &str) -> Value {
    let Some(docker) = docker else { return json!({"apps": []}) };
    let containers = containers_view::lista_ao_vivo(docker, catalogo, lan_ip).await.unwrap_or_default();
    let pastas = match auxiliar_host::imagem_do_painel(docker).await {
        Ok(imagem) => match auxiliar_host::roda(docker, &imagem, &configura_pastas(), std::time::Duration::from_secs(60)).await {
            Ok(saida) => nomes_do_host(&saida.stdout),
            Err(_) => Vec::new(),
        },
        Err(_) => Vec::new(),
    };
    json!({"apps": containers_view::lista_apps(&containers, &pastas)})
}

#[cfg(test)]
mod testes {
    use super::*;

    // Casos gerados com app/app_removal.APP_ID_RE sobre a saída do script de pastas.
    #[test]
    fn nomes_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/apps_lista_casos.json")).unwrap();
        for caso in f["casos"].as_array().unwrap() {
            let obtido = json!(nomes_do_host(caso["saida"].as_str().unwrap()));
            assert_eq!(obtido, caso["resultado"], "{}", caso["titulo"]);
        }
    }
}
