//! Diagnóstico do app (app/app_diagnosis.py::diagnose): parte pura, com os fatos já lidos.
//! A coleta (gather, probe_port e Traefik) e o overview de atualização vêm depois, em outro commit.

use serde_json::{json, Value};

const RESTART_LOOP: i64 = 3;
const MEMORY_PRESSURE: f64 = 90.0;
const CPU_PRESSURE: f64 = 90.0;

fn nav(alvo: &str, rotulo: &str) -> Value {
    json!({"kind": "navigate", "target": alvo, "label": rotulo, "risk": "safe", "confirm": false})
}

fn api(acao: &str, rotulo: &str, risco: &str) -> Value {
    json!({"kind": "api", "action": acao, "label": rotulo, "risk": risco, "confirm": risco != "safe"})
}

fn logs() -> Value {
    nav("logs", "Ver logs")
}

fn recriar() -> Value {
    json!({"kind": "navigate", "target": "geral", "label": "Recriar pela aba Geral", "risk": "destructive", "confirm": true})
}

fn acoes_de(id: &str) -> Vec<Value> {
    match id {
        "missing" => vec![recriar(), nav("loja", "Instalar pela Loja")],
        "stopped" => vec![logs(), api("start", "Iniciar o app", "medium")],
        "never_started" => vec![logs(), api("start", "Iniciar o app", "medium")],
        "paused" => vec![api("unpause", "Retomar o app", "medium")],
        "restart_loop" => vec![logs(), nav("yaml", "Conferir o YAML"), api("restart", "Reiniciar mesmo assim", "destructive")],
        "unhealthy" => vec![logs(), api("restart", "Reiniciar o app", "destructive")],
        "port_closed" => vec![logs(), api("restart", "Reiniciar o app", "destructive")],
        "route_missing" => vec![recriar()],
        "route_unreachable" => vec![logs(), nav("acesso", "Conferir o acesso"), api("restart", "Reiniciar o app", "destructive")],
        "route_404" => vec![recriar()],
        "route_error" => vec![logs(), nav("acesso", "Conferir o acesso")],
        "oom" => vec![logs(), nav("yaml", "Ajustar memória no YAML"), api("start", "Iniciar de novo", "medium")],
        "memory_pressure" => vec![nav("graficos", "Ver gráficos"), nav("yaml", "Ajustar memória no YAML")],
        "cpu_pressure" => vec![nav("graficos", "Ver gráficos"), logs()],
        "no_network" => vec![recriar()],
        "dependency_down" => vec![logs(), api("start", "Iniciar os containers do app", "medium")],
        "volume_readonly" => vec![nav("yaml", "Conferir volumes no YAML"), recriar()],
        "update" => vec![nav("atualizar", "Atualizar o app")],
        _ => vec![logs()],
    }
}

fn passo_de(onde: &str) -> Option<Value> {
    match onde {
        "logs" => Some(logs()),
        "formulario" => Some(nav("configuracao", "Corrigir na Configuração")),
        "yaml" => Some(nav("yaml", "Corrigir no YAML")),
        "recriar" => Some(recriar()),
        _ => None,
    }
}

fn gravidade(id: &str) -> Option<&'static str> {
    Some(match id {
        "missing" | "restart_loop" | "oom" => "critical",
        "stopped" | "never_started" | "unhealthy" | "port_closed" | "route_missing" | "route_unreachable" | "no_network" | "dependency_down" => "high",
        "paused" | "route_404" | "route_error" | "volume_readonly" | "memory_pressure" | "cpu_pressure" => "medium",
        "update" => "info",
        _ => return None,
    })
}

fn origem_de(id: &str) -> Option<&'static str> {
    Some(match id {
        "route_missing" | "route_unreachable" | "route_404" | "route_error" => "traefik",
        "update" => "registry",
        "memory_pressure" | "cpu_pressure" => "stats",
        "dependency_down" => "compose",
        _ => return None,
    })
}

fn causa(id: &str, titulo: &str, evidencia: &str, acao: &str, nivel: &str, origem: Option<&str>, acoes: Option<Vec<Value>>) -> Value {
    let severidade = gravidade(id).unwrap_or(if nivel == "problem" { "high" } else { "info" });
    let fonte = origem.or_else(|| origem_de(id)).unwrap_or("docker");
    let acoes = acoes.unwrap_or_else(|| acoes_de(id));
    json!({"id": id, "title": titulo, "evidence": evidencia, "action": acao, "level": nivel,
           "severity": severidade, "source": fonte, "actions": acoes})
}

fn inteiro(v: &Value, chave: &str) -> i64 {
    v.get(chave).and_then(Value::as_i64).unwrap_or(0)
}

fn texto<'a>(v: &'a Value, chave: &str) -> &'a str {
    v.get(chave).and_then(Value::as_str).unwrap_or("")
}

fn flag(v: &Value, chave: &str) -> bool {
    v.get(chave).and_then(Value::as_bool).unwrap_or(false)
}

/// Achados, do mais grave para o menos. state: ok, attention (só aviso) ou problem.
pub fn diagnose(fatos: &Value) -> Value {
    let mut causas: Vec<Value> = Vec::new();
    let status = texto(fatos, "status");
    let reinicios = inteiro(fatos, "restart_count");
    let existe = flag(fatos, "exists");
    let terminou = flag(fatos, "finished");
    let rodando = status == "running";

    if !existe {
        causas.push(causa("missing", "Container não existe", "O Docker não tem nenhum container com este nome.",
            "Reaplicar o app pela aba Geral: recria o container a partir do Git. Se ele nunca foi publicado, instale de novo pela Loja.", "problem", None, None));
    } else if terminou {
        // Tarefa que já terminou: parado é o esperado.
    } else if status == "exited" || status == "dead" {
        let codigo = fatos.get("exit_code").and_then(Value::as_i64);
        let fim = match codigo {
            Some(c) => format!(" e saiu com código {c}."),
            None => ".".to_string(),
        };
        let parado = if status == "dead" { "com falha" } else { "parado" };
        causas.push(causa("stopped", "App parado", &format!("O container está {parado}{fim}"),
            "Iniciar pela aba Geral. Se parar de novo, o motivo está nos logs.", "problem", None, None));
    } else if status == "created" {
        causas.push(causa("never_started", "Criado, mas nunca iniciado", "O container foi criado e não chegou a rodar.",
            "Iniciar pela aba Geral. Se não subir, veja os logs.", "problem", None, None));
    } else if status == "paused" {
        causas.push(causa("paused", "Pausado", "O container está pausado, então não responde.", "Retomar pela aba Geral.", "problem", None, None));
    } else if status == "restarting" || reinicios >= RESTART_LOOP {
        causas.push(causa("restart_loop", "Reiniciando sem parar",
            &format!("O Docker já reiniciou o container {reinicios} vez(es). O processo cai logo depois de subir."),
            "Ver os logs: quase sempre é variável faltando, dado com formato errado ou porta em uso. Reiniciar só não resolve.", "problem", None, None));
    }

    if flag(fatos, "oom_killed") {
        causas.push(causa("oom", "Encerrado por falta de memória",
            "O Docker marca o container como morto por falta de memória (OOMKilled).",
            "Liberar memória no servidor ou ajustar o limite do app no YAML, depois iniciar de novo.", "problem", None, None));
    }

    if rodando && texto(fatos, "health") == "unhealthy" {
        causas.push(causa("unhealthy", "Teste de saúde falhando", "O container está rodando, mas o teste de saúde da imagem falha.",
            "Ver os logs. Se o app abre no navegador, o teste da imagem pode estar errado: reiniciar pode devolver o estado sem resolver a causa.", "problem", None, None));
    }
    if rodando && fatos.get("port_open").and_then(Value::as_bool) == Some(false) {
        causas.push(causa("port_closed", "Porta não responde",
            "O container roda, mas a porta do app recusa conexão. Nada escuta nela.",
            "Reiniciar o app. Se continuar, o processo travou ou escuta em outra porta: confira os logs.", "problem", None, None));
    }
    if rodando && fatos.get("networks").and_then(Value::as_array).is_some_and(|n| n.is_empty()) {
        causas.push(causa("no_network", "Sem rede", "O container roda, mas não está ligado a nenhuma rede do Docker.",
            "Recriar o app pela aba Geral: a rede é refeita a partir do Git.", "problem", None, None));
    }

    let dependencias = fatos.get("dependencies").and_then(Value::as_array).cloned().unwrap_or_default();
    let caidas: Vec<&Value> = dependencias.iter().filter(|d| texto(d, "status") != "running").collect();
    if !caidas.is_empty() && !terminou {
        let nomes = caidas.iter().map(|d| format!("{} ({})", texto(d, "service"), texto(d, "status"))).collect::<Vec<_>>().join(", ");
        causas.push(causa("dependency_down", "Container do mesmo app parado",
            &format!("No mesmo projeto Compose: {nomes}. O app pode depender dele (banco, fila, cache)."),
            "Iniciar os containers do app. Se o vizinho cair de novo, o log dele diz o motivo.", "problem", None, None));
    }

    for problema in fatos.get("log_problems").and_then(Value::as_array).cloned().unwrap_or_default() {
        let passos = problema.get("passos").and_then(Value::as_array).cloned().unwrap_or_default();
        // Como no Python: logs primeiro, depois os passos do problema; sem repetir a mesma ação; por risco.
        let mut acoes: Vec<(String, Value)> = Vec::new();
        for acao in std::iter::once(logs()).chain(passos.iter().filter_map(|p| passo_de(texto(p, "onde")))) {
            let chave = format!("{}|{}", texto(&acao, "kind"), acao.get("target").or(acao.get("action")).and_then(Value::as_str).unwrap_or(""));
            match acoes.iter_mut().find(|(k, _)| *k == chave) {
                Some(par) => par.1 = acao,
                None => acoes.push((chave, acao)),
            }
        }
        let mut acoes: Vec<Value> = acoes.into_iter().map(|(_, a)| a).collect();
        let peso = |a: &Value| match texto(a, "risk") {
            "safe" => 0,
            "medium" => 1,
            _ => 2,
        };
        acoes.sort_by_key(peso);
        let mut evidencia = texto(&problema, "explicacao").to_string();
        if let Some(ultimo) = fatos.get("last_error").and_then(Value::as_str).filter(|s| !s.is_empty()) {
            evidencia.push_str(&format!(" Último erro no log: {ultimo}"));
        }
        let acao_texto = passos.iter().map(|p| texto(p, "texto")).collect::<Vec<_>>().join(" ");
        causas.push(causa(&format!("log_{}", texto(&problema, "id")), texto(&problema, "titulo"), &evidencia, &acao_texto, "problem", Some("log"), Some(acoes)));
    }

    let rota = fatos.get("route").filter(|r| !r.is_null());
    if flag(fatos, "expects_route") && rodando {
        match rota {
            None => causas.push(causa("route_missing", "Rota do Traefik ausente",
                "O app tem endereço com domínio, mas o Traefik não tem rota para ele.",
                "Reaplicar o app pela aba Geral: a rota é recriada a partir do Git.", "problem", None, None)),
            Some(r) if !flag(r, "ok") => {
                let codigo = inteiro(r, "code");
                if codigo == 502 || codigo == 503 || codigo == 504 || codigo == 0 {
                    let detalhe = if codigo == 0 { "não há resposta".to_string() } else { format!("o Traefik devolve {codigo}") };
                    causas.push(causa("route_unreachable", "Endereço com domínio não responde",
                        &format!("A rota existe, mas {detalhe}. O Traefik não consegue falar com o app."),
                        "Reiniciar o app e conferir a porta interna. Se o app só abre em HTTPS, a rota precisa falar HTTPS com ele.", "problem", None, None));
                } else if codigo == 404 {
                    causas.push(causa("route_404", "Rota sem resposta do app", "O Traefik acha a rota, mas responde 404.",
                        "Reaplicar o app pela aba Geral para refazer a rota a partir do Git.", "problem", None, None));
                } else {
                    causas.push(causa("route_error", "Endereço com domínio devolve erro", &format!("Resposta {codigo}."),
                        "Ver os logs do app. Se o erro veio de um proxy na frente, confira o acesso pela aba Acesso.", "problem", None, None));
                }
            }
            _ => {}
        }
    }

    let recursos = fatos.get("resources").cloned().unwrap_or(Value::Null);
    let memoria = recursos.get("memory_percent").and_then(Value::as_f64).unwrap_or(0.0);
    let cpu = recursos.get("cpu_percent").and_then(Value::as_f64).unwrap_or(0.0);
    if rodando && memoria >= MEMORY_PRESSURE {
        causas.push(causa("memory_pressure", "Memória perto do limite",
            &format!("O container usa {}% do limite de memória dele.", fmt_percentual(memoria)),
            "Ver os gráficos e, se for constante, subir o limite no YAML ou reduzir o uso do app.", "attention", None, None));
    }
    if rodando && cpu >= CPU_PRESSURE {
        causas.push(causa("cpu_pressure", "CPU muito alta",
            &format!("Numa leitura, o container usou {}% da CPU do servidor.", fmt_percentual(cpu)),
            "Ver os gráficos: pico passageiro é normal; constante pede limite ou investigação no log.", "attention", None, None));
    }

    if flag(fatos, "update_available") {
        causas.push(causa("update", "Versão nova disponível", "A imagem em uso tem versão mais nova no registro.",
            "Atualizar pela aba Atualização: faz backup antes e volta sozinho se o app não abrir.", "info", None, None));
    }

    let estado = if causas.iter().any(|c| texto(c, "level") == "problem") {
        "problem"
    } else if !causas.is_empty() {
        "attention"
    } else {
        "ok"
    };
    let resumo: serde_json::Map<String, Value> = [
        "exists", "status", "health", "exit_code", "restart_count", "image", "image_version", "oom_killed", "mounts",
        "networks", "ports", "resources", "dependencies", "last_error",
    ]
    .iter()
    .map(|k| (k.to_string(), fatos.get(*k).cloned().unwrap_or(Value::Null)))
    .collect();
    json!({"app": texto(fatos, "name"), "state": estado, "causes": causas, "facts": resumo})
}

/// Percentual como o Python escreve um float: 95.0 continua "95.0", 91.5 vira "91.5".
fn fmt_percentual(valor: f64) -> String {
    if valor.fract() == 0.0 { format!("{valor:.1}") } else { format!("{valor}") }
}

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn diagnostico_bate_com_o_python() {
        let f: Value = serde_json::from_str(include_str!("../../tests/fixtures/app_diagnostico_casos.json")).unwrap();
        let mut falhas = Vec::new();
        for caso in f["casos"].as_array().unwrap() {
            let obtido = diagnose(&caso["facts"]);
            if obtido != caso["resultado"] {
                falhas.push(format!("{}:\n  obtido {obtido}\n  esperado {}", caso["titulo"], caso["resultado"]));
            }
        }
        assert!(falhas.is_empty(), "diagnóstico diferente do Python:\n{}", falhas.join("\n"));
    }
}
