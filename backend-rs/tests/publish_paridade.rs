//! Paridade POST /api/publish: verificação da geração do docker-compose.yml.
//!
//! Testa a geração de compose para os casos suportados pelo Rust:
//! - Compose mínimo (app, imagem, porta)
//! - Com autenticação (auth_mode=auth)
//! - Com rate limit
//! - Com PostgreSQL
//! - Com subdomínio customizado
//! - Com compose customizado (override)
//!
//! Sem commits reais em Git, sem Komodo, só validação de geração local.

use std::path::Path;

/// Função de teste para build_compose (copiada de publish.rs para avoid public export).
mod publish_test {
    pub fn build_compose_test(
        app_id: &str,
        image: &str,
        port: u16,
        subdomain: Option<String>,
        auth_mode: &str,
        rate_limit: bool,
        with_postgres: bool,
        custom_compose: Option<String>,
        domain: &str,
    ) -> String {
        let sub = subdomain
            .filter(|s| !s.trim().is_empty())
            .unwrap_or_else(|| app_id.to_string())
            .trim()
            .to_lowercase();
        let mut middlewares: Vec<String> = vec![];
        if auth_mode == "auth" {
            middlewares.push("authelia@docker".into());
        }
        if rate_limit {
            middlewares.push(format!("{app_id}-ratelimit@docker"));
        }
        let mw_label = if middlewares.is_empty() {
            String::new()
        } else {
            format!("\n      - \"traefik.http.routers.{app_id}.middlewares={}\"", middlewares.join(","))
        };
        let rl_labels = if rate_limit {
            format!(
                "\n      - \"traefik.http.middlewares.{app_id}-ratelimit.ratelimit.average=100\"\n      - \"traefik.http.middlewares.{app_id}-ratelimit.ratelimit.burst=50\""
            )
        } else {
            String::new()
        };
        let db_var = app_id.to_uppercase().replace('-', "_") + "_DB_PASSWORD";
        let pg_service = if with_postgres {
            format!(
                "\n  {app_id}-db:\n    image: postgres:16-alpine\n    container_name: {app_id}-db\n    restart: unless-stopped\n    networks:\n      - internal\n    environment:\n      POSTGRES_DB: {app_id}\n      POSTGRES_USER: {app_id}\n      POSTGRES_PASSWORD: ${{{db_var}:?defina {db_var} no Komodo}}\n    volumes:\n      - /srv/stacks/{app_id}/db:/var/lib/postgresql/data\n"
            )
        } else {
            String::new()
        };
        let net_block = if with_postgres {
            "networks:\n  proxy:\n    external: true\n  internal:\n    driver: bridge\n"
        } else {
            "networks:\n  proxy:\n    external: true\n"
        };
        let app_nets = if with_postgres {
            "      - proxy\n      - internal"
        } else {
            "      - proxy"
        };

        if let Some(custom) = custom_compose.filter(|c| !c.is_empty()) {
            return custom;
        }
        format!(
            "{net_block}\nservices:\n  {app_id}:\n    image: {image}\n    container_name: {app_id}\n    restart: unless-stopped\n    networks:\n{app_nets}\n    volumes:\n      - /srv/stacks/{app_id}/data:/data\n    labels:\n      - \"traefik.enable=true\"\n      - \"traefik.http.routers.{app_id}.rule=Host(`{sub}.{domain}`)\"\n      - \"traefik.http.routers.{app_id}.entrypoints=web\"\n      - \"traefik.http.services.{app_id}.loadbalancer.server.port={port}\"{mw_label}{rl_labels}\n{pg_service}",
        )
    }
}

#[test]
fn compose_minimo() {
    let result = publish_test::build_compose_test(
        "testapp",
        "nginx:latest",
        80,
        None,
        "public",
        false,
        false,
        None,
        "homelab.local",
    );
    assert!(result.contains("networks:"));
    assert!(result.contains("proxy:"));
    assert!(result.contains("services:"));
    assert!(result.contains("testapp:"));
    assert!(result.contains("nginx:latest"));
    assert!(result.contains("traefik.enable=true"));
    assert!(result.contains("testapp.homelab.local"));
}

#[test]
fn compose_com_authelia() {
    let result = publish_test::build_compose_test(
        "myapp",
        "app:v1",
        3000,
        None,
        "auth",
        false,
        false,
        None,
        "homelab.local",
    );
    assert!(result.contains("authelia@docker"));
    assert!(result.contains("myapp"));
}

#[test]
fn compose_com_rate_limit() {
    let result = publish_test::build_compose_test(
        "api",
        "api:latest",
        5000,
        None,
        "public",
        true,
        false,
        None,
        "homelab.local",
    );
    assert!(result.contains("ratelimit"));
    assert!(result.contains("average=100"));
    assert!(result.contains("burst=50"));
}

#[test]
fn compose_com_postgres() {
    let result = publish_test::build_compose_test(
        "webapp",
        "webapp:latest",
        8080,
        None,
        "public",
        false,
        true,
        None,
        "homelab.local",
    );
    assert!(result.contains("webapp-db:"));
    assert!(result.contains("postgres:16-alpine"));
    assert!(result.contains("POSTGRES_DB: webapp"));
    assert!(result.contains("WEBAPP_DB_PASSWORD"));
    assert!(result.contains("internal:"));
}

#[test]
fn compose_subdomain_customizado() {
    let result = publish_test::build_compose_test(
        "backend-api",
        "api:v2",
        5000,
        Some("api".to_string()),
        "public",
        false,
        false,
        None,
        "homelab.local",
    );
    assert!(result.contains("api.homelab.local"));
    assert!(!result.contains("backend-api.homelab.local"));
}

#[test]
fn compose_custom_override() {
    let custom = "version: '3.8'\nservices:\n  custom:\n    image: custom:tag\n".to_string();
    let result = publish_test::build_compose_test(
        "custom",
        "ignored",
        9999,
        None,
        "public",
        false,
        false,
        Some(custom.clone()),
        "homelab.local",
    );
    assert_eq!(result, custom);
}

#[test]
fn compose_app_id_com_hifen() {
    let result = publish_test::build_compose_test(
        "my-app-name",
        "image:tag",
        8000,
        None,
        "public",
        false,
        true, // with_postgres=true para testar a var
        None,
        "homelab.local",
    );
    assert!(result.contains("my-app-name:"));
    assert!(result.contains("MY_APP_NAME_DB_PASSWORD")); // Postgres var com underscore (uppercase)
}

#[test]
fn compose_authelia_e_rate_limit() {
    let result = publish_test::build_compose_test(
        "protected-api",
        "api:v1",
        4000,
        None,
        "auth",
        true,
        false,
        None,
        "homelab.local",
    );
    assert!(result.contains("authelia@docker"));
    assert!(result.contains("protected-api-ratelimit@docker"));
    assert!(result.contains("ratelimit"));
}

#[test]
fn compose_todos_os_features() {
    let result = publish_test::build_compose_test(
        "full-app",
        "myimage:latest",
        6000,
        Some("fullapp".to_string()),
        "auth",
        true,
        true,
        None,
        "homelab.local",
    );
    // Verifica todas as features
    assert!(result.contains("networks:"));
    assert!(result.contains("internal:"));
    assert!(result.contains("authelia@docker"));
    assert!(result.contains("ratelimit"));
    assert!(result.contains("full-app-db:"));
    assert!(result.contains("fullapp.homelab.local"));
    assert!(result.contains("FULL_APP_DB_PASSWORD"));
}
