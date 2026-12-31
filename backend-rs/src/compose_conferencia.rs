//! compose_check.check: sintaxe (com a mensagem do PyYAML traduzida), regras estruturais e,
//! sem erro estrutural, o erro do Docker Compose.
//! Os casos saem de tests/gerar_compose_check_casos.py, que roda o Python sem o Docker.

use regex::Regex;
use serde_json::{json, Value};
use std::sync::OnceLock;

fn problema(mensagem: String, linha: Option<usize>) -> Value {
    json!({"line": linha, "message": mensagem})
}

/// Número da primeira linha com a chave (como _line no Python), ou None.
fn linha_de(texto: &str, chave: &str) -> Option<usize> {
    let re = Regex::new(&format!(r#"^\s*["']?{}["']?\s*:"#, regex::escape(chave))).ok()?;
    texto.lines().position(|l| re.is_match(l)).map(|i| i + 1)
}

/// Verdadeiro para o que o Python considera verdadeiro (not not x).
fn verdadeiro(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|x| x != 0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

/// Nomes dos serviços na ordem do arquivo, como o dict do Python (o JSON ordena as chaves).
pub fn servicos_na_ordem(texto: &str) -> Vec<String> {
    let Ok(raiz) = serde_yaml_ng::from_str::<serde_yaml_ng::Value>(texto) else { return Vec::new() };
    let Some(servicos) = raiz.get("services").and_then(serde_yaml_ng::Value::as_mapping) else { return Vec::new() };
    servicos.keys().filter_map(|k| k.as_str().map(String::from)).collect()
}

/// Origem e destino de uma montagem, como app_options.mount.
fn montagem(item: &Value) -> (String, String) {
    if let Value::Object(o) = item {
        let texto = |k: &str| match o.get(k) {
            None | Some(Value::Null) => String::new(),
            Some(Value::String(s)) => s.clone(),
            Some(outro) => outro.to_string(),
        };
        return (texto("source"), texto("target"));
    }
    let texto = match item {
        Value::String(s) => s.clone(),
        outro => outro.to_string(),
    };
    let partes: Vec<&str> = texto.split(':').collect();
    if partes.len() > 1 {
        (partes[0].to_string(), partes[1].to_string())
    } else {
        (String::new(), partes[0].to_string())
    }
}

/// {errors, warnings} do compose. `erro_compose` é o que o Docker Compose disse ("" se aceitou ou não rodou).
/// YAML inválido vira um erro só, com a mensagem e a linha que o PyYAML daria (_syntax no Python).
pub fn conferir(texto: &str, app_id: &str, erro_compose: &str) -> Value {
    let mut erros: Vec<Value> = Vec::new();
    let mut avisos: Vec<Value> = Vec::new();
    let raiz: Value = match serde_yaml_ng::from_str(texto) {
        Ok(v) => v,
        Err(e) => {
            erros.push(erro_de_sintaxe(texto, &e));
            return json!({"errors": erros, "warnings": avisos});
        }
    };
    // O PyYAML recusa chave repetida e tag desconhecida na construção, depois de ler a sintaxe
    // inteira; o serde aceita. Sem isso o compose passaria aqui e falharia no Python.
    if let Some(erro) = erro_de_construcao(texto) {
        erros.push(erro);
        return json!({"errors": erros, "warnings": avisos});
    }
    let servicos = raiz.get("services").and_then(Value::as_object).filter(|m| !m.is_empty());
    let Some(servicos) = servicos else {
        erros.push(problema("Falta a seção services, com pelo menos um serviço.".into(), linha_de(texto, "services")));
        return json!({"errors": erros, "warnings": avisos});
    };
    let ordem = servicos_na_ordem(texto);
    let nomes: Vec<&String> = if ordem.len() == servicos.len() { ordem.iter().collect() } else { servicos.keys().collect() };
    for nome in &nomes {
        let servico = &servicos[*nome];
        match servico.as_object() {
            None => erros.push(problema(format!("O serviço {nome} está vazio ou com o recuo errado."), linha_de(texto, nome))),
            Some(o) if !verdadeiro(o.get("image")) => erros.push(problema(
                format!("O serviço {nome} não tem image. O painel instala só imagens prontas."),
                linha_de(texto, nome),
            )),
            _ => {}
        }
    }
    match servicos.get(app_id) {
        None => erros.push(problema(
            format!("Um dos serviços precisa se chamar {app_id}: é por esse nome que o painel controla o app."),
            linha_de(texto, "services"),
        )),
        Some(s) => {
            if let Some(o) = s.as_object() {
                if o.get("container_name").and_then(Value::as_str) != Some(app_id) {
                    erros.push(problema(format!("O serviço {app_id} precisa de container_name: {app_id}."), linha_de(texto, app_id)));
                }
            }
        }
    }
    if !erros.is_empty() {
        return json!({"errors": erros, "warnings": avisos});
    }
    if !erro_compose.is_empty() {
        erros.push(problema(format!("O Docker Compose recusou o arquivo: {erro_compose}"), None));
        return json!({"errors": erros, "warnings": avisos});
    }
    for nome in &nomes {
        let servico = &servicos[*nome];
        let volumes = servico.get("volumes").and_then(Value::as_array).cloned().unwrap_or_default();
        for item in &volumes {
            let (origem, destino) = montagem(item);
            if !origem.starts_with('/') {
                avisos.push(problema(
                    format!("{nome}: {destino} não usa uma pasta do servidor em /srv/stacks/{app_id}, e fica fora do backup."),
                    None,
                ));
            }
        }
    }
    json!({"errors": erros, "warnings": avisos})
}

/// As mensagens conhecidas do PyYAML viram português (_syntax); o resto vai como ele escreveu.
fn traduz(problem: &str) -> String {
    let conhecido = match problem {
        "mapping values are not allowed here" => "há um “:” fora do lugar, ou falta recuo nesta linha",
        "found character '\\t' that cannot start any token" => "use espaços no recuo, não tabulação",
        "could not find expected ':'" => "falta “:” depois do nome",
        "expected <block end>, but found '<block mapping start>'" => "o recuo não combina com as linhas acima",
        "expected <block end>, but found '-'" => "o recuo do item “-” não combina com as linhas acima",
        "found unexpected end of stream" => "uma aspa ou um bloco não fecha",
        outro => outro,
    };
    format!("YAML inválido: {conhecido}")
}

/// Caractere na posição do erro, como o PyYAML o nomeia ('\t', '\n' ou o próprio).
fn caractere_em(texto: &str, indice: usize) -> String {
    match texto[indice..].chars().next() {
        None => "<stream end>".into(),
        Some('\t') => "\\t".into(),
        Some('\n') => "\\n".into(),
        Some(c) => c.to_string(),
    }
}

/// O erro do serde traduzido para o `problem` e a linha do PyYAML.
/// As duas bibliotecas leem o mesmo YAML 1.1; o que muda é o nome do problema.
fn erro_de_sintaxe(texto: &str, erro: &serde_yaml_ng::Error) -> Value {
    let mensagem = erro.to_string();
    let (linha, coluna, indice) = erro.location().map(|l| (l.line(), l.column(), l.index())).unwrap_or((0, 0, 0));
    // No fim do arquivo sem quebra de linha, o PyYAML fica na última linha; o serde avança uma.
    let linha = if indice >= texto.len() && !texto.ends_with('\n') && linha > 1 { linha - 1 } else { linha };
    let linha = (linha > 0).then_some(linha);
    let resto_da_linha = texto[indice..].lines().next().unwrap_or("");
    let problem = if mensagem.starts_with("mapping values are not allowed") {
        "mapping values are not allowed here".into()
    } else if mensagem.starts_with("found character that cannot start any token") {
        format!("found character '{}' that cannot start any token", caractere_em(texto, indice))
    } else if mensagem.starts_with("found unexpected end of stream") {
        "found unexpected end of stream".into()
    } else if mensagem.starts_with("could not find expected ':'") {
        "could not find expected ':'".into()
    } else if mensagem.starts_with("did not find expected key") {
        // Recuo que não fecha o mapa: o PyYAML nomeia o token que achou no lugar.
        let achado: &str = if resto_da_linha.starts_with('-') && coluna <= 1 {
            "-"
        } else if resto_da_linha.starts_with('-') {
            "<block sequence start>"
        } else if resto_da_linha.starts_with(':') {
            ":"
        } else if resto_da_linha.contains(": ") || resto_da_linha.trim_end().ends_with(':') {
            "<block mapping start>"
        } else {
            "<scalar>"
        };
        format!("expected <block end>, but found '{achado}'")
    } else if mensagem.starts_with("did not find expected '-' indicator") {
        if resto_da_linha.starts_with('-') {
            "expected <block end>, but found '<block sequence start>'".into()
        } else {
            "expected <block end>, but found '?'".into()
        }
    } else if mensagem.starts_with("did not find expected node content") {
        format!("expected the node content, but found '{}'", caractere_em(texto, indice))
    } else if mensagem.starts_with("did not find expected ',' or '}'") {
        format!("expected ',' or '}}', but got '{}'", caractere_em(texto, indice))
    } else if mensagem.starts_with("did not find expected ',' or ']'") {
        format!("expected ',' or ']', but got '{}'", caractere_em(texto, indice))
    } else if mensagem.starts_with("unknown anchor") {
        let nome: String = texto[indice..].trim_start_matches('*').chars().take_while(|c| c.is_ascii_alphanumeric() || *c == '_' || *c == '-').collect();
        format!("found undefined alias '{nome}'")
    } else if mensagem.starts_with("found incompatible YAML document") {
        "found incompatible YAML document (version 1.* is required)".into()
    } else if mensagem.contains("more than one document") {
        // O segundo documento começa no --- depois do conteúdo; se o arquivo abre
        // com ---, é o segundo --- que marca o documento a mais.
        let marcas: Vec<usize> = texto
            .lines()
            .enumerate()
            .filter(|(_, l)| l.trim() == "---" || l.starts_with("--- "))
            .map(|(i, _)| i + 1)
            .collect();
        let segunda = if marcas.first() == Some(&1) { marcas.get(1).copied() } else { marcas.first().copied() };
        return problema(traduz("but found another document"), segunda);
    } else if mensagem.starts_with("found unknown escape character") {
        format!("found unknown escape character '{}'", caractere_em(texto, indice + 1))
    } else if mensagem.starts_with("did not find expected alphabetic or numeric character") {
        format!("expected alphabetic or numeric character, but found '{}'", caractere_em(texto, indice))
    } else if mensagem.contains("invalid type: enum") {
        // Tag local (!nome): o SafeLoader não tem construtor para ela.
        let tag: String = texto[indice..].chars().take_while(|c| !c.is_whitespace()).collect();
        format!("could not determine a constructor for the tag '{tag}'")
    } else {
        // Sem tradução conhecida: a primeira parte da mensagem, sem a posição.
        mensagem.split(" at line ").next().unwrap_or("arquivo inválido").to_string()
    };
    problema(traduz(&problem), linha)
}

/// Tags que o SafeLoader conhece (as do YAML 1.1 que ele constrói).
const TAGS_CONHECIDAS: [&str; 16] = [
    "str", "int", "float", "bool", "null", "seq", "map", "set", "omap", "pairs", "timestamp", "binary", "merge", "value", "yaml", "python/none",
];

fn re_tag() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"!!([A-Za-z][A-Za-z0-9/-]*)|!<([^>\s]+)>").unwrap())
}

fn re_ancora() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"(?:^|[\s:\[{,])&([A-Za-z0-9_-]+)").unwrap())
}

/// Erros que só aparecem na construção do PyYAML: chave repetida, tag desconhecida e
/// âncora repetida. A sintaxe já passou; aqui a leitura é pelo texto, fora de aspas e comentários.
fn erro_de_construcao(texto: &str) -> Option<Value> {
    if let Some((chave, ocorrencia)) = chave_repetida(texto) {
        return Some(problema(traduz(&format!("a chave {chave} aparece duas vezes")), linha_da_chave(texto, &chave, ocorrencia)));
    }
    let limpo = sem_aspas_e_comentarios(texto);
    for cap in re_tag().captures_iter(&limpo) {
        let (tag, nome) = match (cap.get(1), cap.get(2)) {
            (Some(m), _) if !TAGS_CONHECIDAS.contains(&m.as_str()) => (format!("tag:yaml.org,2002:{}", m.as_str()), m),
            (_, Some(m)) => (m.as_str().to_string(), m),
            _ => continue,
        };
        let linha = limpo[..nome.start()].matches('\n').count() + 1;
        return Some(problema(traduz(&format!("could not determine a constructor for the tag '{tag}'")), Some(linha)));
    }
    let mut vistas: Vec<&str> = Vec::new();
    for cap in re_ancora().captures_iter(&limpo) {
        let nome = cap.get(1).unwrap();
        if vistas.contains(&nome.as_str()) {
            let linha = limpo[..nome.start()].matches('\n').count() + 1;
            return Some(problema(traduz("second occurrence"), Some(linha)));
        }
        vistas.push(nome.as_str());
    }
    None
}

/// Troca o conteúdo de aspas e comentários por espaços, mantendo linhas e colunas,
/// para a leitura de tags e âncoras não achar o que é texto do compose.
fn sem_aspas_e_comentarios(texto: &str) -> String {
    let mut saida = String::with_capacity(texto.len());
    let mut aspas: Option<char> = None;
    let mut comentario = false;
    let mut anterior = '\0';
    for c in texto.chars() {
        if c == '\n' {
            aspas = None;
            comentario = false;
            saida.push(c);
        } else if comentario {
            saida.push(' ');
        } else if let Some(q) = aspas {
            if c == q && anterior != '\\' {
                aspas = None;
                saida.push(c);
            } else {
                saida.push(' ');
            }
        } else if c == '"' || c == '\'' {
            aspas = Some(c);
            saida.push(c);
        } else if c == '#' && (anterior.is_whitespace() || anterior == '\0') {
            comentario = true;
            saida.push(' ');
        } else {
            saida.push(c);
        }
        anterior = c;
    }
    saida
}

/// A primeira chave repetida dentro do mesmo mapa, com quantas vezes ela já apareceu
/// como chave no arquivo (para achar a linha). O `<<` da mescla pode repetir, como no Python.
fn chave_repetida(texto: &str) -> Option<(String, usize)> {
    use serde::de::{self, Deserialize, IgnoredAny, MapAccess, SeqAccess, Visitor};
    use std::collections::HashMap;
    use std::fmt;

    struct Conferidor {
        // Pilha de mapas abertos: as chaves de cada um.
        pilha: Vec<Vec<String>>,
        contagem: HashMap<String, usize>,
        repetida: Option<(String, usize)>,
    }
    impl<'de> Visitor<'de> for &mut Conferidor {
        type Value = ();
        fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
            f.write_str("qualquer valor")
        }
        fn visit_map<A: MapAccess<'de>>(self, mut mapa: A) -> Result<(), A::Error> {
            self.pilha.push(Vec::new());
            while let Some(chave) = mapa.next_key::<Chave>()? {
                let nome = chave.0;
                let ocorrencia = {
                    let n = self.contagem.entry(nome.clone()).or_insert(0);
                    *n += 1;
                    *n
                };
                if nome != "<<" && self.pilha.last().is_some_and(|m| m.contains(&nome)) && self.repetida.is_none() {
                    self.repetida = Some((nome.clone(), ocorrencia));
                }
                if let Some(topo) = self.pilha.last_mut() {
                    topo.push(nome);
                }
                mapa.next_value_seed(Semente(self))?;
            }
            self.pilha.pop();
            Ok(())
        }
        fn visit_seq<A: SeqAccess<'de>>(self, mut lista: A) -> Result<(), A::Error> {
            while lista.next_element_seed(Semente(self))?.is_some() {}
            Ok(())
        }
        fn visit_str<E: de::Error>(self, _v: &str) -> Result<(), E> {
            Ok(())
        }
        fn visit_i64<E: de::Error>(self, _v: i64) -> Result<(), E> {
            Ok(())
        }
        fn visit_u64<E: de::Error>(self, _v: u64) -> Result<(), E> {
            Ok(())
        }
        fn visit_f64<E: de::Error>(self, _v: f64) -> Result<(), E> {
            Ok(())
        }
        fn visit_bool<E: de::Error>(self, _v: bool) -> Result<(), E> {
            Ok(())
        }
        fn visit_none<E: de::Error>(self) -> Result<(), E> {
            Ok(())
        }
        fn visit_unit<E: de::Error>(self) -> Result<(), E> {
            Ok(())
        }
    }
    struct Semente<'a>(&'a mut Conferidor);
    impl<'de> de::DeserializeSeed<'de> for Semente<'_> {
        type Value = ();
        fn deserialize<D: de::Deserializer<'de>>(self, d: D) -> Result<(), D::Error> {
            d.deserialize_any(self.0)
        }
    }
    // A chave como o PyYAML a vê: o texto do escalar, sem o tipo.
    struct Chave(String);
    impl<'de> Deserialize<'de> for Chave {
        fn deserialize<D: de::Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
            struct V;
            impl<'de> Visitor<'de> for V {
                type Value = Chave;
                fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                    f.write_str("uma chave")
                }
                fn visit_str<E: de::Error>(self, v: &str) -> Result<Chave, E> {
                    Ok(Chave(v.into()))
                }
                fn visit_i64<E: de::Error>(self, v: i64) -> Result<Chave, E> {
                    Ok(Chave(v.to_string()))
                }
                fn visit_u64<E: de::Error>(self, v: u64) -> Result<Chave, E> {
                    Ok(Chave(v.to_string()))
                }
                fn visit_f64<E: de::Error>(self, v: f64) -> Result<Chave, E> {
                    Ok(Chave(v.to_string()))
                }
                fn visit_bool<E: de::Error>(self, v: bool) -> Result<Chave, E> {
                    Ok(Chave(v.to_string()))
                }
                fn visit_none<E: de::Error>(self) -> Result<Chave, E> {
                    Ok(Chave("null".into()))
                }
                fn visit_unit<E: de::Error>(self) -> Result<Chave, E> {
                    Ok(Chave("null".into()))
                }
                fn visit_map<A: MapAccess<'de>>(self, mut m: A) -> Result<Chave, A::Error> {
                    while m.next_entry::<IgnoredAny, IgnoredAny>()?.is_some() {}
                    Ok(Chave(String::new()))
                }
                fn visit_seq<A: SeqAccess<'de>>(self, mut s: A) -> Result<Chave, A::Error> {
                    while s.next_element::<IgnoredAny>()?.is_some() {}
                    Ok(Chave(String::new()))
                }
            }
            d.deserialize_any(V)
        }
    }
    let mut conferidor = Conferidor { pilha: Vec::new(), contagem: HashMap::new(), repetida: None };
    let de = serde_yaml_ng::Deserializer::from_str(texto);
    let _ = serde::de::DeserializeSeed::deserialize(Semente(&mut conferidor), de);
    conferidor.repetida
}

/// A linha da enésima ocorrência da chave como chave no texto (bloco ou fluxo).
fn linha_da_chave(texto: &str, chave: &str, ocorrencia: usize) -> Option<usize> {
    let re = Regex::new(&format!(r#"(?:^|[\s{{,])["']?{}["']?\s*:"# , regex::escape(chave))).ok()?;
    let mut vistas = 0;
    for (i, linha) in texto.lines().enumerate() {
        vistas += re.find_iter(linha).count();
        if vistas >= ocorrencia {
            return Some(i + 1);
        }
    }
    linha_de(texto, chave)
}

/// O que o Docker Compose diz do arquivo (_compose_error): roda `docker compose config` no auxiliar, pela entrada padrão.
/// "" se aceitou, se o comando não existe no painel ou se não rodou (como no Python).
pub async fn erro_do_compose(docker: &bollard::Docker, texto: &str) -> String {
    let Ok(imagem) = crate::auxiliar_host::imagem_do_painel(docker).await else { return String::new() };
    let cfg = json!({
        "network_mode": "none",
        "read_only": true,
        "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges"],
        "entrypoint": ["sh", "-c"],
        "command": ["docker compose -p conferencia -f - config --quiet --no-interpolate"],
    });
    let Ok(saida) = crate::auxiliar_host::roda_com_entrada(docker, &imagem, &cfg, texto, std::time::Duration::from_secs(15)).await else {
        return String::new();
    };
    if saida.codigo == 0 || saida.stderr.contains("not a docker command") || saida.stderr.contains("unknown shorthand flag") {
        return String::new();
    }
    let ultima = saida.stderr.trim().lines().last().unwrap_or("");
    ultima.chars().take(300).collect()
}

/// compose_check.check inteiro: o Docker Compose só é chamado sem erro estrutural, como no
/// Python (que devolve os erros estruturais antes de rodar `_compose_error`). Sem cliente
/// Docker o erro é "" e ficam só as regras estruturais, também como no Python.
pub async fn conferir_com_docker(docker: Option<&bollard::Docker>, texto: &str, app_id: &str) -> Value {
    let estrutural = conferir(texto, app_id, "");
    if !estrutural["errors"].as_array().is_some_and(|e| e.is_empty()) {
        return estrutural;
    }
    let erro = match docker {
        Some(d) => erro_do_compose(d, texto).await,
        None => String::new(),
    };
    conferir(texto, app_id, &erro)
}

/// Imagens distintas dos serviços, na ordem do arquivo (images no Python).
pub fn imagens(texto: &str) -> Vec<String> {
    let Ok(raiz) = serde_yaml_ng::from_str::<Value>(texto) else { return Vec::new() };
    let servicos = raiz.get("services").and_then(Value::as_object).cloned().unwrap_or_default();
    let ordem = servicos_na_ordem(texto);
    let nomes: Vec<&String> = if ordem.len() == servicos.len() { ordem.iter().collect() } else { servicos.keys().collect() };
    let mut vistas: Vec<String> = Vec::new();
    for nome in nomes {
        let servico = &servicos[nome];
        if !servico.is_object() {
            continue;
        }
        let imagem = servico.get("image");
        if !verdadeiro(imagem) {
            continue;
        }
        let texto = match imagem.unwrap() {
            Value::String(s) => s.clone(),
            outro => outro.to_string(),
        };
        if !vistas.contains(&texto) {
            vistas.push(texto);
        }
    }
    vistas
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn regras_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/compose_check_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in casos {
            let obtido = conferir(caso["entrada"].as_str().unwrap(), caso["app"].as_str().unwrap(), "");
            if obtido != caso["esperado"] {
                falhas.push(format!("{}\n  obtido:   {obtido}\n  esperado: {}", caso["entrada"], caso["esperado"]));
            }
        }
        assert!(falhas.is_empty(), "divergências:\n{}", falhas.join("\n"));
    }

    #[tokio::test]
    async fn docker_so_sem_erro_estrutural_e_sem_cliente_fica_o_estrutural() {
        // Erro estrutural (sem image): devolve o estrutural, sem precisar do Docker.
        let ruim = "services:\n  meuapp:\n    container_name: meuapp\n";
        let obtido = conferir_com_docker(None, ruim, "meuapp").await;
        assert_eq!(obtido, conferir(ruim, "meuapp", ""));
        assert!(!obtido["errors"].as_array().unwrap().is_empty());
        // Sem erro estrutural e sem cliente: erro do Compose é "", avisos estruturais ficam.
        let bom = "services:\n  meuapp:\n    image: nginx:1\n    container_name: meuapp\n    volumes:\n      - dados:/data\n";
        let obtido = conferir_com_docker(None, bom, "meuapp").await;
        assert_eq!(obtido, conferir(bom, "meuapp", ""));
        assert!(obtido["errors"].as_array().unwrap().is_empty());
        assert_eq!(obtido["warnings"].as_array().unwrap().len(), 1);
        // YAML inválido: o erro de sintaxe, sem consultar o Docker.
        let obtido = conferir_com_docker(None, "services: [", "meuapp").await;
        assert_eq!(obtido["errors"][0]["message"], "YAML inválido: expected the node content, but found '<stream end>'");
        assert_eq!(obtido["errors"][0]["line"], 1);
    }

    #[test]
    fn imagens_batem_com_o_python() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/imagens_compose_casos.json")).unwrap();
        for caso in casos {
            let obtido: Vec<String> = imagens(caso["entrada"].as_str().unwrap());
            let esperado: Vec<String> = serde_json::from_value(caso["esperado"].clone()).unwrap();
            assert_eq!(obtido, esperado, "{}", caso["entrada"]);
        }
        // Ordem do arquivo, não alfabética.
        let texto = "services:\n  zeta:\n    image: z:1\n  meuapp:\n    image: a:1\n    container_name: meuapp\n";
        assert_eq!(imagens(texto), vec!["z:1", "a:1"]);
    }
}
