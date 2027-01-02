"""Catálogo homologado: integração com IA e banco obrigatório (Nextcloud/Paperless).

python3 -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_options  # noqa: E402
import catalog  # noqa: E402
import main  # noqa: E402


def pedido(app_id, image, port, env=None, **extra):
    req = main.PublishRequest(app_id=app_id, image=image, port=port,
                              options={"env": env or []}, **extra)
    main._validate_publish_request(req)
    return req, main._build_app_compose(req)


class Catalogo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.apps, _ = catalog.load()

    def test_nextcloud_exige_postgres_no_catalogo(self):
        defaults = self.apps["nextcloud"]["defaults"]
        self.assertTrue(defaults["with_postgres"])
        self.assertIn("NEXTCLOUD_TRUSTED_DOMAINS", [e["name"] for e in defaults["env"]])
        self.assertEqual(self.apps["nextcloud"]["ai"]["kind"], "app")

    def test_paperless_exige_postgres_e_redis(self):
        defaults = self.apps["paperless-ngx"]["defaults"]
        self.assertTrue(defaults["with_postgres"] and defaults["with_redis"])
        self.assertIn("PAPERLESS_DBHOST", [e["name"] for e in defaults["db_env"]])

    def test_ia_env_homologada_com_variaveis_do_app(self):
        esperado = {
            "open-webui": "OPENAI_API_BASE_URL",
            "mealie": "OPENAI_BASE_URL",
            "karakeep": "OPENAI_BASE_URL",
            "linkwarden": "CUSTOM_OPENAI_BASE_URL",
            "librechat": "OPENAI_REVERSE_PROXY",
        }
        for app_id, base_url in esperado.items():
            ai = self.apps[app_id]["ai"]
            self.assertEqual(ai["kind"], "env", app_id)
            self.assertEqual(ai["env"]["base_url"], base_url, app_id)
            self.assertTrue(ai["env"]["api_key"] and ai["env"]["model"], app_id)

    def test_sem_ia_conhecida_fica_vazio(self):
        for app_id in ("wallabag", "archivebox", "flatnotes", "jellyfin"):
            self.assertEqual(self.apps[app_id]["ai"], {}, app_id)


class ComposeBanco(unittest.TestCase):
    def test_nextcloud_sobe_com_banco_healthcheck_e_depends(self):
        req, compose = pedido("nextcloud", "nextcloud:latest", 80,
                              env=[{"name": "NEXTCLOUD_TRUSTED_DOMAINS", "value": "nextcloud.exemplo.com"},
                                   {"name": "NEXTCLOUD_DB_PASSWORD", "value": "segredo", "secret": True}])
        self.assertTrue(req.with_postgres)
        for trecho in ("nextcloud-db:", "POSTGRES_HOST: \"nextcloud-db\"", "pg_isready",
                       "condition: service_healthy", "internal:", "NEXTCLOUD_TRUSTED_DOMAINS"):
            self.assertIn(trecho, compose)
        self.assertNotIn("localhost", compose)
        self.assertNotIn("segredo", compose)

    def test_paperless_com_postgres_redis_e_variaveis_dele(self):
        req, compose = pedido("paperless-ngx", "ghcr.io/paperless-ngx/paperless-ngx:latest", 8000,
                              env=[{"name": "PAPERLESS_NGX_DB_PASSWORD", "value": "segredo", "secret": True}])
        self.assertTrue(req.with_postgres and req.with_redis)
        for trecho in ("paperless-ngx-db:", "paperless-ngx-redis:", "PAPERLESS_DBHOST: \"paperless-ngx-db\"",
                       "PAPERLESS_REDIS: \"redis://paperless-ngx-redis:6379\"",
                       "POSTGRES_DB: paperless_ngx", "redis-cli"):
            self.assertIn(trecho, compose)
        # A senha do Paperless lê a mesma variável secreta do banco incluído.
        self.assertIn("${PAPERLESS_NGX_DB_PASSWORD:?", compose)
        self.assertNotIn("segredo", compose)

    def test_banco_em_localhost_e_recusado(self):
        with self.assertRaises(Exception) as ctx:
            pedido("mealie", "ghcr.io/mealie-recipes/mealie:latest", 9000,
                   env=[{"name": "POSTGRES_HOST", "value": "localhost"}])
        self.assertIn("localhost", ctx.exception.detail)

    def test_estado_lido_de_volta_do_compose(self):
        _, compose = pedido("nextcloud", "nextcloud:latest", 80,
                            env=[{"name": "NEXTCLOUD_TRUSTED_DOMAINS", "value": "n.exemplo.com"}])
        current = app_options.read(compose, "nextcloud", ["/var/www/html"])
        self.assertTrue(current["with_postgres"])
        self.assertFalse(current["with_redis"])


class ComposeIa(unittest.TestCase):
    def test_ia_ligada_injeta_env_e_guarda_estado_sem_chave(self):
        req, compose = pedido("open-webui", "ghcr.io/open-webui/open-webui:main", 8080,
                              ai={"enabled": True, "model": "codigo", "api_key": "chave-do-app"})
        for trecho in ('OPENAI_API_BASE_URL: "http://ai-gateway:8080/v1"', 'DEFAULT_MODELS: "codigo"',
                       "${OPENAI_API_KEY:?", "verticelab.ai.enabled=true", "verticelab.ai.model=codigo"):
            self.assertIn(trecho, compose)
        self.assertNotIn("chave-do-app", compose)
        self.assertEqual(app_options.secrets(req.options), {"OPENAI_API_KEY": "chave-do-app"})
        current = app_options.read(compose, "open-webui", ["/app/backend/data"])
        self.assertEqual(current["ai"], {"enabled": True, "model": "codigo",
                                         "endpoint": "http://ai-gateway:8080/v1"})

    def test_ia_desligada_tira_as_variaveis(self):
        _, compose = pedido("open-webui", "ghcr.io/open-webui/open-webui:main", 8080,
                            env=[{"name": "OPENAI_API_BASE_URL", "value": "http://ai-gateway:8080/v1"}],
                            ai={"enabled": False})
        self.assertNotIn("OPENAI_API_BASE_URL", compose)
        self.assertIn("verticelab.ai.enabled=false", compose)

    def test_ia_em_app_sem_integracao_e_recusada(self):
        with self.assertRaises(Exception):
            pedido("wallabag", "wallabag/wallabag:latest", 80, ai={"enabled": True})

    def test_modelo_fora_dos_alias_e_recusado(self):
        with self.assertRaises(Exception):
            pedido("mealie", "ghcr.io/mealie-recipes/mealie:latest", 9000,
                   ai={"enabled": True, "model": "gpt-qualquer"})


if __name__ == "__main__":
    unittest.main()
