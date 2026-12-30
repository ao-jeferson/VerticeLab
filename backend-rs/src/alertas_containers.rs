//! O que o alerta de app usa de cada container, igual a _build_containers em app/main.py e a app_control.py.
//! Lê o mesmo tests/fixtures/containers_alertas_casos.json que tests/test_containers_alertas_parity.py.
#![allow(dead_code)]

use bollard::{container::ListContainersOptions, Docker};
use serde_json::{json, Value};

/// Rótulo que marca os containers do próprio painel: ficam de fora dos alertas de app.
pub const HELPER_LABEL: &str = "verticelab.helper";
const PROJECT_LABEL: &str = "com.docker.compose.project";

/// healthy, unhealthy ou starting. None sem verificação de saúde ou fora do ar.
pub fn health(attrs: &Value) -> Value {
    let estado = &attrs["State"];
    if estado["Status"].as_str() != Some("running") {
        return Value::Null;
    }
    estado["Health"]["Status"].as_str().map(|s| json!(s)).unwrap_or(Value::Null)
}

/// Tarefa de uma vez só: terminou com sucesso e não tem reinício automático.
pub fn finished(attrs: &Value, status: &str) -> bool {
    let policy = attrs["HostConfig"]["RestartPolicy"]["Name"].as_str();
    let exit_code = attrs["State"]["ExitCode"].as_i64();
    status == "exited" && exit_code == Some(0) && !matches!(policy, Some("always") | Some("unless-stopped"))
}

/// Visão do alerta de um container, ou None quando é do painel.
pub fn visao(attrs: &Value, name: &str, labels: &Value) -> Option<Value> {
    let labels = labels.as_object();
    if labels.map_or(false, |l| l.contains_key(HELPER_LABEL)) {
        return None;
    }
    let status = attrs["State"]["Status"].as_str().unwrap_or("").to_string();
    let project = labels
        .and_then(|l| l.get(PROJECT_LABEL))
        .and_then(|v| v.as_str())
        .unwrap_or("avulso");
    Some(json!({
        "name": name,
        "status": status,
        "project": project,
        "health": health(attrs),
        "finished": finished(attrs, &status),
    }))
}

/// Lista os containers e inspeciona cada um (saúde e código de saída vêm só do inspect).
pub async fn coleta(docker: &Docker) -> Result<Vec<Value>, String> {
    let lista = docker
        .list_containers(Some(ListContainersOptions::<String> { all: true, ..Default::default() }))
        .await
        .map_err(|e| e.to_string())?;
    let mut out = Vec::new();
    for c in lista {
        let id = c.id.unwrap_or_default();
        let inspect = docker
            .inspect_container(&id, None)
            .await
            .map_err(|e| e.to_string())?;
        let attrs = serde_json::to_value(&inspect).map_err(|e| e.to_string())?;
        let name = inspect.name.unwrap_or_default().trim_start_matches('/').to_string();
        let labels = attrs["Config"]["Labels"].clone();
        if let Some(v) = visao(&attrs, &name, &labels) {
            out.push(v);
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::alertas::app_conditions;

    #[test]
    fn visao_e_condicoes_batem_com_o_fixture_do_python() {
        let casos: Vec<Value> =
            serde_json::from_str(include_str!("../../tests/fixtures/containers_alertas_casos.json")).unwrap();
        for caso in casos {
            let nome = caso["nome"].as_str().unwrap();
            let mut visoes = Vec::new();
            for c in caso["containers"].as_array().unwrap() {
                let name = c["name"].as_str().unwrap();
                if let Some(v) = visao(&c["attrs"], name, &c["labels"]) {
                    visoes.push(v);
                }
            }
            assert_eq!(Value::Array(visoes.clone()), caso["visao"], "{nome}: visão");
            assert_eq!(
                Value::Array(app_conditions(&visoes)),
                caso["condicoes"],
                "{nome}: condições"
            );
        }
    }
}

#[cfg(test)]
mod ao_vivo_tests {
    //! Precisa de um daemon Docker: roda no job de CI com `--ignored`. Escreve as condições em COMPARA_CONTAINERS
    //! para o job comparar com o que o Python imprime no mesmo Docker (tests/comparar_containers_ao_vivo.py).
    use super::*;
    use crate::alertas::app_conditions;

    #[tokio::test]
    #[ignore]
    async fn condicoes_de_containers_ao_vivo() {
        let docker = Docker::connect_with_defaults().unwrap();
        let visoes = coleta(&docker).await.unwrap();
        let condicoes = Value::Array(app_conditions(&visoes));
        if let Ok(caminho) = std::env::var("COMPARA_CONTAINERS") {
            std::fs::write(caminho, condicoes.to_string()).unwrap();
        }
    }
}
