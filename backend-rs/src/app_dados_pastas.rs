//! Pastas de dados do app: limpeza, raiz por volume, pastas do compose publicado (app_data.py e _data_folders,
//! _kept_mounts e _data_root do app/main.py). Os casos saem das funções reais do Python (tests/gerar_dados_pastas_casos.py).

use regex::Regex;
use std::collections::BTreeMap;
use std::sync::OnceLock;

pub const RAIZ_STACKS: &str = "/srv/stacks";
const PASTA_VOLUME: &str = "verticelab-stacks";
const PROIBIDAS: [&str; 5] = ["/proc", "/sys", "/dev", "/run", "/var/run"];

fn caminho_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$").unwrap())
}

/// Pastas de dentro do container, sem repetição; None se alguma não servir (clean no Python levanta ValueError).
pub fn limpa(caminhos: &[String]) -> Option<Vec<String>> {
    let mut saida: Vec<String> = Vec::new();
    for bruto in caminhos {
        let p = bruto.trim().trim_end_matches('/').to_string();
        let bloqueada = PROIBIDAS.iter().any(|f| p == *f || p.starts_with(&format!("{f}/")));
        if !caminho_re().is_match(&p) || p.split('/').any(|x| x == "..") || bloqueada {
            return None;
        }
        if !saida.contains(&p) {
            saida.push(p);
        }
    }
    Some(saida)
}

/// Pasta onde os apps ficam em um volume (root_for). Vazio ou "/" é o /srv/stacks de sempre.
pub fn raiz_de(volume: &str) -> String {
    let p = volume.trim().trim_end_matches('/');
    if p.is_empty() { RAIZ_STACKS.to_string() } else { format!("{p}/{PASTA_VOLUME}") }
}

/// Pasta de dados do app, em /srv/stacks ou em outro volume (is_own).
pub fn e_do_app(host: &str, app: &str) -> bool {
    let re = Regex::new(&format!(r"^(?:{}|.+/{})/{}/", regex::escape(RAIZ_STACKS), regex::escape(PASTA_VOLUME), regex::escape(app))).unwrap();
    re.is_match(host)
}

/// Pastas de dados a criar (_data_folders). `volumes`: None usa as do catálogo (ou o padrão); `escolhidas`: pastas
/// do servidor que a pessoa escolheu, que ocupam o lugar delas.
pub fn pastas_de_dados(volumes: Option<&[String]>, do_catalogo: Option<&[String]>, escolhidas: &[String]) -> Option<Vec<String>> {
    let padrao = vec!["/data".to_string()];
    let bruto: Vec<String> = match volumes {
        Some(v) => v.to_vec(),
        None => do_catalogo.map(|c| c.to_vec()).unwrap_or(padrao),
    };
    let pastas = limpa(&bruto)?;
    let escolhidas: Vec<String> = escolhidas.iter().map(|c| c.trim().trim_end_matches('/').to_string()).collect();
    Some(pastas.into_iter().filter(|f| !escolhidas.contains(f)).collect())
}

/// Montagens do compose publicado que continuam (_kept_mounts). `escolhidas` None: sem opções, tudo fica.
pub fn montagens_mantidas(atual: &BTreeMap<String, String>, app: &str, escolhidas: Option<&[String]>) -> BTreeMap<String, String> {
    let Some(escolhidas) = escolhidas else { return atual.clone() };
    let escolhidas: Vec<String> = escolhidas.iter().map(|c| c.trim().trim_end_matches('/').to_string()).collect();
    atual.iter().filter(|(alvo, host)| e_do_app(host, app) && !escolhidas.contains(alvo)).map(|(a, h)| (a.clone(), h.clone())).collect()
}

/// Raiz dos dados (_data_root), sem a consulta aos volumes do servidor: `volumes_ok` é (montagem, pode gravar).
/// None: volume não existe ou está só para leitura.
pub fn raiz_dos_dados(instalacao: &str, dados: Option<&str>, volumes_ok: &[(String, bool)]) -> Option<String> {
    let dados = dados.unwrap_or(instalacao);
    for v in [instalacao, dados] {
        if v.is_empty() || v == "/" {
            continue;
        }
        match volumes_ok.iter().find(|(m, _)| m == v) {
            None => return None,
            Some((_, somente_leitura)) if *somente_leitura => return None,
            _ => {}
        }
    }
    Some(raiz_de(dados))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    fn strings(v: &Value) -> Vec<String> {
        serde_json::from_value(v.clone()).unwrap()
    }

    #[test]
    fn pastas_batem_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/dados_pastas_casos.json")).unwrap();
        for c in f["limpeza"].as_array().unwrap() {
            let obtido = limpa(&strings(&c["entrada"]));
            let esperado = if c["esperado"].is_null() { None } else { Some(strings(&c["esperado"])) };
            assert_eq!(obtido, esperado, "{}", c["entrada"]);
        }
        for c in f["raizes"].as_array().unwrap() {
            assert_eq!(raiz_de(c["entrada"].as_str().unwrap()), c["esperado"].as_str().unwrap());
        }
        for c in f["do_app"].as_array().unwrap() {
            assert_eq!(e_do_app(c["host"].as_str().unwrap(), c["app"].as_str().unwrap()), c["esperado"].as_bool().unwrap());
        }
        for c in f["pastas"].as_array().unwrap() {
            let volumes: Option<Vec<String>> = c["volumes"].as_array().map(|_| strings(&c["volumes"]));
            let catalogo: Option<Vec<String>> = c["catalogo"]["meuapp"]["volumes"].as_array().map(|_| strings(&c["catalogo"]["meuapp"]["volumes"]));
            let escolhidas: Vec<String> = c["pastas_escolhidas"].as_array().map(|_| strings(&c["pastas_escolhidas"])).unwrap_or_default();
            let obtido = pastas_de_dados(volumes.as_deref(), catalogo.as_deref(), &escolhidas);
            let esperado = if c["esperado"].is_null() { None } else { Some(strings(&c["esperado"])) };
            assert_eq!(obtido, esperado, "{}", c["nome"]);
        }
        for c in f["mantidas"].as_array().unwrap() {
            let atual: BTreeMap<String, String> = [
                ("/var/lib/app", "/srv/stacks/meuapp/dados"),
                ("/cache", "/mnt/d/verticelab-stacks/meuapp/c"),
                ("/pub", "/srv/dados/pub"),
            ]
            .iter()
            .map(|(a, b)| (a.to_string(), b.to_string()))
            .collect();
            let escolhidas = strings(&c["escolhidas"]);
            let escolha = if c["com_opcoes"].as_bool().unwrap() { Some(escolhidas.as_slice()) } else { None };
            let obtido = montagens_mantidas(&atual, "meuapp", escolha);
            let esperado: BTreeMap<String, String> = c["esperado"].as_object().unwrap().iter().map(|(k, v)| (k.clone(), v.as_str().unwrap().to_string())).collect();
            assert_eq!(obtido, esperado, "{}", c["nome"]);
        }
        let volumes = vec![("/mnt/d".to_string(), false), ("/mnt/so".to_string(), true)];
        for c in f["raiz_dados"].as_array().unwrap() {
            let instalacao = c["instalacao"].as_str().unwrap();
            let dados = c["dados"].as_str();
            let obtido = raiz_dos_dados(instalacao, dados, &volumes);
            assert_eq!(obtido, c["esperado"].as_str().map(String::from), "{}", c["nome"]);
        }
    }
}

/// {pasta no container: pasta no servidor}, na ordem do pedido (app_data.mounts). O que já estava montado
/// (`atual`) continua no mesmo lugar. Pasta com nome repetido ou já usada vira o caminho inteiro com traços.
pub fn montagens(app: &str, pastas: &[String], atual: &[(String, String)], raiz: &str) -> Vec<(String, String)> {
    let mut saida: Vec<(String, String)> = atual.to_vec();
    let nomes: Vec<String> = pastas.iter().map(|p| p.rsplit('/').next().unwrap_or("").trim_start_matches('.').to_string()).collect();
    for (caminho, nome) in pastas.iter().zip(nomes.iter()) {
        if saida.iter().any(|(c, _)| c == caminho) {
            continue;
        }
        let mut host = format!("{raiz}/{app}/{nome}");
        let repetido = nomes.iter().filter(|n| *n == nome).count() > 1;
        if repetido || saida.iter().any(|(_, h)| *h == host) {
            host = format!("{raiz}/{app}/{}", caminho.trim_matches('/').replace('/', "-"));
        }
        saida.push((caminho.clone(), host));
    }
    saida
}

#[cfg(test)]
mod montagens_tests {
    use super::*;

    #[test]
    fn montagens_seguem_o_python() {
        let m = montagens("meuapp", &["/var/lib/app".into()], &[], RAIZ_STACKS);
        assert_eq!(m, vec![("/var/lib/app".to_string(), "/srv/stacks/meuapp/app".to_string())]);
        let m = montagens("meuapp", &["/a/data".into(), "/b/data".into()], &[], RAIZ_STACKS);
        assert_eq!(m[0].1, "/srv/stacks/meuapp/a-data");
        assert_eq!(m[1].1, "/srv/stacks/meuapp/b-data");
        let atual = vec![("/x".to_string(), "/srv/stacks/meuapp/x".to_string())];
        assert_eq!(montagens("meuapp", &["/x".into()], &atual, RAIZ_STACKS), atual);
    }
}
