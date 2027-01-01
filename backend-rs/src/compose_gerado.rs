//! O compose gerado para um app (_build_app_compose no app/main.py), sem o custom_compose e sem o endereço
//! (que é _fill_address, em app_endereco_compose.rs). Entradas calculadas pelo chamador: domínio, modo do
//! roteador, pastas de dados, porta do host. Casos: tests/gerar_compose_gerado_casos.py.

use crate::app_compose_linhas::{env_lines, extra_lines, folder_lines, port_lines, router_labels, rl_labels};
use serde_json::Value;

/// Entradas calculadas fora deste módulo.
pub struct Contexto<'a> {
    pub dominio: &'a str,
    pub direto: bool,
    /// Pastas de dados montadas: (pasta no container, pasta no servidor), na ordem do Python.
    pub pastas: Vec<(String, String)>,
    /// Porta do host sem domínio (_app_host_port); ignorada quando há domínio.
    pub porta_host: Option<i64>,
    /// Porta HTTPS do container quando o catálogo diz que o app só abre nela
    /// (_https_container_port); None usa a porta do pedido.
    pub porta_https: Option<i64>,
}

fn texto(v: &Value) -> String {
    match v {
        Value::Null => String::new(),
        Value::String(s) => s.clone(),
        outro => outro.to_string(),
    }
}

/// Extra da rede: o nome da rede que não é proxy nem host (extra_network). Vazio se não houver.
fn rede_extra(rede: &str) -> String {
    if rede == "proxy" || rede == "host" { String::new() } else { rede.to_string() }
}

pub fn gera(req: &Value, ctx: &Contexto) -> String {
    let app = texto(&req["app_id"]);
    let imagem = texto(&req["image"]);
    let porta = req["port"].as_i64().unwrap_or(80);
    let sub = {
        let s = if texto(&req["subdomain"]).trim().is_empty() { app.clone() } else { texto(&req["subdomain"]) };
        s.trim().to_lowercase()
    };
    let auth = texto(&req["auth_mode"]);
    let auth = if auth.is_empty() { "auth".to_string() } else { auth };
    let limite = req["rate_limit"].as_bool().unwrap_or(false);
    let postgres = req["with_postgres"].as_bool().unwrap_or(false);

    let mut middlewares: Vec<String> = Vec::new();
    if auth == "auth" {
        middlewares.push("authelia@docker".into());
    }
    if limite {
        middlewares.push(format!("{app}-ratelimit@docker"));
    }
    let mw_label = if middlewares.is_empty() {
        String::new()
    } else {
        format!("\n      - \"traefik.http.routers.{app}.middlewares={}\"", middlewares.join(","))
    };
    let roteador = router_labels(&app, ctx.direto);
    let rl = rl_labels(&app, limite, roteador.contains("entrypoints=websecure"));

    let db_var = app.to_uppercase().replace('-', "_") + "_DB_PASSWORD";
    // Hífen quebra o CREATE DATABASE do Postgres: o banco e o usuário usam o id com _ (_db_name do Python,
    // sem compose publicado anterior; o nome já publicado ainda não é lido aqui).
    let db = app.replace('-', "_");
    let pg_service = if postgres {
        format!(
            "\n  {app}-db:\n    image: postgres:16-alpine\n    container_name: {app}-db\n    restart: unless-stopped\n    networks:\n      - internal\n    environment:\n      POSTGRES_DB: {db}\n      POSTGRES_USER: {db}\n      POSTGRES_PASSWORD: ${{{db_var}:?defina {db_var} no Komodo}}\n    volumes:\n      - /srv/stacks/{app}/db:/var/lib/postgresql/data\n    healthcheck:\n      test: [\"CMD-SHELL\", \"pg_isready -U {db} -d {db}\"]\n      interval: 5s\n      timeout: 3s\n      retries: 12\n"
        )
    } else {
        String::new()
    };
    // O app só sobe depois que o Postgres incluído responder (depends_on do Python).
    let depends = if postgres {
        format!("    depends_on:\n      {app}-db:\n        condition: service_healthy\n")
    } else {
        String::new()
    };

    let opts = req.get("options").cloned().unwrap_or(Value::Null);
    let vazio = serde_json::json!({});
    let ops = if opts.is_null() { &vazio } else { &opts };
    let rede = if opts.is_null() { "proxy".to_string() } else { opts["network"].as_str().unwrap_or("proxy").to_string() };
    let reinicio = if opts.is_null() { "unless-stopped".to_string() } else { opts["restart"].as_str().unwrap_or("unless-stopped").to_string() };
    let extra = rede_extra(&rede);
    let mut net_block = "networks:\n  proxy:\n    external: true\n".to_string();
    if !extra.is_empty() {
        net_block.push_str(&format!("  {extra}:\n    external: true\n"));
    }
    if postgres {
        net_block.push_str("  internal:\n    driver: bridge\n");
    }
    let mut nomes: Vec<String> = vec!["proxy".into()];
    if !extra.is_empty() {
        nomes.push(extra.clone());
    }
    if postgres {
        nomes.push("internal".into());
    }
    let app_nets = nomes.iter().map(|n| format!("      - {n}")).collect::<Vec<_>>().join("\n");
    let no_host = rede == "host";

    let porta_container = ctx.porta_https.unwrap_or(porta);
    let tls_labels = if ctx.porta_https.is_some() && !ctx.dominio.is_empty() {
        format!(
            "\n      - \"traefik.http.services.{app}.loadbalancer.server.scheme=https\"\n      - \"traefik.http.serversTransports.{app}-tls.insecureSkipVerify=true\"\n      - \"traefik.http.services.{app}.loadbalancer.serversTransport={app}-tls@docker\""
        )
    } else {
        String::new()
    };
    let expose = if no_host {
        String::new()
    } else if !ctx.dominio.is_empty() {
        let mut e = format!(
            "    labels:\n      - \"traefik.enable=true\"\n      - \"traefik.http.routers.{app}.rule=Host(`{sub}.{}`)\"\n{roteador}\n      - \"traefik.http.services.{app}.loadbalancer.server.port={porta_container}\"{tls_labels}{mw_label}{rl}\n",
            ctx.dominio
        );
        if !opts.is_null() && opts["ports"].as_array().is_some_and(|a| !a.is_empty()) {
            e.push_str("    ports:\n");
            e.push_str(&port_lines(ops));
        }
        e
    } else {
        let mut e = format!("    ports:\n      - \"{}:{porta_container}\"\n", ctx.porta_host.unwrap_or(0));
        e.push_str(&port_lines(ops));
        e
    };

    let network = if no_host { "    network_mode: host\n".to_string() } else { format!("    networks:\n{app_nets}\n") };
    let mut volumes: String = ctx.pastas.iter().map(|(caminho, host)| format!("      - {host}:{caminho}\n")).collect();
    volumes.push_str(&folder_lines(ops));
    let volumes_block = if volumes.is_empty() { String::new() } else { format!("    volumes:\n{volumes}") };
    let env = env_lines(ops);
    let extras = extra_lines(ops);
    let reinicio_txt = if reinicio == "no" { "\"no\"".to_string() } else { reinicio };
    let prefixo = if no_host { String::new() } else { format!("{net_block}\n") };
    format!(
        "{prefixo}services:\n  {app}:\n    image: {imagem}\n    container_name: {app}\n    restart: {reinicio_txt}\n{network}{depends}{env}{volumes_block}{extras}{expose}{pg_service}"
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compose_gerado_bate_com_o_python_byte_a_byte() {
        let casos: Vec<Value> = serde_json::from_str(include_str!("../../tests/fixtures/compose_gerado_casos.json")).unwrap();
        for c in casos {
            let pastas: Vec<(String, String)> = c["pastas"].as_array().unwrap().iter().map(|p| (texto(&p[0]), texto(&p[1]))).collect();
            let ctx = Contexto {
                dominio: c["dominio"].as_str().unwrap(),
                direto: c["direto"].as_bool().unwrap(),
                pastas,
                porta_host: c["porta_host"].as_i64(),
                porta_https: c["porta_https"].as_i64(),
            };
            let obtido = gera(&c["requisicao"], &ctx);
            assert_eq!(obtido, c["esperado"].as_str().unwrap(), "{}", c["nome"]);
        }
    }
}
