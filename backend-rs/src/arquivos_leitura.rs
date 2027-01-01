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

/// Pastas protegidas da instalação, como host_files._protected_dirs: a pasta de VERTICELAB_HOST_INFRA,
/// a menos que ela seja um lugar comum de dados (então só a própria pasta de infra vale).
pub fn pastas_da_instalacao(infra: &str) -> Vec<String> {
    if infra.is_empty() {
        return Vec::new();
    }
    let trimmed = infra.trim_end_matches('/');
    let install = match trimmed.rfind('/') {
        Some(0) | None => "/".to_string(),
        Some(i) => trimmed[..i].to_string(),
    };
    let mut comuns: Vec<&str> = vec!["/"];
    comuns.extend(files_rules::BASES.iter().copied());
    comuns.push("/srv/stacks");
    if comuns.contains(&install.as_str()) {
        vec![trimmed.to_string()]
    } else {
        vec![install]
    }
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

    /// No CI do compose (VERTICELAB_EXIGIR_DOCKER=1) a falta de Docker reprova; fora dele, pula com aviso.
    fn exige_docker_ou_pula(teste: &str) {
        if std::env::var("VERTICELAB_EXIGIR_DOCKER").is_ok_and(|v| v == "1") {
            panic!("teste de {teste} não pode pular no CI: Docker ou verticelab-ui indisponível");
        }
        eprintln!("teste de {teste} pulado: sem Docker neste ambiente");
    }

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
    async fn cliente_que_desconecta_derruba_o_auxiliar() {
        let Ok(docker) = Docker::connect_with_defaults() else {
            exige_docker_ou_pula("desconexão");
            return;
        };
        // Precisa do contêiner do painel (imagem com files_agent.py). Sem ele, o teste não se aplica aqui: o CI do compose roda.
        let Ok(imagem) = auxiliar_host::imagem_do_painel(&docker).await else {
            exige_docker_ou_pula("desconexão (sem verticelab-ui)");
            return;
        };
        let base = pasta_de_teste();
        std::fs::write(base.join("app/grande.bin"), vec![7u8; 8 * 1024 * 1024]).unwrap();
        let montagem = base.to_string_lossy().to_string();
        let pedido = json!({ "op": "download", "parts": ["app", "grande.bin"] });
        let mut fluxo = auxiliar_host::troca_leitura_fluxo(docker.clone(), imagem, montagem, pedido, Duration::from_secs(60))
            .await
            .unwrap();
        assert_eq!(fluxo.cabecalho["size"], 8 * 1024 * 1024);
        let primeiro = fluxo.corpo.recv().await;
        assert!(matches!(primeiro, Some(Ok(_))));
        // O cliente vai embora no meio: o canal fecha e o auxiliar tem de sumir.
        drop(fluxo);
        let mut sobrou = true;
        for _ in 0..40 {
            tokio::time::sleep(Duration::from_millis(250)).await;
            let mut filtro = std::collections::HashMap::new();
            filtro.insert("name", vec!["verticelab-aux-"]);
            let lista = docker
                .list_containers(Some(bollard::container::ListContainersOptions { all: true, filters: filtro, ..Default::default() }))
                .await
                .unwrap();
            if lista.is_empty() {
                sobrou = false;
                break;
            }
        }
        assert!(!sobrou, "o auxiliar do download continuou depois que o cliente saiu");
        let _ = std::fs::remove_dir_all(&base);
    }

    #[tokio::test]
    #[ignore]
    async fn listagem_real_marca_protegido_e_recusa_link() {
        let Ok(docker) = Docker::connect_with_defaults() else {
            exige_docker_ou_pula("listagem");
            return;
        };
        let Ok(imagem) = auxiliar_host::imagem_do_painel(&docker).await else {
            exige_docker_ou_pula("listagem (sem verticelab-ui)");
            return;
        };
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

/// Pastas liberadas, como host_files.roots(): o arquivo file-roots.json da pasta de dados, ou /srv/stacks.
pub fn raizes(dir_dados: &std::path::Path) -> Vec<String> {
    match std::fs::read_to_string(dir_dados.join("file-roots.json")) {
        Ok(texto) => serde_json::from_str(&texto).unwrap_or_else(|_| vec!["/srv/stacks".to_string()]),
        Err(_) => vec!["/srv/stacks".to_string()],
    }
}

/// Status, código e texto de uma recusa das regras de caminho, como FilesError em app/host_files.py.
pub fn erro_de_regra(erro: files_rules::RuleError) -> (u16, &'static str, &'static str) {
    match erro {
        files_rules::RuleError::BadPath => (400, "bad_path", "Caminho inválido."),
        files_rules::RuleError::Outside => (403, "outside", "Este caminho está fora das pastas liberadas."),
        files_rules::RuleError::Protected => {
            (403, "protected", "Item protegido: guarda segredos ou dados internos da plataforma.")
        }
    }
}

/// Status e texto de um erro que o agente devolveu, igual à tabela ERRORS de app/host_files.py.
pub fn erro_do_agente(codigo: &str) -> (u16, String) {
    let (status, texto) = match codigo {
        "not_found" => (404, "Não encontrado no servidor."),
        "exists" => (409, "Já existe um item com este nome."),
        "changed" => (409, "O arquivo mudou no servidor depois que você abriu."),
        "not_dir" => (400, "O caminho não é uma pasta."),
        "not_file" => (400, "O caminho não é um arquivo comum."),
        "link" => (403, "Links simbólicos não são abertos pelo painel, porque podem levar para fora das pastas liberadas."),
        "denied" => (403, "O servidor negou o acesso a este item."),
        "read_only" => (403, "Este disco está montado somente para leitura."),
        "no_space" => (507, "Não há espaço no disco. O arquivo não foi alterado."),
        "bad_name" => (400, "Nome longo demais."),
        "mounted" => (409, "Há um disco ou uma pasta montada neste item. Desmonte no servidor antes."),
        "too_big" => (413, "O editor abre arquivos de até 1 MB."),
        "too_big_imagem" => (413, "A prévia abre imagens de até 20 MB."),
        "binary" => (415, "Este arquivo não é de texto."),
        "incomplete" => (400, "O envio foi interrompido. Nada foi gravado."),
        "not_image" => (415, "Este arquivo não é uma imagem JPG, PNG, GIF ou WebP."),
        "timeout" => (504, "O servidor não respondeu a tempo. Um disco de rede pode estar fora do ar."),
        _ => (502, "O servidor não concluiu a operação. Veja os logs do verticelab-ui."),
    };
    (status, texto.to_string())
}

/// Mesmo limite do editor em app/host_files.py (EDIT_LIMIT) e da prévia de imagem (PREVIEW_LIMIT).
pub const EDIT_LIMIT: usize = 1024 * 1024;
pub const PREVIEW_LIMIT: usize = 20 * 1024 * 1024;

/// Texto de um arquivo lido pelo agente. Igual a read_text: tamanho tem de bater, UTF-8 e sem NUL.
pub fn conteudo_texto(cabecalho: &Value, corpo: &[u8], alvo: &str) -> Result<Value, String> {
    if let Some(erro) = cabecalho.get("error").and_then(Value::as_str) {
        return Err(erro.to_string());
    }
    if cabecalho["size"].as_u64() != Some(corpo.len() as u64) {
        return Err("failed".to_string());
    }
    let texto = std::str::from_utf8(corpo).map_err(|_| "binary".to_string())?;
    if texto.contains('\0') {
        return Err("binary".to_string());
    }
    Ok(json!({
        "path": alvo,
        "content": texto,
        "size": cabecalho["size"],
        "mtime": cabecalho["mtime"],
        "version": cabecalho["version"],
    }))
}

/// Tipo de imagem pelo conteúdo, como host_files.image. SVG não entra: abre como texto.
pub fn tipo_imagem(dados: &[u8]) -> Option<&'static str> {
    if dados.starts_with(b"\xff\xd8\xff") {
        return Some("image/jpeg");
    }
    if dados.starts_with(b"\x89PNG\r\n\x1a\n") {
        return Some("image/png");
    }
    if dados.starts_with(b"GIF87a") || dados.starts_with(b"GIF89a") {
        return Some("image/gif");
    }
    if dados.len() >= 12 && &dados[..4] == b"RIFF" && &dados[8..12] == b"WEBP" {
        return Some("image/webp");
    }
    None
}

/// Imagem para a prévia, como host_files.image: até PREVIEW_LIMIT, tipo pelo conteúdo, o resto vira erro.
pub async fn le_imagem(docker: &Docker, imagem: &str, alvo: &str) -> Result<(Vec<u8>, &'static str), String> {
    let montagem = pasta_montada(alvo).ok_or_else(|| "caminho sem pasta de primeiro nível".to_string())?;
    let pedido = json!({ "op": "read", "parts": partes_do_caminho(alvo), "limit": PREVIEW_LIMIT });
    let (cabecalho, corpo) = auxiliar_host::troca_leitura(docker, imagem, &montagem, &pedido, Duration::from_secs(30))
        .await
        .map_err(|e| if e.contains("too_big") { "too_big_imagem".to_string() } else { e })?;
    if let Some(erro) = cabecalho.get("error").and_then(Value::as_str) {
        return Err(if erro == "too_big" { "too_big_imagem".to_string() } else { erro.to_string() });
    }
    if cabecalho["size"].as_u64() != Some(corpo.len() as u64) {
        return Err("failed".to_string());
    }
    match tipo_imagem(&corpo) {
        Some(tipo) => Ok((corpo, tipo)),
        None => Err("not_image".to_string()),
    }
}

/// Roda uma operação de pasta no agente (size ou dupes) e devolve só o cabeçalho, como host_files.
/// O prazo vem de host_files: 180 s para o tamanho, 600 s para duplicados.
pub async fn operacao_de_pasta(
    docker: &Docker,
    imagem: &str,
    alvo: &str,
    op: &str,
    limite_s: u64,
) -> Result<Value, String> {
    let montagem = pasta_montada(alvo).ok_or_else(|| "caminho sem pasta de primeiro nível".to_string())?;
    let pedido = json!({ "op": op, "parts": partes_do_caminho(alvo) });
    let (cabecalho, _corpo) =
        auxiliar_host::troca_leitura(docker, imagem, &montagem, &pedido, Duration::from_secs(limite_s))
            .await
            .map_err(|e| if e.starts_with("não terminou") { "timeout".to_string() } else { e })?;
    if let Some(erro) = cabecalho.get("error").and_then(Value::as_str) {
        return Err(erro.to_string());
    }
    Ok(cabecalho)
}

/// Tamanho de uma pasta, como host_files.tree_size.
pub fn tamanho_da_pasta(cabecalho: &Value) -> Value {
    json!({ "bytes": cabecalho["bytes"], "files": cabecalho["files"], "partial": cabecalho["partial"] })
}

/// Duplicados de uma pasta, como host_files.duplicates.
pub fn duplicados_da_pasta(cabecalho: &Value) -> Value {
    json!({
        "groups": cabecalho["groups"],
        "total": cabecalho["total"],
        "wasted": cabecalho["wasted"],
        "partial": cabecalho["partial"],
    })
}

/// Lê o conteúdo de um arquivo pelo auxiliar, com o limite do editor.
pub async fn le_texto(docker: &Docker, imagem: &str, alvo: &str) -> Result<Value, String> {
    let montagem = pasta_montada(alvo).ok_or_else(|| "caminho sem pasta de primeiro nível".to_string())?;
    let pedido = json!({ "op": "read", "parts": partes_do_caminho(alvo), "limit": EDIT_LIMIT });
    let (cabecalho, corpo) =
        auxiliar_host::troca_leitura(docker, imagem, &montagem, &pedido, Duration::from_secs(30)).await?;
    conteudo_texto(&cabecalho, &corpo, alvo)
}

#[cfg(test)]
mod regras_de_resposta {
    use super::*;

    #[test]
    fn tamanho_e_duplicados_so_com_os_campos_do_python() {
        let cab = json!({"bytes": 5, "files": 2, "partial": false, "extra": 1});
        assert_eq!(tamanho_da_pasta(&cab), json!({"bytes": 5, "files": 2, "partial": false}));
        let dup = json!({"groups": [], "total": 0, "wasted": 0, "partial": false, "x": 2});
        assert_eq!(duplicados_da_pasta(&dup), json!({"groups": [], "total": 0, "wasted": 0, "partial": false}));
    }

    #[test]
    fn erro_de_imagem_tem_o_limite_da_previa() {
        assert_eq!(erro_do_agente("too_big_imagem").0, 413);
        assert!(erro_do_agente("too_big_imagem").1.contains("20 MB"));
    }

    #[test]
    fn pasta_da_instalacao_segue_o_python() {
        assert!(pastas_da_instalacao("").is_empty());
        assert_eq!(pastas_da_instalacao("/srv/stacks/verticelab/infra"), vec!["/srv/stacks/verticelab".to_string()]);
        assert_eq!(pastas_da_instalacao("/srv/infra"), vec!["/srv/infra".to_string()]);
    }

    #[test]
    fn texto_so_com_tamanho_certo_utf8_e_sem_nul() {
        let cab = json!({"size": 3, "mtime": 1, "version": "v"});
        assert_eq!(conteudo_texto(&cab, b"abc", "/srv/stacks/a").unwrap()["content"], "abc");
        assert_eq!(conteudo_texto(&cab, b"ab", "/x").unwrap_err(), "failed");
        let bin = json!({"size": 2, "mtime": 1, "version": "v"});
        assert_eq!(conteudo_texto(&bin, &[0xff, 0xfe], "/x").unwrap_err(), "binary");
        assert_eq!(conteudo_texto(&json!({"size": 2}), b"a\0", "/x").unwrap_err(), "binary");
        assert_eq!(conteudo_texto(&json!({"error": "too_big"}), b"", "/x").unwrap_err(), "too_big");
    }

    #[test]
    fn tipo_de_imagem_pelo_conteudo() {
        assert_eq!(tipo_imagem(b"\x89PNG\r\n\x1a\nresto"), Some("image/png"));
        assert_eq!(tipo_imagem(b"\xff\xd8\xffx"), Some("image/jpeg"));
        assert_eq!(tipo_imagem(b"GIF89a.."), Some("image/gif"));
        assert_eq!(tipo_imagem(b"RIFF\0\0\0\0WEBPVP8 "), Some("image/webp"));
        assert_eq!(tipo_imagem(b"<svg onload=x>"), None);
    }

    #[test]
    fn erro_de_conteudo_tem_status_do_python() {
        assert_eq!(erro_do_agente("too_big").0, 413);
        assert_eq!(erro_do_agente("binary").0, 415);
        assert_eq!(erro_do_agente("not_image").0, 415);
    }

    #[test]
    fn recusa_de_regra_tem_o_codigo_do_python() {
        assert_eq!(erro_de_regra(files_rules::RuleError::Outside).1, "outside");
        assert_eq!(erro_de_regra(files_rules::RuleError::Protected).0, 403);
        assert_eq!(erro_de_regra(files_rules::RuleError::BadPath).0, 400);
    }

    #[test]
    fn erro_do_agente_tem_status_da_tabela() {
        assert_eq!(erro_do_agente("link").0, 403);
        assert_eq!(erro_do_agente("not_found").0, 404);
        assert_eq!(erro_do_agente("qualquer").0, 502);
    }

    #[test]
    fn raizes_padrao_sem_arquivo() {
        let vazio = std::env::temp_dir().join("verticelab-sem-raizes-teste");
        assert_eq!(raizes(&vazio), vec!["/srv/stacks".to_string()]);
    }
}

/// Nome para Content-Disposition, igual a urllib.parse.quote(name, safe="") do Python.
pub fn quota_nome(nome: &str) -> String {
    let mut out = String::new();
    for byte in nome.as_bytes() {
        match *byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' => out.push(*byte as char),
            outro => out.push_str(&format!("%{outro:02X}")),
        }
    }
    out
}

#[cfg(test)]
mod quota_tests {
    use super::*;

    #[test]
    fn nome_quotado_como_no_python() {
        assert_eq!(quota_nome("relatorio final.pdf"), "relatorio%20final.pdf");
        assert_eq!(quota_nome("á.txt"), "%C3%A1.txt");
        assert_eq!(quota_nome("a/b"), "a%2Fb");
    }
}
