//! Prévia de publicação (POST /api/publish/preview): as partes do Python que faltavam no Rust —
//! `_check_host_ports`, o restante de `_check_compose` (dono das pastas, rede extra, disco baixo,
//! variáveis/Komodo e o compose editado à mão) e o retorno antecipado com erros.
//! A leitura do Docker, do disco e do Komodo fica no handler; aqui mora a regra pura, testável.

use serde_json::{json, Value};
use std::collections::BTreeSet;

fn texto(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}

/// Compose editado à mão do pedido, se houver (custom_compose não vazio, como o Python testa).
pub fn custom(corpo: &Value) -> Option<&str> {
    corpo["custom_compose"].as_str().filter(|c| !c.is_empty())
}

/// Rede das opções, com o padrão do formulário ("proxy" sem opções ou sem o campo).
pub fn rede(corpo: &Value) -> String {
    let r = texto(&corpo["options"]["network"]);
    if r.is_empty() { "proxy".into() } else { r.into() }
}

/// Rede que já existe no servidor, além da proxy (app_options.extra_network). Vazio se não houver.
pub fn rede_extra(corpo: &Value) -> String {
    if corpo["options"].is_null() {
        return String::new();
    }
    let r = rede(corpo);
    if r == "proxy" || r == "host" { String::new() } else { r }
}

/// Portas do servidor que a pessoa escolheu e precisam estar livres (_check_host_ports).
/// Vazio: compose editado à mão ou chamada antiga sem opções, que o Python não confere aqui.
/// `container_existe`: na rede do servidor o próprio app já pode estar ouvindo na porta dele.
pub fn portas_escolhidas(corpo: &Value, dominio: &str, container_existe: bool) -> Vec<i64> {
    if custom(corpo).is_some() || corpo["options"].is_null() {
        return Vec::new();
    }
    let opts = &corpo["options"];
    let mut quer: Vec<i64> = opts["ports"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter(|p| texto(&p["protocol"]).is_empty() || texto(&p["protocol"]) == "tcp")
                .filter_map(|p| p["host"].as_i64())
                .collect()
        })
        .unwrap_or_default();
    if rede(corpo) == "host" {
        if !container_existe {
            quer.push(corpo["port"].as_i64().unwrap_or(0));
        }
    } else if let Some(h) = opts["host_port"].as_i64().filter(|h| *h != 0) {
        if dominio.is_empty() {
            quer.push(h);
        }
    }
    quer
}

/// O 409 de porta escolhida com dono, na ordem em que a pessoa escolheu. None se estiverem livres.
pub fn conflito_de_portas(quer: &[i64], usadas: &BTreeSet<i64>) -> Option<String> {
    let tomadas: Vec<String> = quer.iter().filter(|p| usadas.contains(p)).map(|p| p.to_string()).collect();
    (!tomadas.is_empty()).then(|| format!("A porta {} do servidor já está em uso. Escolha outra.", tomadas.join(", ")))
}

/// Senhas digitadas agora (app_options.secrets): só os nomes importam aqui; o valor nunca sai.
/// Em branco fica a que já estiver no Komodo, então não conta como digitada.
pub fn segredos_digitados(corpo: &Value) -> BTreeSet<String> {
    corpo["options"]["env"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter(|e| e["secret"].as_bool().unwrap_or(false) && !texto(&e["value"]).is_empty())
                .map(|e| texto(&e["name"]).trim().to_string())
                .collect()
        })
        .unwrap_or_default()
}

/// Nomes com valor nas variáveis de um Stack do Komodo (app_options.filled_names).
/// Só os nomes são lidos; os valores não são guardados nem mostrados.
pub fn nomes_preenchidos(environment: &str) -> BTreeSet<String> {
    let mut achados = BTreeSet::new();
    for linha in environment.lines() {
        let linha = linha.trim_start();
        let linha = linha.strip_prefix('-').map(|r| r.trim_start()).unwrap_or(linha);
        let linha = linha.trim_start_matches(['"', '\'']);
        let Some((nome, valor)) = linha.split_once(['=', ':']) else { continue };
        let nome = nome.trim().trim_matches(['"', '\'']);
        let valido = !nome.is_empty()
            && nome.chars().next().is_some_and(|c| c.is_ascii_alphabetic() || c == '_')
            && nome.chars().all(|c| c.is_ascii_alphanumeric() || c == '_');
        if valido && !valor.trim().trim_matches(['"', '\'']).is_empty() {
            achados.insert(nome.to_string());
        }
    }
    achados
}

/// Variáveis do compose sem valor (_check_variables). Preenche `variables` em `checked` e
/// acrescenta o aviso ou erro do Komodo, na mesma ordem do Python.
/// `salvas`: None quando o Komodo não respondeu; Some(nomes) com o que já tem valor nele.
pub fn confere_variaveis(corpo: &Value, compose: &str, salvas: Option<&BTreeSet<String>>, sync_name: &str, checked: &mut Value) {
    let digitados = segredos_digitados(corpo);
    let quer: Vec<(String, bool)> = crate::compose_variaveis::variaveis_ordenadas(compose)
        .into_iter()
        .filter(|(nome, _)| !digitados.contains(nome))
        .collect();
    checked["variables"] = json!([]);
    if quer.is_empty() {
        return;
    }
    let conhecido = salvas.is_some();
    let vazio = BTreeSet::new();
    let salvas = salvas.unwrap_or(&vazio);
    let quer: Vec<(String, bool)> = quer.into_iter().filter(|(nome, _)| !salvas.contains(nome)).collect();
    let obrigatorias: Vec<&str> = quer.iter().filter(|(_, precisa)| *precisa).map(|(nome, _)| nome.as_str()).collect();
    if !obrigatorias.is_empty() && !conhecido {
        empurra(checked, "warnings", format!("O Komodo não respondeu, e não deu para conferir se {} já tem valor nele. Sem valor, a instalação falha.", obrigatorias.join(", ")));
    } else if !obrigatorias.is_empty() && !sync_name.is_empty() {
        empurra(checked, "warnings", format!("Cadastre {} no Komodo antes de publicar. Sem valor, a instalação falha.", obrigatorias.join(", ")));
        return; // o Python sai aqui: variables fica [] mesmo havendo variáveis
    } else if !obrigatorias.is_empty() {
        empurra(checked, "errors", format!("Falta o valor de {}. Sem ele, a instalação falha.", obrigatorias.join(", ")));
    }
    checked["variables"] = Value::Array(quer.iter().map(|(nome, precisa)| json!({"name": nome, "required": precisa})).collect());
}

/// Acrescenta um problema sem linha em errors ou warnings de `checked`.
pub fn empurra(checked: &mut Value, campo: &str, mensagem: String) {
    if let Some(lista) = checked[campo].as_array_mut() {
        lista.push(json!({"line": null, "message": mensagem}));
    }
}

/// Verdadeiro se `checked` já tem erro (o Python só segue conferindo sem erro).
pub fn tem_erros(checked: &Value) -> bool {
    checked["errors"].as_array().is_some_and(|e| !e.is_empty())
}

/// Aviso de disco baixo (compose_check.low_disk): menos de 3 GiB livres em "/".
pub fn disco_baixo(livre: u64) -> String {
    const GIB: u64 = 1024 * 1024 * 1024;
    if livre >= 3 * GIB {
        return String::new();
    }
    let quanto = if livre >= GIB {
        format!("{:.1} GB", livre as f64 / GIB as f64).replace('.', ",")
    } else {
        format!("{} MB", livre / (1024 * 1024))
    };
    format!("O servidor tem só {quanto} livres. A instalação pode falhar e o disco cheio para os outros apps. Libere espaço antes.")
}

/// Espaço livre em "/" (shutil.disk_usage("/").free: blocos disponíveis para quem não é root).
/// None quando o sistema não responde: aí o Python levantaria; aqui o aviso só não aparece.
pub fn livre_na_raiz() -> Option<u64> {
    let caminho = std::ffi::CString::new("/").ok()?;
    let mut st: libc::statvfs = unsafe { std::mem::zeroed() };
    if unsafe { libc::statvfs(caminho.as_ptr(), &mut st) } != 0 {
        return None;
    }
    Some(st.f_bavail as u64 * st.f_frsize as u64)
}

/// Aviso de dono das pastas de dados (_data_owner_warning). `usuario` é o do catálogo ou o que a
/// imagem declara; só número dá para conferir. `dono`: (uid, tem conteúdo) da pasta, ou None se
/// ela ainda não existe ou não dá para ler — a criação cuida dela, como no Python.
pub fn aviso_de_dono(usuario: &str, pastas_no_servidor: &[String], dono: impl Fn(&str) -> Option<(u32, bool)>) -> String {
    let usuario = usuario.trim();
    let (uid, _) = match usuario.split_once(':') {
        Some((u, g)) if !u.is_empty() && u.chars().all(|c| c.is_ascii_digit()) && !g.is_empty() && g.chars().all(|c| c.is_ascii_digit()) => (u, g),
        _ if !usuario.is_empty() && usuario.chars().all(|c| c.is_ascii_digit()) => (usuario, ""),
        _ => return String::new(),
    };
    let Ok(uid) = uid.parse::<u32>() else { return String::new() };
    let erradas: Vec<&str> = pastas_no_servidor
        .iter()
        .map(|p| p.as_str())
        .filter(|p| dono(p).is_some_and(|(d, conteudo)| d != uid && conteudo))
        .collect();
    if erradas.is_empty() {
        return String::new();
    }
    format!(
        "As pastas {} não pertencem ao usuário {usuario} que a imagem usa. O app pode não iniciar. Ajuste com: sudo chown -R {usuario} {}",
        erradas.join(", "),
        erradas.join(" ")
    )
}

/// Dono e conteúdo de uma pasta de verdade, para o aviso acima.
pub fn dono_da_pasta(caminho: &str) -> Option<(u32, bool)> {
    use std::os::unix::fs::MetadataExt;
    let meta = std::fs::metadata(caminho).ok()?;
    let conteudo = std::fs::read_dir(caminho).map(|mut d| d.next().is_some()).ok()?;
    Some((meta.uid(), conteudo))
}

/// A resposta da prévia (preview_publish): com erro na conferência, volta cedo e zera
/// data_warning, risks, images e changes; sem erro, vai tudo. `checked` entra como está —
/// inclusive `variables` só quando a conferência de variáveis rodou, como no Python.
pub fn resposta(compose: &str, checked: Value, aviso_dados: Option<Value>, riscos: Vec<String>, imagens: Vec<Value>, mudancas: Vec<String>) -> Value {
    if tem_erros(&checked) {
        let mut saida = json!({
            "compose": compose,
            "data_warning": null,
            "risks": [],
            "images": [],
            "changes": [],
        });
        mescla(&mut saida, checked);
        return saida;
    }
    let mut saida = json!({
        "compose": compose,
        "data_warning": aviso_dados,
        "risks": riscos,
        "images": imagens,
        "changes": mudancas,
    });
    mescla(&mut saida, checked);
    saida
}

fn mescla(destino: &mut Value, checked: Value) {
    if let (Some(d), Some(c)) = (destino.as_object_mut(), checked.as_object()) {
        for (k, v) in c {
            d.insert(k.clone(), v.clone());
        }
    }
}

/// Variáveis com valor no Stack do app no Komodo (komodo_setup.stack_variables), só os nomes.
/// None quando não deu para conferir: sem credencial gravada ou o Komodo não respondeu.
/// A credencial é a gravada no infra/.env, como no Python; ela nunca vai para log nem erro.
/// Criar credencial quando falta é da frente de autenticação e não acontece aqui.
pub async fn variaveis_do_komodo(http: &reqwest::Client, url: &str, app: &str) -> Option<BTreeSet<String>> {
    let valores = crate::infra_env::caminho().ok().and_then(|p| std::fs::read_to_string(p).ok()).map(|t| crate::infra_env::le_pares(&t))?;
    let chave = valores.get("KOMODO_API_KEY").cloned().unwrap_or_default();
    let segredo = valores.get("KOMODO_API_SECRET").cloned().unwrap_or_default();
    if chave.is_empty() || segredo.is_empty() {
        return None;
    }
    let base = url.trim_end_matches('/');
    let chama = |tipo: &str, params: Value| {
        http.post(format!("{base}/read/{tipo}"))
            .header("X-API-KEY", &chave)
            .header("X-API-SECRET", &segredo)
            .timeout(std::time::Duration::from_secs(15))
            .json(&params)
            .send()
    };
    let stacks: Value = chama("ListStacks", json!({})).await.ok()?.error_for_status().ok()?.json().await.ok()?;
    let stack = stacks.as_array()?.iter().find(|s| s["name"].as_str() == Some(app));
    let Some(stack) = stack else { return Some(BTreeSet::new()) };
    let id = stack["id"].as_str()?;
    let cheio: Value = chama("GetStack", json!({"stack": id})).await.ok()?.error_for_status().ok()?.json().await.ok()?;
    Some(nomes_preenchidos(cheio["config"]["environment"].as_str().unwrap_or("")))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pedido(extra: Value) -> Value {
        let mut base = json!({"app_id": "meuapp", "image": "nginx:1", "port": 8080});
        if let (Some(b), Some(e)) = (base.as_object_mut(), extra.as_object()) {
            for (k, v) in e {
                b.insert(k.clone(), v.clone());
            }
        }
        base
    }

    #[test]
    fn portas_escolhidas_seguem_o_python() {
        let usadas: BTreeSet<i64> = [80, 443, 9000].into_iter().collect();
        // Porta adicional TCP ocupada: 409 com a porta; UDP não conta.
        let c = pedido(json!({"options": {"ports": [{"host": 9000, "container": 9}, {"host": 443, "container": 9, "protocol": "udp"}]}}));
        let quer = portas_escolhidas(&c, "exemplo.test", false);
        assert_eq!(quer, vec![9000]);
        assert_eq!(conflito_de_portas(&quer, &usadas).unwrap(), "A porta 9000 do servidor já está em uso. Escolha outra.");
        // host_port só sem domínio.
        let c = pedido(json!({"options": {"host_port": 80}}));
        assert_eq!(portas_escolhidas(&c, "exemplo.test", false), Vec::<i64>::new());
        assert_eq!(portas_escolhidas(&c, "", false), vec![80]);
        // Rede do servidor: a porta do app, menos se o container já existe.
        let c = pedido(json!({"port": 80, "options": {"network": "host"}}));
        assert_eq!(portas_escolhidas(&c, "exemplo.test", false), vec![80]);
        assert_eq!(portas_escolhidas(&c, "exemplo.test", true), Vec::<i64>::new());
        // Compose editado à mão e chamada sem opções não conferem aqui.
        let c = pedido(json!({"custom_compose": "services: {}", "options": {"ports": [{"host": 80, "container": 80}]}}));
        assert_eq!(portas_escolhidas(&c, "", false), Vec::<i64>::new());
        assert_eq!(portas_escolhidas(&pedido(json!({})), "", false), Vec::<i64>::new());
        // Várias tomadas saem na ordem escolhida, numa frase só.
        assert_eq!(
            conflito_de_portas(&[443, 80], &usadas).unwrap(),
            "A porta 443, 80 do servidor já está em uso. Escolha outra."
        );
        assert_eq!(conflito_de_portas(&[1234], &usadas), None);
    }

    #[test]
    fn variaveis_seguem_o_python() {
        let compose = "services:\n  meuapp:\n    image: x\n    environment:\n      A: ${SENHA:?falta}\n      B: ${PORTA:-80}\n      C: $USUARIO\n";
        // Sem Komodo: aviso, variables com as duas (a com padrão fica fora).
        let mut checked = json!({"errors": [], "warnings": []});
        confere_variaveis(&pedido(json!({})), compose, None, "", &mut checked);
        assert_eq!(checked["warnings"][0]["message"], "O Komodo não respondeu, e não deu para conferir se SENHA já tem valor nele. Sem valor, a instalação falha.");
        assert_eq!(checked["variables"], json!([{"name": "SENHA", "required": true}, {"name": "USUARIO", "required": false}]));
        // Komodo respondeu sem a variável e sem sync: erro.
        let mut checked = json!({"errors": [], "warnings": []});
        confere_variaveis(&pedido(json!({})), compose, Some(&BTreeSet::new()), "", &mut checked);
        assert_eq!(checked["errors"][0]["message"], "Falta o valor de SENHA. Sem ele, a instalação falha.");
        // Com sync: aviso e variables zerado, como o retorno antecipado do Python.
        let mut checked = json!({"errors": [], "warnings": []});
        confere_variaveis(&pedido(json!({})), compose, Some(&BTreeSet::new()), "sync", &mut checked);
        assert_eq!(checked["warnings"][0]["message"], "Cadastre SENHA no Komodo antes de publicar. Sem valor, a instalação falha.");
        assert_eq!(checked["variables"], json!([]));
        // Já tem valor no Komodo, ou foi digitada agora: nada falta.
        let salvas: BTreeSet<String> = ["SENHA".into(), "USUARIO".into()].into_iter().collect();
        let mut checked = json!({"errors": [], "warnings": []});
        confere_variaveis(&pedido(json!({})), compose, Some(&salvas), "", &mut checked);
        assert_eq!(checked, json!({"errors": [], "warnings": [], "variables": []}));
        let c = pedido(json!({"options": {"env": [{"name": "SENHA", "value": "x", "secret": true}]}}));
        let mut checked = json!({"errors": [], "warnings": []});
        confere_variaveis(&c, compose, Some(&salvas), "", &mut checked);
        assert_eq!(checked["variables"], json!([]));
        // Sem variável nenhuma: variables [] mesmo sem consultar o Komodo.
        let mut checked = json!({"errors": [], "warnings": []});
        confere_variaveis(&pedido(json!({})), "services: {}\n", None, "", &mut checked);
        assert_eq!(checked["variables"], json!([]));
    }

    #[test]
    fn nomes_preenchidos_so_le_nomes() {
        let env = "SENHA=valor\nVAZIA=\n- OUTRA: 1\n# COMENTARIO=x\n'ASPAS'='y'\nSEM_VALOR\n";
        let nomes = nomes_preenchidos(env);
        assert_eq!(nomes, ["ASPAS", "OUTRA", "SENHA"].iter().map(|s| s.to_string()).collect::<BTreeSet<_>>());
    }

    #[test]
    fn disco_baixo_formata_como_o_python() {
        const GIB: u64 = 1024 * 1024 * 1024;
        assert_eq!(disco_baixo(3 * GIB), "");
        assert!(disco_baixo(2 * GIB + GIB / 2).contains("só 2,5 GB livres"));
        assert!(disco_baixo(500 * 1024 * 1024).contains("só 500 MB livres"));
        assert!(disco_baixo(0).contains("só 0 MB livres"));
    }

    #[test]
    fn dono_so_avisa_pasta_com_conteudo_de_outro() {
        let pastas = vec!["/srv/stacks/meuapp/dados".to_string(), "/srv/stacks/meuapp/vazia".to_string(), "/srv/stacks/meuapp/nova".to_string()];
        let dono = |p: &str| match p {
            "/srv/stacks/meuapp/dados" => Some((0, true)),
            "/srv/stacks/meuapp/vazia" => Some((0, false)),
            _ => None,
        };
        let aviso = aviso_de_dono("1000:1000", &pastas, dono);
        assert_eq!(
            aviso,
            "As pastas /srv/stacks/meuapp/dados não pertencem ao usuário 1000:1000 que a imagem usa. O app pode não iniciar. Ajuste com: sudo chown -R 1000:1000 /srv/stacks/meuapp/dados"
        );
        // Nome de usuário ou nada: não dá para conferir.
        assert_eq!(aviso_de_dono("nginx", &pastas, dono), "");
        assert_eq!(aviso_de_dono("", &pastas, dono), "");
        // Dono certo: sem aviso.
        assert_eq!(aviso_de_dono("0", &pastas, dono), "");
    }

    #[test]
    fn resposta_com_erro_zera_os_campos() {
        let checked = json!({"errors": [{"line": null, "message": "x"}], "warnings": []});
        let r = resposta("compose", checked, Some(json!({"folders": []})), vec!["risco".into()], vec![json!({"image": "x"})], vec!["mudou".into()]);
        assert_eq!(r["data_warning"], Value::Null);
        assert_eq!(r["risks"], json!([]));
        assert_eq!(r["images"], json!([]));
        assert_eq!(r["changes"], json!([]));
        assert!(r.get("variables").is_none(), "sem conferência de variáveis, a chave não existe: {r}");
        assert!(r.get("parcial").is_none() && r.get("faltam").is_none());
        let checked = json!({"errors": [], "warnings": [], "variables": []});
        let r = resposta("compose", checked, None, vec![], vec![], vec![]);
        assert_eq!(r["variables"], json!([]));
        assert_eq!(r["compose"], "compose");
    }
}
