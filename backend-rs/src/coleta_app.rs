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

/// Coleta 2: arquivos fora de pasta do app (diff do contêiner + HEAD por caminho alterado), no formato do
/// Python. Como `unsafe_paths` é síncrono, o HEAD é feito antes para cada caminho alterado e guardado em mapa.
pub async fn inseguros(docker: &Docker, containers: &[Value], app: &str) -> Result<Vec<Value>, String> {
    use std::collections::{HashMap, HashSet};
    let mut mudancas: HashMap<String, Vec<Value>> = HashMap::new();
    let mut arquivos: HashSet<(String, String)> = HashSet::new();
    for c in containers.iter().filter(|c| crate::app_folders::app_of(c) == app) {
        let id = c.get("Id").and_then(Value::as_str).unwrap_or("").to_string();
        let lista = docker
            .container_changes(&id)
            .await
            .map_err(|e| e.to_string())?
            .unwrap_or_default();
        let vistas: Vec<Value> = lista
            .iter()
            .map(|m| serde_json::to_value(m).map_err(|e| e.to_string()))
            .collect::<Result<_, _>>()?;
        for m in &vistas {
            if let Some(caminho) = m.get("Path").and_then(Value::as_str) {
                if crate::dados_fora_do_volume::e_arquivo_no_container(&id, caminho).await {
                    arquivos.insert((id.clone(), caminho.to_string()));
                }
            }
        }
        mudancas.insert(id, vistas);
    }
    crate::dados_fora_do_volume::unsafe_paths(
        app,
        containers,
        |id| Ok(mudancas.get(id).cloned().unwrap_or_default()),
        |id, caminho| arquivos.contains(&(id.to_string(), caminho.to_string())),
    )
}

/// Coleta 3: snapshots do Kopia do app, pelo CLI no auxiliar. A senha vem de quem chama e só vai no ambiente.
pub async fn snapshots(docker: &Docker, senha: &str, localizacao: &str, app: &str) -> Result<Vec<Value>, String> {
    let nome = crate::detalhe_app::nome_do_repositorio(localizacao);
    let args = crate::kopia_lista::argumentos(app);
    let refs: Vec<&str> = args.iter().map(String::as_str).collect();
    let saida = crate::kopia_exec::roda_cli(docker, &nome, senha, localizacao, &refs, std::time::Duration::from_secs(60)).await?;
    crate::kopia_lista::interpreta(saida.codigo, &saida.stdout, &saida.stderr)
}

/// Coleta 4a: versão do app pelo clone do GitOps (o mesmo caminho que o R9 usa).
pub fn versao(app: &str) -> String {
    crate::versao_do_app::git_version(&crate::clone_apps::caminho(), app)
}

/// Coleta 4b: imagens em uso do app. `tem_descritor` vem do socket, porque o bollard 0.18 não expõe o campo.
pub async fn imagens(docker: &Docker, containers: &[Value], app: &str) -> Result<serde_json::Map<String, Value>, String> {
    let mut mapa = serde_json::Map::new();
    for c in containers.iter().filter(|c| crate::app_folders::app_of(c) == app) {
        let servico = crate::app_folders::service_of(c);
        let id = c.get("Id").and_then(Value::as_str).unwrap_or("");
        let inspecao = docker.inspect_container(id, None).await.map_err(|e| e.to_string())?;
        let ref_config = inspecao.config.and_then(|cfg| cfg.image).unwrap_or_default();
        let id_imagem = inspecao.image.unwrap_or_default();
        let imagem = docker.inspect_image(&id_imagem).await.map_err(|e| e.to_string())?;
        let digests = imagem.repo_digests.unwrap_or_default();
        let tem = descritor_da_imagem(&id_imagem).await;
        mapa.insert(servico, Value::String(crate::imagem_em_uso::imagem_exata(&ref_config, &digests, &id_imagem, tem)));
    }
    Ok(mapa)
}

/// Lê /images/{id}/json pelo socket e diz se o JSON tem "Descriptor". Falha conta como sem descritor.
async fn descritor_da_imagem(id: &str) -> bool {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let caminho = std::env::var("DOCKER_HOST")
        .ok()
        .and_then(|h| h.strip_prefix("unix://").map(String::from))
        .unwrap_or_else(|| "/var/run/docker.sock".to_string());
    let Ok(mut socket) = tokio::net::UnixStream::connect(caminho).await else {
        return false;
    };
    let pedido = format!("GET /images/{id}/json HTTP/1.0\r\nHost: docker\r\n\r\n");
    if socket.write_all(pedido.as_bytes()).await.is_err() {
        return false;
    }
    let mut bruto = Vec::new();
    if socket.read_to_end(&mut bruto).await.is_err() {
        return false;
    }
    let texto = String::from_utf8_lossy(&bruto);
    let corpo = texto.split("\r\n\r\n").nth(1).unwrap_or("");
    serde_json::from_str::<Value>(corpo).map_or(false, |v| v.get("Descriptor").map_or(false, |d| !d.is_null()))
}

/// Coleta 5: discos onde está o destino do backup, a partir dos volumes instaláveis do host.
pub fn discos_do_destino(localizacao: &str) -> Result<std::collections::BTreeSet<String>, String> {
    let mountinfo = std::fs::read_to_string("/proc/self/mountinfo").map_err(|e| e.to_string())?;
    let volumes = crate::rotas_host::install_volumes(&mountinfo, std::path::Path::new("/sys"));
    Ok(crate::disco_do_backup::disks_of(localizacao, &volumes))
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
