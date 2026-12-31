//! Lista de containers como `_build_containers()` do Python (app/main.py): o que /api/containers e /api/apps leem.
//! Entrada: o inspect de cada container (Config, State, HostConfig, NetworkSettings), como o Python recebe.
//! Docker devolve rótulos e redes em ordem alfabética, e mapas aqui também: a primeira rota do Traefik é a mesma.

use regex::Regex;
use serde_json::{json, Map, Value};
use std::{collections::{HashMap, HashSet}, sync::OnceLock};

/// Ícones com nome diferente da imagem (ALIASES em app/app_icons.py).
const ALIASES: &[(&str, &str)] = &[("postgres", "postgresql"), ("mongo", "mongodb"), ("cloudflared", "cloudflare")];
/// Endereços que não servem para abrir o app por outro aparelho (LOOPBACK em app/app_control.py).
const LOOPBACK: [&str; 2] = ["127.", "::1"];
/// Containers do próprio painel: ficam fora da lista (host_helper.LABEL).
const HELPER_LABEL: &str = "verticelab.helper";

/// O que a montagem precisa do catálogo e da rede (vêm do Catalog e do infra/.env).
pub struct Contexto<'a> {
    pub ids_icone: &'a HashSet<String>,
    pub imagens_curadas: &'a HashMap<String, String>,
    pub portas_https: &'a HashMap<String, u64>,
    pub descricoes: &'a HashMap<String, String>,
    pub manuais: &'a HashMap<String, String>,
    pub lan_ip: &'a str,
}

static NULO: Value = Value::Null;

fn no<'a>(v: &'a Value, caminho: &[&str]) -> &'a Value {
    caminho.iter().fold(v, |atual, k| atual.get(*k).unwrap_or(&NULO))
}

fn texto(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}

fn rotulos_de(attrs: &Value) -> Map<String, Value> {
    no(attrs, &["Config", "Labels"]).as_object().cloned().unwrap_or_default()
}

fn nome_de(attrs: &Value) -> String {
    texto(no(attrs, &["Name"])).trim_start_matches('/').to_string()
}

/// Imagem sem versão nem registro padrão: docker.io/library/redis:7 vira redis (_repo em app/app_icons.py).
pub fn repo_da_imagem(image: &str) -> String {
    let referencia = image.split('@').next().unwrap_or("").to_lowercase();
    let (cabeca, ultimo) = match referencia.rfind('/') {
        Some(i) => (&referencia[..i], &referencia[i + 1..]),
        None => ("", referencia.as_str()),
    };
    let nome = ultimo.split(':').next().unwrap_or("");
    let completo = if cabeca.is_empty() { nome.to_string() } else { format!("{cabeca}/{nome}") };
    let sem_docker = completo.strip_prefix("docker.io/").unwrap_or(&completo);
    sem_docker.strip_prefix("library/").unwrap_or(sem_docker).to_string()
}

/// Id do ícone do container (icon_id em app/app_icons.py).
pub fn icone_id(nome: &str, image: &str, ids: &HashSet<String>, conhecidos: &HashMap<String, String>) -> String {
    let minusculo = nome.to_lowercase();
    if ids.contains(&minusculo) {
        return minusculo;
    }
    let repo = repo_da_imagem(image);
    let base = repo.rsplit('/').next().unwrap_or("").to_string();
    if let Some(id) = conhecidos.get(&repo) {
        return id.clone();
    }
    let mut palpite = ALIASES.iter().find(|(de, _)| *de == base).map(|(_, para)| para.to_string()).unwrap_or_else(|| base.clone());
    // komodo-core e immich-server: tira o fim até achar um app do catálogo.
    while !ids.contains(&palpite) && palpite.contains('-') {
        palpite = palpite.rsplit_once('-').map(|(inicio, _)| inicio.to_string()).unwrap_or_default();
    }
    if ids.contains(&palpite) {
        palpite
    } else if base.is_empty() {
        "docker".into()
    } else {
        base
    }
}

/// Porta TCP que o container publica no host (published_port em app/app_control.py).
/// Com `only`, procura só essa porta interna. Porta de chave que não é número conta como a última.
pub fn porta_publicada(attrs: &Value, only: Option<u64>) -> Option<u64> {
    for (secao, chave) in [("NetworkSettings", "Ports"), ("HostConfig", "PortBindings")] {
        let Some(portas) = no(attrs, &[secao, chave]).as_object() else { continue };
        let mut specs: Vec<&String> = portas.keys().collect();
        specs.sort_by_key(|spec| spec.split('/').next().and_then(|n| n.parse::<u64>().ok()).unwrap_or(u64::MAX));
        for spec in specs {
            let interna = spec.split('/').next().unwrap_or("");
            if spec.ends_with("/udp") || spec.ends_with("/sctp") || only.is_some_and(|o| interna != o.to_string()) {
                continue;
            }
            for ligacao in no(&portas[spec], &[]).as_array().into_iter().flatten() {
                let host = ligacao.get("HostPort").and_then(Value::as_str).unwrap_or("");
                let ip = ligacao.get("HostIp").and_then(Value::as_str).unwrap_or("");
                if !host.is_empty() && host.chars().all(|c| c.is_ascii_digit()) && !LOOPBACK.iter().any(|l| ip.starts_with(l)) {
                    if let Ok(numero) = host.parse::<u64>() {
                        if numero != 0 {
                            return Some(numero);
                        }
                    }
                }
            }
        }
    }
    None
}

/// healthy, unhealthy ou starting. Nulo sem verificação de saúde ou fora do ar (health em app/app_control.py).
fn saude(attrs: &Value) -> Value {
    if texto(no(attrs, &["State", "Status"])) == "running" {
        no(attrs, &["State", "Health", "Status"]).clone()
    } else {
        Value::Null
    }
}

/// Tarefa de uma vez só: terminou com sucesso e não tem reinício automático (finished em app/app_control.py).
fn terminou(attrs: &Value, status: &str) -> bool {
    let politica = texto(no(attrs, &["HostConfig", "RestartPolicy", "Name"]));
    let saida = no(attrs, &["State", "ExitCode"]).as_i64();
    status == "exited" && saida == Some(0) && politica != "always" && politica != "unless-stopped"
}

fn regra_traefik() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"Host\(`([^`]+)`\)").unwrap())
}

/// Link pela rota do Traefik. Host que termina em "." não tem domínio: não vale (extract em app/main.py).
fn url_traefik(rotulos: &Map<String, Value>) -> Option<String> {
    for (chave, valor) in rotulos {
        if chave.starts_with("traefik.http.routers.") && chave.ends_with(".rule") {
            if let Some(m) = regra_traefik().captures(texto(valor)) {
                let host = &m[1];
                if !host.ends_with('.') {
                    return Some(format!("https://{host}"));
                }
            }
        }
    }
    None
}

/// Porta para abrir pelo IP. Apps com porta HTTPS própria usam essa porta (_direct_port em app/main.py).
fn porta_direta(nome: &str, attrs: &Value, ctx: &Contexto) -> (&'static str, Option<u64>) {
    let segura = ctx.portas_https.get(nome).copied();
    let porta = segura.and_then(|s| porta_publicada(attrs, Some(s)));
    match porta {
        Some(p) => ("https", Some(p)),
        None => ("http", porta_publicada(attrs, None)),
    }
}

fn url_de(nome: &str, attrs: &Value, rotulos: &Map<String, Value>, ctx: &Contexto) -> String {
    if let Some(url) = url_traefik(rotulos) {
        return url;
    }
    let (esquema, porta) = porta_direta(nome, attrs, ctx);
    match porta {
        Some(p) if !ctx.lan_ip.is_empty() => format!("{esquema}://{}:{p}", ctx.lan_ip),
        _ => String::new(),
    }
}

fn limpa(texto: &str) -> String {
    texto.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(500).collect()
}

/// Descrição do que o app faz (resolve em app/app_description.py): manual, catálogo, rótulo.
fn descricao(nome: &str, icone: &str, rotulos: &Map<String, Value>, ctx: &Contexto) -> (String, &'static str) {
    if let Some(m) = ctx.manuais.get(nome) {
        let m = limpa(m);
        if !m.is_empty() { return (m, "manual"); }
    }
    let projeto = rotulos.get("com.docker.compose.project").and_then(Value::as_str).unwrap_or("");
    for id in [icone, &nome.to_lowercase(), projeto] {
        if let Some(d) = ctx.descricoes.get(id) {
            let d = limpa(d);
            if !d.is_empty() { return (d, "catalog"); }
        }
    }
    for chave in ["org.opencontainers.image.description", "org.label-schema.description", "verticelab.description", "description"] {
        let d = limpa(rotulos.get(chave).and_then(Value::as_str).unwrap_or(""));
        if !d.is_empty() { return (d, "label"); }
    }
    (String::new(), "")
}

/// Lê o Docker ao vivo: cada container inspecionado, montado como em `build`. Erro: a mensagem do Docker.
pub async fn lista_ao_vivo(docker: &bollard::Docker, catalogo: &crate::catalog::Catalog, lan_ip: &str) -> Result<Vec<Value>, String> {
    use bollard::container::ListContainersOptions;
    let lista = docker
        .list_containers(Some(ListContainersOptions::<String> { all: true, ..Default::default() }))
        .await
        .map_err(|e| e.to_string())?;
    let mut attrs = Vec::new();
    for c in lista {
        let id = c.id.unwrap_or_default();
        let inspect = docker.inspect_container(&id, None).await.map_err(|e| e.to_string())?;
        attrs.push(serde_json::to_value(&inspect).map_err(|e| e.to_string())?);
    }
    let imagens = catalogo.imagens_curadas();
    let portas = catalogo.portas_https();
    let descricoes = catalogo.descricoes();
    let manuais: HashMap<String, String> = std::env::var("VERTICELAB_DATA_DIR").ok()
        .and_then(|dir| std::fs::read_to_string(format!("{dir}/app-descriptions.json")).ok())
        .and_then(|texto| serde_json::from_str(&texto).ok())
        .unwrap_or_default();
    let ctx = Contexto { ids_icone: &catalogo.ids_icone, imagens_curadas: &imagens, portas_https: &portas, descricoes: &descricoes, manuais: &manuais, lan_ip };
    Ok(build(&attrs, &ctx))
}

/// Lista de containers, na ordem do Docker, sem o container do próprio painel.
pub fn build(containers: &[Value], ctx: &Contexto) -> Vec<Value> {
    containers
        .iter()
        .filter_map(|attrs| {
            let rotulos = rotulos_de(attrs);
            if rotulos.contains_key(HELPER_LABEL) {
                return None;
            }
            let nome = nome_de(attrs);
            let image = texto(no(attrs, &["Config", "Image"])).to_string();
            let status = texto(no(attrs, &["State", "Status"])).to_string();
            let rede: Vec<String> = no(attrs, &["NetworkSettings", "Networks"]).as_object().map(|m| m.keys().cloned().collect()).unwrap_or_default();
            let (_, porta) = porta_direta(&nome, attrs, ctx);
            let icone = icone_id(&nome, &image, ctx.ids_icone, ctx.imagens_curadas);
            let (descricao, fonte) = descricao(&nome, &icone, &rotulos, ctx);
            Some(json!({
                "name": nome,
                "image": image,
                "status": status,
                "project": rotulos.get("com.docker.compose.project").and_then(Value::as_str).unwrap_or("avulso"),
                "networks": rede,
                "url": url_de(&nome, attrs, &rotulos, ctx),
                "port": porta,
                "health": saude(attrs),
                "icon": icone,
                "description": descricao,
                "description_source": fonte,
                "finished": terminou(attrs, &status),
                "service": rotulos.get("com.docker.compose.service").and_then(Value::as_str).unwrap_or(""),
            }))
        })
        .collect()
}

/// Uma linha de /api/apps: pasta de stack no host ou container, sem repetir o nome (list_apps em app/main.py).
fn linha_app(nome: &str, fonte: &str, container: Option<&Value>) -> Value {
    let campo = |k: &str| container.and_then(|c| c.get(k)).cloned().unwrap_or(Value::Null);
    json!({
        "name": nome,
        "source": fonte,
        "running": container.is_some_and(|c| c.get("status").and_then(Value::as_str) == Some("running")),
        "image": campo("image"),
        "project": campo("project"),
    })
}

/// Apps conhecidos: primeiro as pastas de stack do host, depois os containers que não são stack.
/// O nome repetido aparece uma vez. Os containers vêm da lista de `build`.
pub fn lista_apps(containers: &[Value], pastas: &[String]) -> Vec<Value> {
    let mut por_nome: HashMap<&str, &Value> = HashMap::new();
    for c in containers {
        if let Some(nome) = c.get("name").and_then(Value::as_str) {
            por_nome.insert(nome, c);
        }
    }
    let mut vistos: HashSet<&str> = HashSet::new();
    let mut saida = Vec::new();
    for nome in pastas {
        if vistos.insert(nome.as_str()) {
            saida.push(linha_app(nome, "git", por_nome.get(nome.as_str()).copied()));
        }
    }
    for c in containers {
        let Some(nome) = c.get("name").and_then(Value::as_str) else { continue };
        if vistos.insert(nome) {
            saida.push(linha_app(nome, "docker", Some(c)));
        }
    }
    saida
}

#[cfg(test)]
mod paridade_python {
    use super::*;
    use crate::catalog::Catalog;
    use std::path::Path;

    // Os casos saem de tests/gerar_containers_casos.py: a entrada é o inspect falso, a saída é a do Python.
    #[test]
    fn containers_batem_com_o_python() {
        let fixture: Value = serde_json::from_str(include_str!("../../tests/fixtures/containers_casos.json")).unwrap();
        let cat = Catalog::load(Path::new("../app/data/catalogo.json"));
        let imagens = cat.imagens_curadas();
        let portas = cat.portas_https();
        let descricoes = cat.descricoes();
        let manuais = HashMap::new();
        let lan = fixture["lan_ip"].as_str().unwrap();
        let ctx = Contexto { ids_icone: &cat.ids_icone, imagens_curadas: &imagens, portas_https: &portas, descricoes: &descricoes, manuais: &manuais, lan_ip: lan };
        let obtido = build(fixture["entrada"].as_array().unwrap(), &ctx);
        let esperado = fixture["saida"].as_array().unwrap();
        let mut falhas = Vec::new();
        if obtido.len() != esperado.len() {
            falhas.push(format!("{} containers, esperado {}", obtido.len(), esperado.len()));
        }
        for (o, e) in obtido.iter().zip(esperado) {
            if o != e {
                falhas.push(format!("{}: obtido {o} / esperado {e}", e["name"]));
            }
        }
        assert!(falhas.is_empty(), "containers diferentes do Python:\n{}", falhas.join("\n"));
    }

    #[test]
    fn apps_batem_com_o_python() {
        let fixture: Value = serde_json::from_str(include_str!("../../tests/fixtures/apps_casos.json")).unwrap();
        let containers = fixture["containers"].as_array().unwrap();
        let pastas: Vec<String> = fixture["stacks"].as_array().unwrap().iter().map(|v| v.as_str().unwrap().to_string()).collect();
        let obtido = lista_apps(containers, &pastas);
        let esperado = fixture["saida"].as_array().unwrap();
        assert_eq!(obtido.len(), esperado.len(), "quantidade de apps");
        for (o, e) in obtido.iter().zip(esperado) {
            assert_eq!(o, e, "app {}", e["name"]);
        }
    }
}
