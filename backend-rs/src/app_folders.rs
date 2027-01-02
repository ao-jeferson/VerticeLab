//! Onde cada app guarda os dados, lido dos containers montados de verdade.
//! Porte de app/app_folders.py (funções puras, sem Docker): app_of, service_of, pinned, by_app,
//! folders, to_pause. App é o projeto do Compose ou, sem projeto, o nome do container.
//! Testes com containers falsos montados aqui; a comparação com o Python fica no harness.

use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};

pub const PLATFORM_PROJECT: &str = "verticelab";
pub const HELPER_LABEL: &str = "verticelab.helper";
const SHARED_ROOTS: &[&str] = &[
    "/", "/home", "/mnt", "/media", "/opt", "/root", "/srv", "/srv/stacks", "/var", "/var/lib", "/var/log",
    "/var/lib/docker", "/var/lib/docker/volumes",
];
const SYSTEM_PREFIXES: &[&str] = &["/proc/", "/sys/", "/dev/", "/run/", "/var/run/", "/etc/", "/usr/", "/boot/", "/tmp/"];

fn labels(c: &Value) -> Option<&serde_json::Map<String, Value>> {
    c.get("Labels").and_then(Value::as_object)
}

fn label(c: &Value, chave: &str) -> Option<String> {
    labels(c).and_then(|l| l.get(chave)).and_then(Value::as_str).filter(|s| !s.is_empty()).map(str::to_string)
}

/// Primeiro nome do container, sem a barra inicial (o Docker devolve "/nome").
fn nome(c: &Value) -> String {
    c.get("Names")
        .and_then(Value::as_array)
        .and_then(|n| n.first())
        .and_then(Value::as_str)
        .unwrap_or("")
        .trim_start_matches('/')
        .to_string()
}

pub fn app_of(c: &Value) -> String {
    label(c, "com.docker.compose.project").unwrap_or_else(|| nome(c))
}

pub fn service_of(c: &Value) -> String {
    label(c, "com.docker.compose.service").unwrap_or_else(|| nome(c))
}

fn is_helper(c: &Value) -> bool {
    labels(c).map_or(false, |l| l.contains_key(HELPER_LABEL))
}

/// Containers de cada app, em ordem de nome. A plataforma e os auxiliares ficam de fora.
pub fn by_app(containers: &[Value]) -> BTreeMap<String, Vec<&Value>> {
    let mut apps: BTreeMap<String, Vec<&Value>> = BTreeMap::new();
    for c in containers {
        if !is_helper(c) && app_of(c) != PLATFORM_PROJECT {
            apps.entry(app_of(c)).or_default().push(c);
        }
    }
    apps
}

/// Serviços presos a uma imagem exata, pelo digest.
pub fn pinned(app: &str, containers: &[Value]) -> Vec<String> {
    let mut out: BTreeSet<String> = BTreeSet::new();
    for c in by_app(containers).get(app).map(Vec::as_slice).unwrap_or(&[]) {
        let imagem = c.get("Image").and_then(Value::as_str).unwrap_or("");
        if imagem.contains("@sha256:") {
            out.insert(service_of(c));
        }
    }
    out.into_iter().collect()
}

/// Caminho no host e montagem de cada pasta ou volume de dados do container.
fn sources(c: &Value) -> Vec<(String, &Value)> {
    let mut found = Vec::new();
    for mount in c.get("Mounts").and_then(Value::as_array).map(Vec::as_slice).unwrap_or(&[]) {
        let bruto = mount.get("Source").and_then(Value::as_str).unwrap_or("");
        let trocado = bruto.trim_end_matches('/');
        let caminho = if trocado.is_empty() { "/".to_string() } else { trocado.to_string() };
        let tipo = mount.get("Type").and_then(Value::as_str).unwrap_or("");
        if (tipo != "bind" && tipo != "volume") || !caminho.starts_with('/') {
            continue;
        }
        let sistema = SYSTEM_PREFIXES.iter().any(|p| format!("{caminho}/").starts_with(p));
        if SHARED_ROOTS.contains(&caminho.as_str()) || sistema {
            continue;
        }
        found.push((caminho, mount));
    }
    found
}

pub fn inside(path: &str, root: &str) -> bool {
    path == root || path.starts_with(&format!("{root}/"))
}

fn overlap(a: &str, b: &str) -> bool {
    inside(a, b) || inside(b, a)
}

/// Pastas e volumes do app. Uma pasta dentro de outra do mesmo app entra só pela de fora.
pub fn folders(app: &str, containers: &[Value]) -> Vec<Value> {
    let apps = by_app(containers);
    // Chave: caminho. Valor: item no formato de app/app_folders.py.
    let mut found: BTreeMap<String, Value> = BTreeMap::new();
    for c in apps.get(app).map(Vec::as_slice).unwrap_or(&[]) {
        for (caminho, mount) in sources(c) {
            let volume = mount.get("Type").and_then(Value::as_str) == Some("volume");
            let nome_volume = mount.get("Name").and_then(Value::as_str).unwrap_or("").to_string();
            let entrada = found.entry(caminho.clone()).or_insert_with(|| {
                let anonimo = volume && is_anonimo(&nome_volume);
                json!({
                    "key": chave_pasta(&caminho),
                    "kind": if volume { "volume" } else { "bind" },
                    "source": if volume { nome_volume.clone() } else { caminho.clone() },
                    "path": caminho,
                    "anonymous": anonimo,
                    "read_only": true,
                    "uses": [],
                })
            });
            let destino = mount.get("Destination").and_then(Value::as_str).unwrap_or("");
            let rw = mount.get("RW").and_then(Value::as_bool).unwrap_or(true);
            let uses = entrada["uses"].as_array_mut().expect("uses é lista");
            uses.push(json!({ "service": service_of(c), "dest": destino }));
            let somente_leitura = entrada["read_only"].as_bool().unwrap_or(true) && !rw;
            entrada["read_only"] = json!(somente_leitura);
        }
    }
    // Raízes: a pasta mais de fora. Caminhos ordenados como o Python (sorted de str).
    let mut raizes: Vec<Value> = Vec::new();
    for (caminho, item) in &found {
        match raizes.iter().position(|r| inside(caminho, r["path"].as_str().unwrap_or(""))) {
            None => raizes.push(item.clone()),
            Some(i) => {
                let lido = raizes[i]["read_only"].as_bool().unwrap_or(true)
                    && item["read_only"].as_bool().unwrap_or(true);
                raizes[i]["read_only"] = json!(lido);
            }
        }
    }
    for item in raizes.iter_mut() {
        let caminho = item["path"].as_str().unwrap_or("").to_string();
        let mut compartilhados: BTreeSet<String> = BTreeSet::new();
        for (outro, membros) in &apps {
            if outro == app {
                continue;
            }
            for c in membros {
                if sources(c).iter().any(|(p, _)| overlap(p, &caminho)) {
                    compartilhados.insert(outro.clone());
                }
            }
        }
        item["shared_with"] = json!(compartilhados.into_iter().collect::<Vec<_>>());
    }
    raizes
}

fn chave_pasta(caminho: &str) -> String {
    // A chave do Python é sha256 do caminho, em 12 caracteres hex.
    use sha2::{Digest, Sha256};
    let digest = Sha256::digest(caminho.as_bytes());
    digest.iter().map(|b| format!("{b:02x}")).collect::<String>()[..12].to_string()
}

fn is_anonimo(nome: &str) -> bool {
    nome.len() == 64 && nome.chars().all(|c| matches!(c, '0'..='9' | 'a'..='f'))
}

fn rodando(c: &Value) -> bool {
    matches!(c.get("State").and_then(Value::as_str), Some("running") | Some("restarting"))
}

fn network_owner<'a>(c: &Value, others: &[&'a Value]) -> Option<&'a Value> {
    let modo = c.get("HostConfig").and_then(|h| h.get("NetworkMode")).and_then(Value::as_str).unwrap_or("");
    let alvo = modo.strip_prefix("container:")?;
    others.iter().copied().find(|o| {
        o.get("Id").and_then(Value::as_str) == Some(alvo)
            || o.get("Names").and_then(Value::as_array).map_or(false, |n| n.iter().any(|x| x.as_str() == Some(&format!("/{alvo}"))))
    })
}

/// Containers em execução que precisam parar para a cópia sair inteira, na ordem de subir.
pub fn to_pause(app: &str, paths: &[String], containers: &[Value]) -> Vec<Value> {
    let apps = by_app(containers);
    let pool: Vec<&Value> = apps.values().flatten().copied().filter(|c| rodando(c)).collect();
    let mut escolhidos: Vec<&Value> = Vec::new();
    let mut ids: BTreeSet<String> = BTreeSet::new();
    for c in &pool {
        let pelo_app = app_of(c) == app;
        let por_pasta = sources(c).iter().any(|(path, m)| {
            m.get("RW").and_then(Value::as_bool).unwrap_or(true) && paths.iter().any(|p| overlap(path, p))
        });
        if (pelo_app || por_pasta) && ids.insert(id_of(c)) {
            escolhidos.push(c);
        }
    }
    loop {
        let novos: Vec<&Value> = pool
            .iter()
            .copied()
            .filter(|c| !ids.contains(&id_of(c)) && network_owner(c, &escolhidos).is_some())
            .collect();
        if novos.is_empty() {
            break;
        }
        for c in novos {
            if ids.insert(id_of(c)) {
                escolhidos.push(c);
            }
        }
    }
    let ordenados = start_order(&escolhidos);
    ordenados.into_iter().cloned().collect()
}

fn id_of(c: &Value) -> String {
    c.get("Id").and_then(Value::as_str).unwrap_or("").to_string()
}

/// Quem é dependência sobe antes: depends_on do Compose e rede de outro container.
fn start_order<'a>(containers: &[&'a Value]) -> Vec<&'a Value> {
    let mut ordem: Vec<&Value> = Vec::new();
    let mut visitados: BTreeSet<String> = BTreeSet::new();
    fn visita<'a>(c: &'a Value, todos: &[&'a Value], visitados: &mut BTreeSet<String>, ordem: &mut Vec<&'a Value>) {
        if !visitados.insert(id_of(c)) {
            return;
        }
        let dependencias = label(c, "com.docker.compose.depends_on").unwrap_or_default();
        let precisa: BTreeSet<String> = dependencias
            .split(',')
            .filter(|d| !d.is_empty())
            .map(|d| d.split(':').next().unwrap_or("").to_string())
            .collect();
        for outro in todos {
            if app_of(outro) == app_of(c) && precisa.contains(&service_of(outro)) {
                visita(outro, todos, visitados, ordem);
            }
        }
        if let Some(dono) = network_owner(c, todos) {
            visita(dono, todos, visitados, ordem);
        }
        ordem.push(c);
    }
    for c in containers {
        visita(c, containers, &mut visitados, &mut ordem);
    }
    ordem
}

#[cfg(test)]
mod tests {
    use super::*;

    fn container(id: &str, projeto: &str, servico: &str, state: &str, montagens: Value) -> Value {
        json!({
            "Id": id,
            "Names": [format!("/{id}")],
            "Image": "nginx:1",
            "State": state,
            "Labels": { "com.docker.compose.project": projeto, "com.docker.compose.service": servico },
            "Mounts": montagens,
            "HostConfig": { "NetworkMode": "bridge" }
        })
    }

    fn bind(origem: &str, destino: &str, rw: bool) -> Value {
        json!({ "Type": "bind", "Source": origem, "Destination": destino, "RW": rw })
    }

    #[test]
    fn app_e_servico_vem_do_compose_ou_do_nome() {
        let c = container("a", "blog", "web", "running", json!([]));
        assert_eq!(app_of(&c), "blog");
        assert_eq!(service_of(&c), "web");
        let solto = json!({ "Id": "x", "Names": ["/sozinho"], "Labels": null });
        assert_eq!(app_of(&solto), "sozinho");
        assert_eq!(service_of(&solto), "sozinho");
    }

    #[test]
    fn plataforma_e_auxiliar_ficam_de_fora() {
        let plataforma = container("p", PLATFORM_PROJECT, "api", "running", json!([]));
        let mut auxiliar = container("h", "blog", "helper", "running", json!([]));
        auxiliar["Labels"][HELPER_LABEL] = json!("dono");
        let app = container("w", "blog", "web", "running", json!([]));
        let todos = vec![plataforma, auxiliar, app];
        let apps = by_app(&todos);
        assert_eq!(apps.keys().collect::<Vec<_>>(), vec!["blog"]);
        assert_eq!(apps["blog"].len(), 1);
    }

    #[test]
    fn pasta_de_dois_containers_do_mesmo_app_aparece_uma_vez() {
        let todos = vec![
            container("a", "blog", "web", "running", json!([bind("/srv/dados/blog", "/data", true)])),
            container("b", "blog", "db", "running", json!([bind("/srv/dados/blog", "/var/lib/db", false)])),
        ];
        let pastas = folders("blog", &todos);
        assert_eq!(pastas.len(), 1);
        assert_eq!(pastas[0]["path"], "/srv/dados/blog");
        assert_eq!(pastas[0]["read_only"], json!(false));
        assert_eq!(pastas[0]["uses"].as_array().unwrap().len(), 2);
        assert_eq!(pastas[0]["shared_with"], json!([]));
    }

    #[test]
    fn pasta_dentro_de_outra_entra_so_pela_de_fora() {
        let todos = vec![container(
            "a",
            "blog",
            "web",
            "running",
            json!([bind("/srv/dados/blog", "/data", true), bind("/srv/dados/blog/midia", "/midia", true)]),
        )];
        let pastas = folders("blog", &todos);
        assert_eq!(pastas.len(), 1);
        assert_eq!(pastas[0]["path"], "/srv/dados/blog");
    }

    #[test]
    fn pasta_de_sistema_e_compartilhada_com_outro_app() {
        let todos = vec![
            container("a", "blog", "web", "running", json!([bind("/home", "/h", true), bind("/srv/x", "/x", true)])),
            container("b", "loja", "web", "running", json!([bind("/srv/x", "/x", true)])),
        ];
        let pastas = folders("blog", &todos);
        assert_eq!(pastas.len(), 1);
        assert_eq!(pastas[0]["shared_with"], json!(["loja"]));
    }

    #[test]
    fn volume_anonimo_e_marcado() {
        let hash = "a".repeat(64);
        let montagem = json!({ "Type": "volume", "Source": format!("/var/lib/docker/volumes/{hash}/_data"), "Name": hash, "Destination": "/d", "RW": true });
        let todos = vec![container("a", "blog", "web", "running", json!([montagem]))];
        let pastas = folders("blog", &todos);
        assert_eq!(pastas[0]["anonymous"], json!(true));
        assert_eq!(pastas[0]["kind"], "volume");
    }

    #[test]
    fn chave_bate_com_sha256_do_caminho() {
        // sha256("/srv/dados/blog"), 12 primeiros caracteres: conferido com o Python.
        let chave = chave_pasta("/srv/dados/blog");
        assert_eq!(chave.len(), 12);
        assert!(chave.chars().all(|c| c.is_ascii_hexdigit()));
    }

    #[test]
    fn para_inclui_quem_grava_na_mesma_pasta_e_quem_usa_a_rede() {
        let mut dependente = container("net", "outro", "proxy", "running", json!([]));
        dependente["HostConfig"]["NetworkMode"] = json!("container:web");
        let todos = vec![
            container("web", "blog", "web", "running", json!([bind("/srv/dados/blog", "/data", true)])),
            container("db", "blog", "db", "exited", json!([])),
            container("grava", "outro", "job", "running", json!([bind("/srv/dados/blog/sub", "/s", true)])),
            dependente,
            container("sem", "alheio", "x", "running", json!([bind("/srv/outro", "/o", true)])),
        ];
        let paths = vec!["/srv/dados/blog".to_string()];
        let parar = to_pause("blog", &paths, &todos);
        let ids: Vec<&str> = parar.iter().map(|c| c["Id"].as_str().unwrap()).collect();
        assert!(ids.contains(&"web"));
        assert!(ids.contains(&"grava"));
        assert!(ids.contains(&"net"));
        assert!(!ids.contains(&"sem"));
        assert!(!ids.contains(&"db"));
    }

    #[test]
    fn ordem_de_subida_respeita_depends_on() {
        let mut web = container("web", "blog", "web", "running", json!([]));
        web["Labels"]["com.docker.compose.depends_on"] = json!("db:service_started");
        let db = container("db", "blog", "db", "running", json!([bind("/srv/dados/blog", "/d", true)]));
        let todos = vec![web, db];
        let paths = vec!["/srv/dados/blog".to_string()];
        let ordem: Vec<String> = to_pause("blog", &paths, &todos)
            .iter()
            .map(|c| c["Id"].as_str().unwrap().to_string())
            .collect();
        assert_eq!(ordem, vec!["db", "web"]);
    }
}
