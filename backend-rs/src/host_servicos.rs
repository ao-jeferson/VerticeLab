//! Leituras de serviços do host e de espaço do Docker, iguais a app/host_admin.py.
//! Os testes usam tests/fixtures/host_servicos_docker_casos.json, gerado pelo Python.
//! As rotas ainda não estão ligadas: o Python segue atendendo até a paridade do CI.
use serde_json::{json, Value};

/// Mesmo NO_RESTART de app/host_admin.py.
pub const NAO_REINICIAR: &[&str] = &[
    "docker.", "containerd.", "dbus", "systemd-", "networking.", "NetworkManager", "wpa_supplicant",
    "ifup@", "getty@", "serial-getty@", "console-getty.", "user@", "verticelab-update.",
];

/// Igual a str.split(None, 4) do Python: até 4 campos separados por espaço; o resto vem sem espaço inicial.
fn divide_cinco(linha: &str) -> Vec<&str> {
    let mut campos = Vec::new();
    let mut resto = linha.trim_start();
    while !resto.is_empty() && campos.len() < 4 {
        let fim = resto.find(char::is_whitespace).unwrap_or(resto.len());
        campos.push(&resto[..fim]);
        resto = resto[fim..].trim_start();
    }
    if !resto.is_empty() {
        campos.push(resto);
    }
    campos
}

/// Mesmo SERVICES_SCRIPT de app/host_admin.py: serviços em execução ou com falha, mais timers com falha.
pub const SCRIPT_SERVICOS: &str = "
LC_ALL=C systemctl list-units --type=service --state=running,failed --plain --no-legend --no-pager
LC_ALL=C systemctl list-units --type=timer --state=failed --plain --no-legend --no-pager
exit 0
";

/// Mesmo LOGS_SCRIPT de app/host_admin.py: journalctl com os argumentos vindos de fora.
pub const SCRIPT_LOGS: &str = "exec journalctl -o short-iso --no-pager -n 200 \"$@\"";

/// Mesmo UNIT_RE de app/host_admin.py, com fullmatch (âncoras aqui).
pub fn unidade_valida(unidade: &str) -> bool {
    regex::Regex::new(r"^[A-Za-z0-9_][A-Za-z0-9_@.:\\-]{0,200}\.service$")
        .map(|re| re.is_match(unidade))
        .unwrap_or(false)
}

/// Igual a host_admin.services: a linha do systemctl vira um serviço, depois ordenado (falhas primeiro, nome sem caixa).
pub fn servicos(saida: &str, nao_reiniciar: &[&str]) -> Vec<Value> {
    let mut itens: Vec<Value> = Vec::new();
    for linha in saida.lines() {
        let campos = divide_cinco(linha);
        if campos.len() >= 4 {
            let nome = campos[0];
            let estado = campos[2];
            let descricao = if campos.len() > 4 { campos[4] } else { "" };
            let reiniciavel = nome.ends_with(".service") && !nao_reiniciar.iter().any(|p| nome.starts_with(p));
            itens.push(json!({
                "name": nome,
                "state": estado,
                "description": descricao,
                "restartable": reiniciavel,
            }));
        }
    }
    itens.sort_by(|a, b| {
        let fa = a["state"] != "failed";
        let fb = b["state"] != "failed";
        fa.cmp(&fb).then_with(|| {
            a["name"].as_str().unwrap_or("").to_lowercase().cmp(&b["name"].as_str().unwrap_or("").to_lowercase())
        })
    });
    itens
}

fn inteiro(v: &Value, chave: &str) -> i64 {
    v.get(chave).and_then(|x| x.as_i64()).unwrap_or(0)
}

/// Igual a host_admin.docker_usage a partir da resposta de /system/df.
pub fn uso_docker(usage: &Value) -> Value {
    let imagens: Vec<&Value> = usage["Images"].as_array().map(|a| a.iter().collect()).unwrap_or_default();
    let sem_uso: Vec<&Value> = imagens.iter().copied().filter(|i| inteiro(i, "Containers") == 0).collect();
    let cache: Vec<&Value> = usage["BuildCache"]
        .as_array()
        .map(|a| a.iter().filter(|c| !c["InUse"].as_bool().unwrap_or(false)).collect())
        .unwrap_or_default();

    let proprio = |i: &Value| -> i64 { (inteiro(i, "Size") - inteiro(i, "SharedSize").max(0)).max(0) };
    let pendurada = |i: &Value| -> bool {
        let tags = i["RepoTags"].as_array().cloned().unwrap_or_default();
        !tags.iter().any(|t| t.as_str() != Some("<none>:<none>"))
    };

    let mut contagem = 0i64;
    let mut tamanho = 0i64;
    for i in sem_uso.iter().filter(|i| pendurada(i)) {
        contagem += 1;
        tamanho += proprio(i);
    }
    let mut nao_penduradas: Vec<(String, i64)> = sem_uso
        .iter()
        .filter(|i| !pendurada(i))
        .map(|i| (i["RepoTags"][0].as_str().unwrap_or("").to_string(), proprio(i)))
        .collect();
    // sort_by é estável, igual ao sorted() do Python com key=-size.
    nao_penduradas.sort_by(|a, b| b.1.cmp(&a.1));
    let cache_total: i64 = cache
        .iter()
        .filter(|c| !c["Shared"].as_bool().unwrap_or(false))
        .map(|c| inteiro(c, "Size"))
        .sum();

    json!({
        "total": inteiro(usage, "LayersSize"),
        "leftovers": {"count": contagem, "size": tamanho},
        "unused": nao_penduradas.into_iter().map(|(n, s)| json!({"name": n, "size": s})).collect::<Vec<_>>(),
        "cache": cache_total,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Value {
        let texto = include_str!("../../tests/fixtures/host_servicos_docker_casos.json");
        serde_json::from_str(texto).expect("fixture inválido")
    }

    #[test]
    fn unidade_aceita_e_recusa_como_o_python() {
        assert!(unidade_valida("nginx.service"));
        assert!(unidade_valida("a@b.service"));
        assert!(!unidade_valida("nginx"));
        assert!(!unidade_valida("nginx.service; rm"));
        assert!(!unidade_valida(".service"));
        assert!(!unidade_valida("nginx.service\n"));
    }

    #[test]
    fn servicos_batem_com_o_python() {
        let f = fixture();
        let saida = f["services"]["saida"].as_str().unwrap();
        let rust = servicos(saida, NAO_REINICIAR);
        assert_eq!(Value::Array(rust), f["services"]["resultado"]);
    }

    #[test]
    fn uso_do_docker_bate_com_o_python() {
        let f = fixture();
        assert_eq!(uso_docker(&f["docker"]["usage"]), f["docker"]["resultado"]);
    }
}
