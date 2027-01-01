//! Publicação GitOps (compose → git push → Komodo), igual a POST /api/publish do Python.

use serde::Deserialize;
use std::{path::{Path, PathBuf}, process::Command, time::Duration};

#[derive(Deserialize, Clone)]
pub struct PublishRequest {
    pub app_id: String,
    pub image: String,
    pub port: u16,
    pub subdomain: Option<String>,
    #[serde(default = "default_auth_mode")]
    pub auth_mode: String,
    #[serde(default)]
    pub rate_limit: bool,
    #[serde(default)]
    pub with_postgres: bool,
    pub env_vars: Option<String>,
    pub custom_compose: Option<String>,
    pub env_example: Option<String>,
}
fn default_auth_mode() -> String {
    "auth".into()
}

#[derive(Clone)]
pub struct GitConfig {
    pub repo_url: String,
    pub token: String,
    pub branch: String,
    pub user_name: String,
    pub user_email: String,
    pub repo_dir: PathBuf,
}

#[derive(Clone)]
pub struct KomodoConfig {
    pub url: String,
    pub key: String,
    pub secret: String,
    pub sync_name: String,
}

impl KomodoConfig {
    pub fn configured(&self) -> bool {
        !self.key.is_empty() && !self.secret.is_empty()
    }
}

/// Monta o docker-compose.yml da stack (mesmo formato do Python).
pub fn build_compose(req: &PublishRequest, domain: &str) -> String {
    let app = &req.app_id;
    // O próprio Authelia mora em auth.<domínio>, cria o middleware authelia@docker
    // e nunca passa por ele (seria um laço de login). Igual ao publish do Python.
    let is_authelia = app == "authelia" && req.custom_compose.as_deref().unwrap_or("").is_empty();
    let sub = if is_authelia && !domain.is_empty() {
        "auth".to_string()
    } else {
        req.subdomain.clone().filter(|s| !s.trim().is_empty()).unwrap_or_else(|| app.clone()).trim().to_lowercase()
    };
    let mut middlewares: Vec<String> = vec![];
    if req.auth_mode == "auth" && !is_authelia {
        middlewares.push("authelia@docker".into());
    }
    if req.rate_limit {
        middlewares.push(format!("{app}-ratelimit@docker"));
    }
    let mw_label = if middlewares.is_empty() {
        String::new()
    } else {
        format!("\n      - \"traefik.http.routers.{app}.middlewares={}\"", middlewares.join(","))
    };
    let rl_labels = if req.rate_limit {
        format!(
            "\n      - \"traefik.http.middlewares.{app}-ratelimit.ratelimit.average=100\"\n      - \"traefik.http.middlewares.{app}-ratelimit.ratelimit.burst=50\""
        )
    } else {
        String::new()
    };
    let db_var = app.to_uppercase().replace('-', "_") + "_DB_PASSWORD";
    let pg_service = if req.with_postgres {
        format!(
            "\n  {app}-db:\n    image: postgres:16-alpine\n    container_name: {app}-db\n    restart: unless-stopped\n    networks:\n      - internal\n    environment:\n      POSTGRES_DB: {app}\n      POSTGRES_USER: {app}\n      POSTGRES_PASSWORD: ${{{db_var}:?defina {db_var} no Komodo}}\n    volumes:\n      - /srv/stacks/{app}/db:/var/lib/postgresql/data\n"
        )
    } else {
        String::new()
    };
    let net_block = if req.with_postgres {
        "networks:\n  proxy:\n    external: true\n  internal:\n    driver: bridge\n"
    } else {
        "networks:\n  proxy:\n    external: true\n"
    };
    let app_nets = if req.with_postgres { "      - proxy\n      - internal" } else { "      - proxy" };

    if let Some(custom) = req.custom_compose.clone().filter(|c| !c.is_empty()) {
        return custom;
    }
    // Volume e labels do Authelia: a configuração gerada pelo plano do SSO é gravada
    // em /srv/stacks/authelia/authelia, e é ela que o container monta em /etc/authelia.
    let (volume, authelia_labels) = if is_authelia {
        (
            "/srv/stacks/authelia/authelia:/etc/authelia".to_string(),
            if domain.is_empty() {
                String::new()
            } else {
                "\n      - \"traefik.http.middlewares.authelia.forwardauth.address=http://authelia:9091/api/authz/forward-auth\"\n      - \"traefik.http.middlewares.authelia.forwardauth.trustForwardHeader=true\"\n      - \"traefik.http.middlewares.authelia.forwardauth.authResponseHeaders=Remote-User,Remote-Groups,Remote-Email,Remote-Name\"".to_string()
            },
        )
    } else {
        (format!("/srv/stacks/{app}/data:/data"), String::new())
    };
    format!(
        "{net_block}\nservices:\n  {app}:\n    image: {image}\n    container_name: {app}\n    restart: unless-stopped\n    networks:\n{app_nets}\n    volumes:\n      - {volume}\n    labels:\n      - \"traefik.enable=true\"\n      - \"traefik.http.routers.{app}.rule=Host(`{sub}.{domain}`)\"\n      - \"traefik.http.routers.{app}.entrypoints=web\"\n      - \"traefik.http.services.{app}.loadbalancer.server.port={port}\"{mw_label}{rl_labels}{authelia_labels}\n{pg_service}",
        image = req.image,
        port = req.port,
    )
}

fn auth_repo_url(cfg: &GitConfig) -> Result<String, String> {
    if cfg.repo_url.is_empty() {
        return Err("GIT_REPO_URL não configurada".into());
    }
    if !cfg.token.is_empty() && cfg.repo_url.starts_with("https://") {
        return Ok(cfg.repo_url.replacen("https://", &format!("https://x-access-token:{}@", cfg.token), 1));
    }
    Ok(cfg.repo_url.clone())
}

fn run_git(args: &[&str], cwd: Option<&Path>) -> Result<String, String> {
    let mut cmd = Command::new("git");
    cmd.args(args);
    if let Some(dir) = cwd {
        cmd.current_dir(dir);
    }
    let out = cmd.output().map_err(|e| format!("git indisponível: {e}"))?;
    if !out.status.success() {
        return Err(format!("Erro Git: {}", String::from_utf8_lossy(&out.stderr).trim()));
    }
    Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
}

pub enum GitOutcome {
    Unchanged,
    Pushed,
}

/// Escreve a stack no clone local, faz commit e push. Bloqueante (chamar em spawn_blocking).
pub fn git_publish(cfg: &GitConfig, req: &PublishRequest, compose: &str) -> Result<GitOutcome, String> {
    let url = auth_repo_url(cfg)?;
    let repo = &cfg.repo_dir;
    if !repo.exists() {
        run_git(&["clone", "--branch", &cfg.branch, &url, &repo.to_string_lossy()], None)?;
    } else {
        run_git(&["pull", "--rebase", "origin", &cfg.branch], Some(repo))?;
    }
    run_git(&["config", "user.name", &cfg.user_name], Some(repo))?;
    run_git(&["config", "user.email", &cfg.user_email], Some(repo))?;

    let stack = repo.join("stacks").join(&req.app_id);
    std::fs::create_dir_all(&stack).map_err(|e| e.to_string())?;
    std::fs::write(stack.join("docker-compose.yml"), compose).map_err(|e| e.to_string())?;
    let env_content = req.env_vars.clone().or_else(|| req.env_example.clone()).filter(|e| !e.is_empty());
    if let Some(env) = env_content {
        std::fs::write(stack.join(".env.example"), env).map_err(|e| e.to_string())?;
    }

    let stack_path = format!("stacks/{}/", req.app_id);
    run_git(&["add", &stack_path], Some(repo))?;
    if run_git(&["status", "--porcelain"], Some(repo))?.is_empty() {
        return Ok(GitOutcome::Unchanged);
    }
    run_git(&["commit", "-m", &format!("feat(stack): publica {} via VerticeLab", req.app_id)], Some(repo))?;
    run_git(&["push", "origin", &cfg.branch], Some(repo))?;
    Ok(GitOutcome::Pushed)
}

/// Após o push: RunSync (se KOMODO_SYNC_NAME) e DeployStack. Falhas viram avisos.
/// Parâmetros {"sync": ...} e {"stack": ...} ainda não foram validados num Komodo real.
pub async fn komodo_sync_and_deploy(client: &reqwest::Client, cfg: &KomodoConfig, app_id: &str) -> Vec<String> {
    if !cfg.configured() {
        return vec!["Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET para deploy automático".into()];
    }
    let mut warnings = vec![];
    if !cfg.sync_name.is_empty() {
        if let Err(e) = komodo_execute(client, cfg, "RunSync", serde_json::json!({"sync": cfg.sync_name})).await {
            warnings.push(format!("RunSync: {e}"));
        }
    }
    if let Err(e) = komodo_execute(client, cfg, "DeployStack", serde_json::json!({"stack": app_id})).await {
        warnings.push(format!("DeployStack: {e}"));
    }
    warnings
}

async fn komodo_execute(client: &reqwest::Client, cfg: &KomodoConfig, type_name: &str, body: serde_json::Value) -> Result<serde_json::Value, String> {
    let url = format!("{}/execute/{type_name}", cfg.url.trim_end_matches('/'));
    let res = client
        .post(&url)
        .header("X-API-KEY", &cfg.key)
        .header("X-API-SECRET", &cfg.secret)
        .timeout(Duration::from_secs(15))
        .json(&body)
        .send()
        .await
        .map_err(|e| format!("Komodo inacessível em {}: {e}", cfg.url))?;
    let status = res.status();
    if !status.is_success() {
        let text = res.text().await.unwrap_or_default();
        return Err(format!("HTTP {} {}", status.as_u16(), text.chars().take(200).collect::<String>()));
    }
    Ok(res.json().await.unwrap_or(serde_json::Value::Null))
}

pub async fn notify_webhook(client: &reqwest::Client, webhook: &str, message: String) {
    if webhook.is_empty() {
        return;
    }
    let _ = client
        .post(webhook)
        .json(&serde_json::json!({"content": message}))
        .timeout(Duration::from_secs(2))
        .send()
        .await;
}

/// Subdomínio final: o informado, ou o id do app (minúsculo, sem espaços).
pub fn subdomain_of(req: &PublishRequest) -> String {
    req.subdomain
        .clone()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| req.app_id.clone())
        .trim()
        .to_lowercase()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn req(app_id: &str) -> PublishRequest {
        PublishRequest {
            app_id: app_id.into(),
            image: format!("{app_id}:latest"),
            port: 9091,
            subdomain: None,
            auth_mode: "auth".into(),
            rate_limit: false,
            with_postgres: false,
            env_vars: None,
            custom_compose: None,
            env_example: None,
        }
    }

    #[test]
    fn authelia_publicado_cria_o_middleware_em_auth_sem_se_proteger() {
        let compose = build_compose(&req("authelia"), "exemplo.com.br");
        assert!(compose.contains("Host(`auth.exemplo.com.br`)"), "{compose}");
        assert!(compose.contains("traefik.http.middlewares.authelia.forwardauth.address=http://authelia:9091/api/authz/forward-auth"));
        assert!(compose.contains("forwardauth.trustForwardHeader=true"));
        assert!(compose.contains("authResponseHeaders=Remote-User,Remote-Groups,Remote-Email,Remote-Name"));
        assert!(compose.contains("/srv/stacks/authelia/authelia:/etc/authelia"));
        assert!(!compose.contains("routers.authelia.middlewares=authelia@docker"), "laço de login: {compose}");
        assert!(compose.contains("- proxy"));
    }

    #[test]
    fn app_comum_continua_com_o_middleware_do_authelia() {
        let compose = build_compose(&req("wiki"), "exemplo.com.br");
        assert!(compose.contains("routers.wiki.middlewares=authelia@docker"));
        assert!(!compose.contains("forwardauth.address"));
    }
}
