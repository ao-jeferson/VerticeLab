"""[Authelia Paridade] GET /api/authelia/plan: lógica no Python validada, resposta igual no Rust.

Testa que build_plan do Python gera o mesmo resultado esperado pelo Rust.
Sem HTTP: chama a função Python diretamente com cases pré-definidos.

python3 -m unittest discover tests -p test_authelia_plan_parity.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))

import authelia_sso  # noqa: E402


class AutheliaParidade(unittest.TestCase):
    def test_sem_dominio_nao_monta_plano(self):
        plan = authelia_sso.build_plan(
            "/srv/stacks/authelia/authelia", "", "", "", []
        )
        self.assertIsNone(plan)

    def test_dominio_placeholder_nao_monta_plano(self):
        plan = authelia_sso.build_plan(
            "/srv/stacks/authelia/authelia", "DOMAIN=seudominio.com\n", "", "", []
        )
        self.assertIsNone(plan)

    def test_dominio_real_monta_plano_com_usuarios(self):
        usuarios = [
            ("jef", "$scrypt$ln=14,r=8,p=1$c2FsdA$aGFzaA", True),
            ("ana", "$scrypt$ln=14,r=8,p=1$c2FsdA$b3V0cmE", False),
        ]
        plan = authelia_sso.build_plan(
            "/srv/stacks/authelia/authelia", "DOMAIN=exemplo.com.br\n", "", "", usuarios
        )
        self.assertIsNotNone(plan)
        self.assertEqual(plan.domain, "exemplo.com.br")
        self.assertEqual(len(plan.files), 2)
        self.assertIn("configuration.yml", plan.files[0][0])
        self.assertIn("users_database.yml", plan.files[1][0])

        # Diff deve estar mascarado
        for path, old, new in plan.files:
            self.assertNotIn("$scrypt$", new, f"Hash vazou em {path}")
            self.assertIn("<segredo>", new, f"Segredo não foi mascarado em {path}")

    def test_reutiliza_segredos_existentes(self):
        usuarios = [("jef", "$scrypt$x", True)]

        # Simula .env com segredos já definidos
        env_com_segredos = (
            "DOMAIN=exemplo.com.br\n"
            "AUTHELIA_SESSION_SECRET=segredo-session-fixo\n"
            "AUTHELIA_JWT_SECRET=segredo-jwt-fixo\n"
            "AUTHELIA_STORAGE_KEY=segredo-storage-fixo\n"
        )

        plan = authelia_sso.build_plan(
            "/srv/stacks/authelia/authelia", env_com_segredos, "", "", usuarios
        )

        # Não deve adicionar segredos se já existem
        env_keys = [k for k, _ in plan.env_updates]
        self.assertNotIn("AUTHELIA_SESSION_SECRET", env_keys)
        self.assertNotIn("AUTHELIA_JWT_SECRET", env_keys)


if __name__ == "__main__":
    unittest.main()
