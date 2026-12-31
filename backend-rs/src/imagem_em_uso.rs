//! Imagem exata de cada serviço do app, igual a app/app_backup.py::running_images e app/image_ref.py.
//! Com o digest, dá para voltar à mesma imagem mesmo que a tag, como latest, já aponte para outra.
//! `_version` (histórico no Git) não está aqui: lê /srv/stacks, que este serviço não tem permissão para ler.

use std::collections::BTreeSet;

/// Partes de uma referência, como image_ref.parse.
#[derive(Debug, PartialEq)]
pub struct Referencia {
    pub name: String,
    pub host: String,
    pub path: String,
    pub tag: String,
    pub digest: String,
}

pub fn parse(referencia: &str) -> Referencia {
    let (nome, digest) = match referencia.split_once('@') {
        Some((n, d)) => (n.to_string(), d.to_string()),
        None => (referencia.to_string(), String::new()),
    };
    let ultimo = nome.rsplit('/').next().unwrap_or("").to_string();
    let (mut nome, mut tag) = (nome, String::new());
    if ultimo.contains(':') {
        if let Some((n, t)) = nome.clone().rsplit_once(':') {
            tag = t.to_string();
            nome = n.to_string();
        }
    }
    let (host, caminho) = match nome.split_once('/') {
        Some((h, p)) if !p.is_empty() && (h.contains('.') || h.contains(':') || h == "localhost") => (h.to_string(), p.to_string()),
        _ => ("docker.io".to_string(), nome.clone()),
    };
    let (host, path) = if host == "docker.io" || host == "index.docker.io" {
        let p = if caminho.contains('/') { caminho } else { format!("library/{caminho}") };
        ("docker.io".to_string(), p)
    } else {
        (host, caminho)
    };
    Referencia {
        name: nome,
        host,
        path,
        tag: if tag.is_empty() { "latest".to_string() } else { tag },
        digest,
    }
}

pub fn mesma_imagem(a: &str, b: &str) -> bool {
    let (x, y) = (parse(a), parse(b));
    (x.host, x.path) == (y.host, y.path)
}

/// Mesmo que running_images para um serviço: `ref_config` é a imagem do compose, `repo_digests` os digests
/// que o Docker conhece para a imagem, `id_imagem` o id da imagem e `tem_descritor` se o Docker usa containerd.
pub fn imagem_exata(ref_config: &str, repo_digests: &[String], id_imagem: &str, tem_descritor: bool) -> String {
    let mut digests: BTreeSet<String> = repo_digests
        .iter()
        .filter(|d| mesma_imagem(d, ref_config))
        .filter_map(|d| d.split_once('@').map(|(_, dig)| dig.to_string()))
        .collect();
    let imagem = parse(ref_config);
    if digests.is_empty() && tem_descritor {
        digests.insert(id_imagem.to_string());
    }
    let digest = if digests.is_empty() || digests.contains(&imagem.digest) {
        imagem.digest.clone()
    } else {
        digests.iter().next().cloned().unwrap_or_default()
    };
    if digest.is_empty() {
        ref_config.to_string()
    } else {
        format!("{}:{}@{}", imagem.name, imagem.tag, digest)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn referencia_segue_o_python() {
        let r = parse("nginx");
        assert_eq!((r.host.as_str(), r.path.as_str(), r.tag.as_str()), ("docker.io", "library/nginx", "latest"));
        let r = parse("ghcr.io/org/app:1.2@sha256:abc");
        assert_eq!((r.host.as_str(), r.path.as_str(), r.tag.as_str(), r.digest.as_str()), ("ghcr.io", "org/app", "1.2", "sha256:abc"));
        assert!(mesma_imagem("nginx:1", "docker.io/library/nginx:2"));
    }

    #[test]
    fn digest_conhecido_pelo_docker_vira_a_imagem_exata() {
        let conhecidos = vec!["nginx@sha256:111".to_string()];
        assert_eq!(imagem_exata("nginx:1.25", &conhecidos, "id", false), "nginx:1.25@sha256:111");
    }

    #[test]
    fn sem_digest_conhecido_fica_a_referencia() {
        assert_eq!(imagem_exata("nginx:1.25", &[], "id", false), "nginx:1.25");
    }

    #[test]
    fn com_containerd_o_id_da_imagem_e_o_digest() {
        assert_eq!(imagem_exata("nginx:1.25", &[], "sha256:999", true), "nginx:1.25@sha256:999");
    }

    #[test]
    fn digest_da_propria_referencia_vence() {
        let conhecidos = vec!["nginx@sha256:111".to_string(), "nginx@sha256:222".to_string()];
        assert_eq!(imagem_exata("nginx:1@sha256:222", &conhecidos, "id", false), "nginx:1@sha256:222");
    }
}

#[cfg(test)]
mod fixture_python {
    use super::*;
    use serde_json::Value;

    // Casos gerados por scripts/gera-fixture-imagem.py, rodando o running_images do Python.
    #[test]
    fn imagem_exata_bate_com_running_images_do_python() {
        let casos: Value = serde_json::from_str(include_str!("../../tests/fixtures/imagem_em_uso_casos.json")).unwrap();
        for c in casos.as_array().unwrap() {
            let digests: Vec<String> = c["repo_digests"].as_array().unwrap().iter().map(|d| d.as_str().unwrap().to_string()).collect();
            let obtido = imagem_exata(
                c["ref"].as_str().unwrap(),
                &digests,
                c["id"].as_str().unwrap(),
                c["tem_descritor"].as_bool().unwrap(),
            );
            assert_eq!(obtido, c["esperado"].as_str().unwrap(), "caso {}", c["ref"]);
        }
    }
}
