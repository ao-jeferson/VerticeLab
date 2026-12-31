//! Coleta ao vivo dos dados do app, em partes. Primeira parte: contêineres pelo Docker, no formato da API
//! (chaves como "Names", "Labels", "Mounts"), que é o que app_folders lê.

use bollard::container::ListContainersOptions;
use serde_json::json;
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
pub async fn snapshots_do_app(docker: &Docker, senha: &str, localizacao: &str, app: &str) -> Result<Vec<Value>, String> {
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
        // Como running_images: imagem que sumiu não dá erro, só fica sem digests conhecidos.
        let digests = match docker.inspect_image(&id_imagem).await {
            Ok(imagem) => imagem.repo_digests.unwrap_or_default(),
            Err(_) => Vec::new(),
        };
        let tem = descritor_do_contenr(id).await;
        mapa.insert(servico, Value::String(crate::imagem_em_uso::imagem_exata(&ref_config, &digests, &id_imagem, tem)));
    }
    Ok(mapa)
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

/// Coleta 5: discos onde está o destino do backup, a partir dos volumes instaláveis do host.
pub fn discos_do_destino(localizacao: &str) -> std::collections::BTreeSet<String> {
    crate::disco_do_backup::disks_of(localizacao, &volumes_do_host())
}

/// Volumes do host, lidos como host_disks.install_volumes: o mountinfo do PID 1 do host (HOST_PROC, padrão
/// /proc), não o do próprio contêiner. Sem isso, o mesmo disco aparece com outro nome e same_disk erra.
pub fn volumes_do_host() -> Vec<Value> {
    let proc_ = std::env::var("HOST_PROC").unwrap_or_else(|_| "/proc".to_string());
    let mountinfo = std::fs::read_to_string(std::path::Path::new(&proc_).join("1/mountinfo")).unwrap_or_default();
    crate::rotas_host::install_volumes(&mountinfo, std::path::Path::new("/sys"))
}

/// Monta o detalhe de um app com a coleta ao vivo, igual a app_backup.detail. Erro é (status, mensagem).
/// A senha do repositório vem do estado (settings.password) e nunca sai na resposta nem nas mensagens.
pub async fn detalhe(docker: &Docker, nome: &str) -> Result<Value, (u16, String)> {
    let containers = contineres(docker).await.map_err(|_| (502, "Não foi possível falar com o Docker.".to_string()))?;
    let app = crate::backup_sizes::resolve(nome, &containers)
        .ok_or((404, format!("{nome} não tem containers neste servidor.")))?;
    let estado = crate::backup_estado::carrega(&crate::backup_estado::caminho_padrao())
        .map_err(|_| (409, "Não foi possível ler o estado dos backups.".to_string()))?;
    let localizacao = estado["settings"]["location"].as_str().unwrap_or(crate::backup_estado::DEFAULT_LOCATION).to_string();
    let senha = estado["settings"]["password"].as_str().unwrap_or("").to_string();

    let base = crate::app_folders::folders(&app, &containers);
    let escolhas = crate::backup_estado::pastas_escolhidas(&estado, &app);
    let pastas = crate::detalhe_app::pastas_com_escolha(&base, &escolhas, &localizacao, crate::kopia_exec::CONFIG_DIR);
    let incluidas: Vec<String> = pastas
        .iter()
        .filter(|f| f["included"].as_bool().unwrap_or(false))
        .filter_map(|f| f["path"].as_str().map(str::to_string))
        .collect();
    let pausas: std::collections::BTreeSet<String> = crate::app_folders::to_pause(&app, &incluidas, &containers)
        .iter()
        .map(crate::app_folders::app_of)
        .collect();

    let inseguros = inseguros(docker, &containers, &app).await.map_err(|_| (502, "Não foi possível falar com o Docker.".to_string()))?;
    let mut erro = String::new();
    let mut snapshots = Vec::new();
    if !senha.is_empty() {
        match snapshots_do_app(docker, &senha, &localizacao, &app).await {
            Ok(v) => snapshots = crate::detalhe_app::visiveis(&v),
            Err(e) => erro = format!("Não foi possível ler os backups: {}.", e.replace(&senha, "•••")),
        }
    }

    let volumes = volumes_do_host();
    let discos = crate::disco_do_backup::disks_of(&localizacao, &volumes);
    let mesmo_disco = !discos.is_empty()
        && incluidas.iter().any(|p| crate::disco_do_backup::disks_of(p, &volumes).iter().any(|d| discos.contains(d)));

    let visao = crate::backup_estado::visao_do_app(&estado, &app);
    let entrada = estado["apps"].get(&app).cloned().unwrap_or_else(|| json!({}));
    let d = crate::detalhe_app::Detalhe {
        app: &app,
        pastas,
        inseguros,
        pausas,
        snapshots,
        erro,
        localizacao: &localizacao,
        versao: &versao(&app),
        imagens: imagens(docker, &containers, &app).await.map_err(|_| (502, "Não foi possível falar com o Docker.".to_string()))?,
        fixadas: crate::app_folders::pinned(&app, &containers),
        restaurado: entrada.get("restored").cloned().unwrap_or(Value::Null),
        midia_chaves: crate::backup_estado::chaves_de_midia(&estado, &app),
        externo: crate::backup_estado::levar_externo(&estado, &app),
        externo_em: entrada.get("midia_externo_em").and_then(Value::as_str).unwrap_or(""),
        mesmo_disco,
        frequencia: visao["frequency"].as_str().unwrap_or("off"),
        ultimo: visao["last"].clone(),
        ultimo_ok: visao["last_ok"].clone(),
    };
    Ok(crate::detalhe_app::monta(&d))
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
