//! Coleta ao vivo dos dados do app, em partes. Primeira parte: contêineres pelo Docker, no formato da API
//! (chaves como "Names", "Labels", "Mounts"), que é o que app_folders lê.

use bollard::container::ListContainersOptions;
use bollard::Docker;
use serde_json::Value;

/// Lista todos os contêineres, como o Python (`containers.list(all=True)`), e devolve cada um como JSON da API.
pub async fn contineres(docker: &Docker) -> Result<Vec<Value>, String> {
    let lista = docker
        .list_containers(Some(ListContainersOptions::<String> { all: true, ..Default::default() }))
        .await
        .map_err(|e| e.to_string())?;
    lista
        .iter()
        .map(|c| serde_json::to_value(c).map_err(|e| e.to_string()))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn contineres_mantem_as_chaves_da_api() {
        // Mesmo formato que o Docker devolve em /containers/json.
        let bruto = json!({
            "Id": "abc",
            "Names": ["/blog-web-1"],
            "Image": "nginx:1",
            "State": "running",
            "Labels": {"com.docker.compose.project": "blog", "com.docker.compose.service": "web"},
            "Mounts": [{"Type": "bind", "Source": "/srv/dados", "Destination": "/data", "RW": true}],
            "HostConfig": {"NetworkMode": "bridge"}
        });
        let resumo: bollard::models::ContainerSummary = serde_json::from_value(bruto).unwrap();
        let de_volta = serde_json::to_value(&resumo).unwrap();
        assert_eq!(de_volta["Names"][0], "/blog-web-1");
        assert_eq!(de_volta["Labels"]["com.docker.compose.project"], "blog");
        assert_eq!(de_volta["Mounts"][0]["Type"], "bind");
        assert_eq!(de_volta["Mounts"][0]["Source"], "/srv/dados");
        assert_eq!(de_volta["State"], "running");
    }
}
