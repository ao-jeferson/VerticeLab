//! Redes do Docker dos grupos de apps. Porta da parte de rede de groups_create em app/main.py.
//! As rotas /api/groups ainda não estão aqui: entram na próxima PR, que usa estas funções.

use bollard::{
    container::InspectContainerOptions,
    errors::Error as DockerError,
    network::{ConnectNetworkOptions, CreateNetworkOptions, InspectNetworkOptions},
    Docker,
};
use std::collections::HashMap;

pub const GROUP_PREFIX: &str = "vl-group-";

/// Mesma regra de GROUP_NAME_RE em app/main.py: 2 a 32 caracteres minúsculos, números, traço ou underline.
/// O nome chega já sem espaços e em minúsculas, como faz a rota.
pub fn is_group_name(name: &str) -> bool {
    let len = name.chars().count();
    (2..=32).contains(&len)
        && name.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-' || c == '_')
        && name.chars().next().is_some_and(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
}

pub fn network_name(group: &str) -> String {
    format!("{GROUP_PREFIX}{group}")
}

fn is_not_found(e: &DockerError) -> bool {
    matches!(e, DockerError::DockerResponseServerError { status_code: 404, .. })
}

/// Cria a rede do grupo (bridge) se ainda não existir. Devolve true quando criou.
pub async fn ensure_network(docker: &Docker, group: &str) -> Result<bool, String> {
    let network = network_name(group);
    match docker.inspect_network(&network, None::<InspectNetworkOptions<String>>).await {
        Ok(_) => return Ok(false),
        Err(e) if is_not_found(&e) => {}
        Err(e) => return Err(e.to_string()),
    }
    let mut labels = HashMap::new();
    labels.insert("verticelab.group".to_string(), group.to_string());
    docker
        .create_network(CreateNetworkOptions {
            name: network,
            driver: "bridge".to_string(),
            labels,
            ..Default::default()
        })
        .await
        .map_err(|e| e.to_string())?;
    Ok(true)
}

/// Liga o container à rede do grupo, se ainda não estiver. Devolve true quando ligou agora.
pub async fn connect_container(docker: &Docker, group: &str, container: &str) -> Result<bool, String> {
    let network = network_name(group);
    let info = docker
        .inspect_container(container, None::<InspectContainerOptions>)
        .await
        .map_err(|e| e.to_string())?;
    let already = info
        .network_settings
        .and_then(|s| s.networks)
        .is_some_and(|nets| nets.contains_key(&network));
    if already {
        return Ok(false);
    }
    let id = info.id.unwrap_or_else(|| container.to_string());
    docker
        .connect_network(&network, ConnectNetworkOptions { container: id, ..Default::default() })
        .await
        .map_err(|e| e.to_string())?;
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn aceita_so_o_formato_da_regra() {
        for ok in ["ab", "casa", "a-b_c", "1a", "x".repeat(32).as_str()] {
            assert!(is_group_name(ok), "recusou {ok}");
        }
        for bad in ["a", "A", "-ab", "_ab", "a b", "ação", &"x".repeat(33)] {
            assert!(!is_group_name(bad), "aceitou {bad}");
        }
    }

    #[test]
    fn nome_da_rede_do_grupo() {
        assert_eq!(network_name("casa"), "vl-group-casa");
    }
}
