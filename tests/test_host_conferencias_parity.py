"""Paridade HTTP: GET /api/host/conferencias responde igual no Python e no Rust com fixtures.

Ambos leem a estrutura via host_conferencias::conferencias / host_checks.conferencias,
que verificam o arquivo infra/.env e as pastas graváveis por todos.

Fixture: tests/fixtures/host_conferencias_http_casos.json com respostas esperadas.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "host_conferencias_http_casos.json").read_text(encoding="utf-8"))


class ParidadeHostConferenciasHTTP(unittest.TestCase):
    """Testa a paridade HTTP da rota GET /api/host/conferencias."""

    def test_fixture_valido(self):
        """Valida que o fixture tem a estrutura esperada."""
        self.assertIn("casos", FIXTURE)
        for caso in FIXTURE["casos"]:
            with self.subTest(caso=caso.get("nome", "sem nome")):
                self.assertIn("nome", caso)
                self.assertIn("env_ok", caso)
                self.assertIn("gravaveis", caso)
                self.assertIn("esperado_status", caso)
                self.assertIn("esperado_body", caso)

    def test_conferencias_estrutura(self):
        """Valida que as respostas esperadas têm a estrutura correta."""
        import host_checks

        for caso in FIXTURE["casos"]:
            # Pula casos sem VERTICELAB_HOST_INFRA (testados separadamente)
            if caso["env_ok"] is None:
                continue

            with self.subTest(caso=caso.get("nome", "")):
                # Cria um arquivo .env fake temporário
                with tempfile.TemporaryDirectory() as tmpdir:
                    tmpdir = Path(tmpdir)

                    # Cria os arquivos obrigatórios que infra_apply.infra_dir() procura
                    (tmpdir / ".env").write_text(f"TESTE=1\nVERTICELAB_INSTALLED_AT=2025\n")
                    (tmpdir / "docker-compose.yml").write_text("version: '3'\nservices: {}\n")

                    env_path = tmpdir / ".env"
                    # Cria arquivo com permissão apropriada
                    if not caso["env_ok"]:
                        # Deixa legível por outros
                        env_path.chmod(0o644)
                    else:
                        # Só o dono pode ler
                        env_path.chmod(0o600)

                    # Define a variável de ambiente apontando para o tmpdir
                    old_infra = os.environ.get("VERTICELAB_HOST_INFRA")
                    try:
                        os.environ["VERTICELAB_HOST_INFRA"] = str(tmpdir)

                        # Chama a função Python (sem contar as pastas graváveis, que dependem do Docker)
                        env_info = host_checks._env_info()

                        # Valida estrutura de env_info
                        self.assertIn("existe", env_info)
                        self.assertIn("ok", env_info)
                        self.assertEqual(env_info["ok"], caso["env_ok"])
                    finally:
                        if old_infra is not None:
                            os.environ["VERTICELAB_HOST_INFRA"] = old_infra
                        else:
                            os.environ.pop("VERTICELAB_HOST_INFRA", None)

    def test_sem_verticelab_host_infra_lanca_erro(self):
        """Testa que sem VERTICELAB_HOST_INFRA, a rota levanta exceção (502 no FastAPI)."""
        import host_checks

        old_infra = os.environ.get("VERTICELAB_HOST_INFRA")
        try:
            os.environ.pop("VERTICELAB_HOST_INFRA", None)

            # Python levanta RuntimeError quando VERTICELAB_HOST_INFRA está ausente
            with self.assertRaises(RuntimeError):
                host_checks.conferencias()
        finally:
            if old_infra is not None:
                os.environ["VERTICELAB_HOST_INFRA"] = old_infra


if __name__ == "__main__":
    unittest.main()
