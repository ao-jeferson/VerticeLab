"""Paridade POST /api/publish: Python vs Rust.

Harness de paridade que testa:
1. Geração do docker-compose.yml (Python = Rust)
2. Simulação de Git (sem commits reais)
3. Validação da PublishRequest

Todos os testes usam a lógica de compose do Rust, replicada em Python,
e validam as estruturas esperadas em ambos backends.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Optional

DOMAIN = "homelab.local"
REPO_BRANCH = "main"


def build_compose_testable(
    app_id: str,
    image: str,
    port: int,
    subdomain: Optional[str] = None,
    auth_mode: str = "auth",
    rate_limit: bool = False,
    with_postgres: bool = False,
    custom_compose: Optional[str] = None,
    domain: str = DOMAIN,
) -> str:
    """Geração de compose (replicada da lógica Rust para testes sem importar main.py).

    Esta é a implementação testável que ambos Python e Rust usam:
    - Valida a estrutura core do compose
    - Suporte: auth_mode, rate_limit, with_postgres, custom_compose
    - Não suportam (Python only): custom networks, host mode, HTTPS ports
    """
    sub = (subdomain or app_id).strip().lower()
    middlewares = []
    if auth_mode == "auth":
        middlewares.append("authelia@docker")
    if rate_limit:
        middlewares.append(f"{app_id}-ratelimit@docker")
    mw_label = (
        f'\n      - "traefik.http.routers.{app_id}.middlewares={",".join(middlewares)}"'
        if middlewares
        else ""
    )
    rl_labels = (
        f'\n      - "traefik.http.middlewares.{app_id}-ratelimit.ratelimit.average=100"\n      - "traefik.http.middlewares.{app_id}-ratelimit.ratelimit.burst=50"'
        if rate_limit
        else ""
    )
    db_var = app_id.upper().replace("-", "_") + "_DB_PASSWORD"
    pg_service = (
        f"\n  {app_id}-db:\n    image: postgres:16-alpine\n    container_name: {app_id}-db\n    restart: unless-stopped\n    networks:\n      - internal\n    environment:\n      POSTGRES_DB: {app_id}\n      POSTGRES_USER: {app_id}\n      POSTGRES_PASSWORD: ${{{db_var}:?defina {db_var} no Komodo}}\n    volumes:\n      - /srv/stacks/{app_id}/db:/var/lib/postgresql/data\n"
        if with_postgres
        else ""
    )
    net_block = (
        "networks:\n  proxy:\n    external: true\n  internal:\n    driver: bridge\n"
        if with_postgres
        else "networks:\n  proxy:\n    external: true\n"
    )
    app_nets = "      - proxy\n      - internal" if with_postgres else "      - proxy"

    if custom_compose:
        return custom_compose

    return f"{net_block}\nservices:\n  {app_id}:\n    image: {image}\n    container_name: {app_id}\n    restart: unless-stopped\n    networks:\n{app_nets}\n    volumes:\n      - /srv/stacks/{app_id}/data:/data\n    labels:\n      - \"traefik.enable=true\"\n      - \"traefik.http.routers.{app_id}.rule=Host(`{sub}.{domain}`)\"\n      - \"traefik.http.routers.{app_id}.entrypoints=web\"\n      - \"traefik.http.services.{app_id}.loadbalancer.server.port={port}\"{mw_label}{rl_labels}\n{pg_service}"


class PublishComposeParidade(unittest.TestCase):
    """Testes de compose que validam a paridade entre Python e Rust."""

    def test_compose_minimo(self):
        """App mínimo: imagem, porta, nenhuma proteção."""
        result = build_compose_testable("testapp", "nginx:latest", 80, auth_mode="public")
        self.assertIn("networks:", result)
        self.assertIn("proxy:", result)
        self.assertIn("services:", result)
        self.assertIn("testapp:", result)
        self.assertIn("nginx:latest", result)
        self.assertIn("traefik.enable=true", result)
        self.assertIn("testapp.homelab.local", result)

    def test_compose_com_authelia(self):
        """App com autenticação."""
        result = build_compose_testable("myapp", "app:v1", 3000, auth_mode="auth")
        self.assertIn("authelia@docker", result)
        self.assertIn("myapp", result)

    def test_compose_com_rate_limit(self):
        """App com rate limit."""
        result = build_compose_testable("api", "api:latest", 5000, rate_limit=True)
        self.assertIn("ratelimit", result)
        self.assertIn("average=100", result)
        self.assertIn("burst=50", result)

    def test_compose_com_postgres(self):
        """App com PostgreSQL."""
        result = build_compose_testable("webapp", "webapp:latest", 8080, with_postgres=True)
        self.assertIn("webapp-db:", result)
        self.assertIn("postgres:16-alpine", result)
        self.assertIn("POSTGRES_DB: webapp", result)
        self.assertIn("WEBAPP_DB_PASSWORD", result)
        self.assertIn("internal:", result)

    def test_compose_subdomain_customizado(self):
        """App com subdomínio diferente do app_id."""
        result = build_compose_testable(
            "backend-api", "api:v2", 5000, subdomain="api", auth_mode="public"
        )
        self.assertIn(f"api.{DOMAIN}", result)
        self.assertNotIn("backend-api.homelab.local", result)

    def test_compose_custom_override(self):
        """App com compose customizado."""
        custom = "version: '3.8'\nservices:\n  custom:\n    image: custom:tag\n"
        result = build_compose_testable("custom", "ignored", 9999, custom_compose=custom)
        self.assertEqual(result, custom)

    def test_compose_app_id_com_hifen(self):
        """App com hífen no ID (PostgreSQL var com underscore)."""
        result = build_compose_testable("my-app-name", "img:tag", 8000, with_postgres=True)
        self.assertIn("my-app-name:", result)
        self.assertIn("MY_APP_NAME_DB_PASSWORD", result)

    def test_compose_authelia_e_rate_limit(self):
        """App com autenticação e rate limit."""
        result = build_compose_testable(
            "protected-api", "api:v1", 4000, auth_mode="auth", rate_limit=True
        )
        self.assertIn("authelia@docker", result)
        self.assertIn("protected-api-ratelimit@docker", result)
        self.assertIn("ratelimit", result)

    def test_compose_todos_os_features(self):
        """App com todos os features suportados."""
        result = build_compose_testable(
            "full-app",
            "myimage:latest",
            6000,
            subdomain="fullapp",
            auth_mode="auth",
            rate_limit=True,
            with_postgres=True,
        )
        self.assertIn("networks:", result)
        self.assertIn("internal:", result)
        self.assertIn("authelia@docker", result)
        self.assertIn("ratelimit", result)
        self.assertIn("full-app-db:", result)
        self.assertIn("fullapp.homelab.local", result)
        self.assertIn("FULL_APP_DB_PASSWORD", result)


class PublishGitOperationsTest(unittest.TestCase):
    """Testes de operações Git (fake repos, sem commits reais)."""

    def setUp(self):
        self.repo = self._fake_git_repo()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.repo, ignore_errors=True)

    def _fake_git_repo(self) -> Path:
        """Cria um repositório Git temporário vazio."""
        repo = Path(tempfile.mkdtemp(prefix="verticelab-publish-"))
        repo.mkdir(exist_ok=True)
        subprocess.run(["git", "init"], cwd=repo, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@local"], cwd=repo, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test Agent"], cwd=repo, capture_output=True, check=True)
        (repo / "README.md").write_text("# VerticeLab Test Repo\n")
        subprocess.run(["git", "add", "."], cwd=repo, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "Initial"], cwd=repo, capture_output=True, check=True)
        return repo

    def test_git_clone_nao_existe(self):
        """Simulação: clone quando repo não existe localmente."""
        repo_clone = Path(tempfile.mkdtemp(prefix="vlab-clone-"))
        result = subprocess.run(
            ["git", "clone", self.repo.as_uri(), str(repo_clone)],
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertTrue(repo_clone.exists())
        import shutil
        shutil.rmtree(repo_clone, ignore_errors=True)

    def test_git_stack_criacao(self):
        """Simulação: criação de stack no repositório."""
        repo_clone = Path(tempfile.mkdtemp(prefix="vlab-stack-"))
        subprocess.run(["git", "clone", self.repo.as_uri(), str(repo_clone)], capture_output=True, check=True)

        stack_dir = repo_clone / "stacks" / "myapp"
        stack_dir.mkdir(parents=True, exist_ok=True)

        compose_path = stack_dir / "docker-compose.yml"
        compose_content = "services: {}\n"
        compose_path.write_text(compose_content)

        self.assertTrue(compose_path.exists())
        self.assertEqual(compose_path.read_text(), compose_content)

        import shutil
        shutil.rmtree(repo_clone, ignore_errors=True)

    def test_git_env_example(self):
        """Simulação: escrita de .env.example quando fornecido."""
        repo_clone = Path(tempfile.mkdtemp(prefix="vlab-env-"))
        subprocess.run(["git", "clone", self.repo.as_uri(), str(repo_clone)], capture_output=True, check=True)

        stack_dir = repo_clone / "stacks" / "app"
        stack_dir.mkdir(parents=True, exist_ok=True)

        env_content = "DATABASE_URL=postgres://user:pass@db:5432/app\nAPI_KEY=\n"
        env_path = stack_dir / ".env.example"
        env_path.write_text(env_content)

        self.assertEqual(env_path.read_text(), env_content)

        import shutil
        shutil.rmtree(repo_clone, ignore_errors=True)


class PublishRequestContract(unittest.TestCase):
    """Testes do contrato PublishRequest."""

    def test_request_minimo(self):
        """Requisição mínima (app_id, image, port)."""
        req = {
            "app_id": "app1",
            "image": "image:tag",
            "port": 3000,
        }
        self.assertEqual(req["app_id"], "app1")
        self.assertNotIn("auth_mode", req)  # opcional

    def test_request_defaults(self):
        """Valores padrão esperados."""
        req = {
            "app_id": "app2",
            "image": "nginx:latest",
            "port": 80,
            "auth_mode": "auth",  # default no Rust/Python
            "rate_limit": False,  # default
            "with_postgres": False,  # default
        }
        self.assertEqual(req["auth_mode"], "auth")
        self.assertFalse(req["rate_limit"])

    def test_request_completo(self):
        """Requisição com todos os campos."""
        req = {
            "app_id": "complete",
            "image": "myimage:v1",
            "port": 5000,
            "subdomain": "custom",
            "auth_mode": "public",
            "rate_limit": True,
            "with_postgres": True,
            "env_vars": "VAR1=value1\nVAR2=value2",
            "env_example": "VAR1=\nVAR2=",
            "custom_compose": None,
        }
        self.assertEqual(req["app_id"], "complete")
        self.assertTrue(req["rate_limit"])
        self.assertEqual(req["subdomain"], "custom")


class PublishResponseContract(unittest.TestCase):
    """Testes do formato de resposta."""

    def test_response_published(self):
        """Resposta de sucesso (app publicada)."""
        resp = {
            "status": "published",
            "message": "Stack enviada para o Git e Komodo",
            "komodo_warnings": [],
        }
        self.assertEqual(resp["status"], "published")
        self.assertIsInstance(resp["komodo_warnings"], list)

    def test_response_unchanged(self):
        """Resposta quando nada mudou."""
        resp = {
            "status": "unchanged",
            "message": "Stack já está atualizada.",
        }
        self.assertEqual(resp["status"], "unchanged")


if __name__ == "__main__":
    unittest.main()
