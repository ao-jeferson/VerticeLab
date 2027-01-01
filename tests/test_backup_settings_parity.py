"""Testes de validação do contrato para PUT /api/app-backups/settings.

PUT /api/app-backups/settings é rota pendente (observada, sem paridade exigida).
Este teste valida o esquema de resposta sem fazer testes de paridade entre Rust e Python.
Rota será liberada e incluída em EXIGIDAS quando a implementação Rust estiver pronta.
"""

import json
import unittest


class BackupSettingsContrato(unittest.TestCase):
    """Valida contrato de PUT /api/app-backups/settings em fixture."""

    def test_fixture_valida_tem_campos_obrigatorios(self):
        """Fixture de testes deve ter estrutura correta."""
        fixture_file = "tests/fixtures/backup_settings_casos.json"

        with open(fixture_file) as f:
            dados = json.load(f)

        casos = dados.get("casos", [])
        self.assertGreater(len(casos), 0, "Fixture deve ter casos")

        for caso in casos:
            self.assertIn("id", caso)
            self.assertIn("description", caso)
            self.assertIn("method", caso)
            self.assertEqual(caso["method"], "PUT")
            self.assertIn("path", caso)
            self.assertEqual(caso["path"], "/api/app-backups/settings")
            self.assertIn("request", caso)
            self.assertIn("expected_status", caso)

            if caso["expected_status"] == 200:
                self.assertIn("expected_response", caso)
            else:
                self.assertIn("expected_error", caso)

    def test_settings_request_tem_campos_obrigatorios(self):
        """Fixture request deve ter os campos de configuração."""
        fixture_file = "tests/fixtures/backup_settings_casos.json"

        with open(fixture_file) as f:
            dados = json.load(f)

        casos = dados.get("casos", [])

        for caso in casos:
            req = caso["request"]
            self.assertIn("hour", req)
            self.assertIn("timezone", req)
            self.assertIn("location", req)
            self.assertIn("mirror", req)


if __name__ == "__main__":
    unittest.main()
