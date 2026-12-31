//! Coleta ao vivo para o /versions: contêineres e imagens em uso. Recorte de feat/r10-backup-leitura (coleta_app.rs):
//! só contineres, versao, imagens e o descritor; o resto (Kopia, disco do backup, detalhe) fica fora desta etapa.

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

/// Coleta 3: snapshots do Kopia do app, pelo CLI no auxiliar. A senha vem de quem chama e só vai no ambiente.
/// Coleta 4a: versão do app pelo clone do GitOps (o mesmo caminho que o R9 usa).
pub fn versao(app: &str) -> String {
    crate::versao_do_app::git_version(&crate::clone_apps::caminho(), app)
}

/// Coleta 4b: imagens em uso do app. `tem_descritor` vem do socket, porque o bollard 0.18 não expõe o campo.
/// Mantém a ordem dos contêineres, como o dict do Python; serviço repetido troca o valor no mesmo lugar.
pub async fn imagens(docker: &Docker, containers: &[Value], app: &str) -> Result<Vec<(String, String)>, String> {
    let mut lista: Vec<(String, String)> = Vec::new();
    for c in containers.iter().filter(|c| crate::app_folders::app_of(c) == app) {
        let servico = crate::app_folders::service_of(c);
        let id = c.get("Id").and_then(Value::as_str).unwrap_or("");
        let inspecao = docker.inspect_container(id, None).await.map_err(|e| e.to_string())?;
        let ref_config = inspecao.config.and_then(|cfg| cfg.image).unwrap_or_default();
        let id_imagem = inspecao.image.unwrap_or_default();
        // Como running_images: imagem que sumiu não dá erro, só fica sem digests conhecidos.
        let digests = match docker.inspect_image(&id_imagem).await {
            Ok(imagem) => imagem.repo_digests.unwrap_or_default(),
            Err(_) => Vec::new(),
        };
        let tem = descritor_do_contenr(id).await;
        let imagem = crate::imagem_em_uso::imagem_exata(&ref_config, &digests, &id_imagem, tem);
        match lista.iter_mut().find(|(s, _)| *s == servico) {
            Some(par) => par.1 = imagem,
            None => lista.push((servico, imagem)),
        }
    }
    Ok(lista)
}

/// Lê o ImageManifestDescriptor do contêiner pelo socket (o bollard 0.18 não expõe o campo), como
/// running_images faz com attrs["ImageManifestDescriptor"]. Falha conta como sem descritor.
async fn descritor_do_contenr(id: &str) -> bool {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let caminho = std::env::var("DOCKER_HOST")
        .ok()
        .and_then(|h| h.strip_prefix("unix://").map(String::from))
        .unwrap_or_else(|| "/var/run/docker.sock".to_string());
    let Ok(mut socket) = tokio::net::UnixStream::connect(caminho).await else {
        return false;
    };
    let pedido = format!("GET /containers/{id}/json HTTP/1.0\r\nHost: docker\r\n\r\n");
    if socket.write_all(pedido.as_bytes()).await.is_err() {
        return false;
    }
    let mut bruto = Vec::new();
    if socket.read_to_end(&mut bruto).await.is_err() {
        return false;
    }
    let texto = String::from_utf8_lossy(&bruto);
    let corpo = texto.split("\r\n\r\n").nth(1).unwrap_or("");
    serde_json::from_str::<Value>(corpo)
        .map_or(false, |v| v.get("ImageManifestDescriptor").map_or(false, |d| !d.is_null()))
}

