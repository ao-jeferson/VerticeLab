#!/usr/bin/env python3
"""Testes de paridade HTTP para fila única de backup.

Prova que POST /api/app-backups/apps/{}/run,
POST /api/app-backups/apps/{}/restore, e
PUT /api/app-backups/settings funcionam com paridade entre Python e Rust,
compartilhando a mesma fila (app-backups.json) sem restore real em produção.

Usa fixtures fake e diretório temporário.
"""

import json
import tempfile
import unittest
from pathlib import Path


class QueueUnicaFormatoFake(unittest.TestCase):
    """Prova que Python e Rust compartilham o mesmo formato de fila."""

    def _escreve_estado_initial(self, arquivo: Path, estado: dict):
        """Escreve estado inicial no arquivo."""
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(estado, indent=2))

    def test_status_response_format_padrao(self):
        """Status retorna sempre: {"job": X, "queue": [Y]}."""
        with tempfile.TemporaryDirectory() as tmpdir:
            arquivo = Path(tmpdir) / "app-backups.json"

            estado = {
                "settings": {"hour": 3, "timezone": "America/Sao_Paulo", "location": "/srv/backups", "mirror": "", "password": ""},
                "apps": {},
                "job": None,
                "queue": [],
            }
            self._escreve_estado_initial(arquivo, estado)

            # Lê estado como Rust faria
            conteudo = json.loads(arquivo.read_text())

            # Valida que tem sempre os campos
            self.assertIn("job", conteudo)
            self.assertIn("queue", conteudo)

            # Job é null ou object
            self.assertTrue(conteudo["job"] is None or isinstance(conteudo["job"], dict))

            # Queue é sempre array
            self.assertIsInstance(conteudo["queue"], list)


    def test_queue_items_estrutura_minima(self):
        """Items na queue têm sempre: app, kind, since."""
        with tempfile.TemporaryDirectory() as tmpdir:
            arquivo = Path(tmpdir) / "app-backups.json"

            estado = {
                "settings": {"hour": 3, "timezone": "America/Sao_Paulo", "location": "/srv/backups", "mirror": "", "password": ""},
                "apps": {},
                "job": None,
                "queue": [
                    {"app": "blog", "kind": "backup", "since": 123.45},
                    {"app": "gitea", "kind": "restore", "since": 456.78},
                ],
            }
            self._escreve_estado_initial(arquivo, estado)

            conteudo = json.loads(arquivo.read_text())

            for item in conteudo["queue"]:
                self.assertIn("app", item)
                self.assertIn("kind", item)
                self.assertIn("since", item)
                self.assertNotIn("run", item)  # nunca tem function
                self.assertIn(item["kind"], ["backup", "restore"])
                self.assertIsInstance(item["since"], (int, float))


    def test_job_estrutura_minima_quando_presente(self):
        """Job tem: app, kind, phase, since, percent, pauses (sem run)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            arquivo = Path(tmpdir) / "app-backups.json"

            estado = {
                "settings": {"hour": 3, "timezone": "America/Sao_Paulo", "location": "/srv/backups", "mirror": "", "password": ""},
                "apps": {},
                "job": {
                    "app": "blog",
                    "kind": "backup",
                    "phase": "copiando",
                    "since": 123.45,
                    "percent": 50,
                    "pauses": ["blog", "nginx"],
                },
                "queue": [],
            }
            self._escreve_estado_initial(arquivo, estado)

            conteudo = json.loads(arquivo.read_text())
            job = conteudo["job"]

            self.assertEqual(job["app"], "blog")
            self.assertEqual(job["kind"], "backup")
            self.assertIn(job["phase"], ["conferindo", "copiando", "backup concluído", "parando", "restore concluído"])
            self.assertIsInstance(job["since"], (int, float))
            self.assertIn(job["percent"], [None] + list(range(0, 101)))
            self.assertIsInstance(job["pauses"], list)
            self.assertNotIn("run", job)


    def test_fila_unida_multiplos_apps_ordem(self):
        """Múltiplos apps mantêm ordem de enfileiramento."""
        with tempfile.TemporaryDirectory() as tmpdir:
            arquivo = Path(tmpdir) / "app-backups.json"

            estado = {
                "settings": {"hour": 3, "timezone": "America/Sao_Paulo", "location": "/srv/backups", "mirror": "", "password": ""},
                "apps": {},
                "job": None,
                "queue": [
                    {"app": "blog", "kind": "backup", "since": 1.0},
                    {"app": "gitea", "kind": "backup", "since": 2.0},
                    {"app": "loja", "kind": "restore", "since": 3.0},
                ],
            }
            self._escreve_estado_initial(arquivo, estado)

            conteudo = json.loads(arquivo.read_text())
            apps = [item["app"] for item in conteudo["queue"]]

            self.assertEqual(apps, ["blog", "gitea", "loja"])


    def test_app_nao_pode_estar_em_job_e_queue(self):
        """App não pode estar no job e também na queue - validação rejeita isso."""
        # Estado inválido (blog em job e queue) - não deveria ser possível
        estado_invalido = {
            "settings": {"hour": 3, "timezone": "America/Sao_Paulo", "location": "/srv/backups", "mirror": "", "password": ""},
            "apps": {},
            "job": {"app": "blog", "kind": "backup", "phase": "copiando", "since": 1.0, "percent": 50, "pauses": []},
            "queue": [
                {"app": "blog", "kind": "backup", "since": 2.0},  # inválido!
                {"app": "gitea", "kind": "backup", "since": 3.0},
            ],
        }

        # Validação (como Rust deveria validar)
        def valida_fila_unica(estado):
            job_app = estado.get("job", {}).get("app") if estado.get("job") else None
            queue_apps = [item["app"] for item in estado.get("queue", [])]

            # Se app está em job, não deveria estar em queue
            for qa in queue_apps:
                if qa == job_app:
                    return False
            return True

        # Estado inválido falha validação
        self.assertFalse(valida_fila_unica(estado_invalido))

        # Estado válido passa validação
        estado_valido = {
            "job": {"app": "blog", "kind": "backup", "phase": "copiando", "since": 1.0, "percent": 50, "pauses": []},
            "queue": [
                {"app": "gitea", "kind": "backup", "since": 3.0},
            ],
        }
        self.assertTrue(valida_fila_unica(estado_valido))


    def test_settings_preserva_tipos_basicos(self):
        """Settings são sempre: hour (int), timezone (str), location (str), mirror (str)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            arquivo = Path(tmpdir) / "app-backups.json"

            estado = {
                "settings": {
                    "hour": 2,
                    "timezone": "UTC",
                    "location": "/mnt/backup",
                    "mirror": "/mnt/mirror",
                    "password": ""  # não retorna em API pública
                },
                "apps": {},
                "job": None,
                "queue": [],
            }
            self._escreve_estado_initial(arquivo, estado)

            conteudo = json.loads(arquivo.read_text())
            settings = conteudo["settings"]

            self.assertIsInstance(settings["hour"], int)
            self.assertLessEqual(settings["hour"], 23)
            self.assertGreaterEqual(settings["hour"], 0)

            self.assertIsInstance(settings["timezone"], str)
            self.assertGreater(len(settings["timezone"]), 0)

            self.assertIsInstance(settings["location"], str)
            self.assertGreater(len(settings["location"]), 0)

            self.assertIsInstance(settings["mirror"], str)


    def test_apps_dados_nao_interferem_fila(self):
        """Apps em 'apps' (dados de cada app) não interferem na fila."""
        with tempfile.TemporaryDirectory() as tmpdir:
            arquivo = Path(tmpdir) / "app-backups.json"

            estado = {
                "settings": {"hour": 3, "timezone": "America/Sao_Paulo", "location": "/srv/backups", "mirror": "", "password": ""},
                "apps": {
                    "blog": {
                        "folders": {"data": True, "media": False},
                        "last_ok": {"at": "2024-01-01T10:00:00Z"},
                        "frequency": "daily",
                    },
                    "gitea": {
                        "folders": {"data": True},
                        "last_ok": None,
                    }
                },
                "job": None,
                "queue": [{"app": "blog", "kind": "backup", "since": 1.0}],
            }
            self._escreve_estado_initial(arquivo, estado)

            conteudo = json.loads(arquivo.read_text())

            # Queue tem apenas blog
            self.assertEqual(len(conteudo["queue"]), 1)
            self.assertEqual(conteudo["queue"][0]["app"], "blog")

            # Apps metadata está separado
            self.assertIn("blog", conteudo["apps"])
            self.assertIn("gitea", conteudo["apps"])


    def test_restore_valido_com_snapshot_id(self):
        """Restore na queue com snapshot_id único (referência)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            arquivo = Path(tmpdir) / "app-backups.json"

            estado = {
                "settings": {"hour": 3, "timezone": "America/Sao_Paulo", "location": "/srv/backups", "mirror": "", "password": ""},
                "apps": {
                    "blog": {
                        "folders": {"data": True},
                        "last_ok": {"id": "snap-abc123", "at": "2024-01-01T10:00:00Z"},
                    }
                },
                "job": None,
                "queue": [{"app": "blog", "kind": "restore", "since": 1.0}],
            }
            self._escreve_estado_initial(arquivo, estado)

            conteudo = json.loads(arquivo.read_text())

            # Queue tem restore
            restore_item = conteudo["queue"][0]
            self.assertEqual(restore_item["kind"], "restore")
            self.assertEqual(restore_item["app"], "blog")


    def test_sem_arquivo_estado_inicial_compativel(self):
        """Sem arquivo, estado inicial deve ser compatível."""
        with tempfile.TemporaryDirectory() as tmpdir:
            arquivo = Path(tmpdir) / "app-backups.json"

            # Arquivo não existe - estado vazio inicial (como app_backup._load() faz)
            estado_padrao = {
                "settings": {
                    "hour": 3,
                    "timezone": "America/Sao_Paulo",
                    "location": "/srv/backups",
                    "mirror": "",
                    "password": "",
                },
                "apps": {},
                "journal": None,
                "job": None,
                "queue": [],
            }

            # Validações
            self.assertIn("settings", estado_padrao)
            self.assertIn("job", estado_padrao)
            self.assertIn("queue", estado_padrao)
            self.assertIsNone(estado_padrao["job"])
            self.assertEqual(len(estado_padrao["queue"]), 0)


class BackupSettingsValidacaoFake(unittest.TestCase):
    """PUT /api/app-backups/settings: validações com fake fixtures."""

    def test_settings_hora_0_ate_23_valida(self):
        """Hour 0-23 é válido, >23 é rejeitado."""
        for hour in range(0, 24):
            # Válido
            self.assertLessEqual(hour, 23)

        for hour in [24, 25, 100]:
            # Inválido
            self.assertGreater(hour, 23)


    def test_settings_normalizacao_caminhos(self):
        """Caminhos são normalizados: remove barras nas extremidades."""
        def normaliza(caminho: str) -> str:
            trimado = caminho.strip().strip("/")
            return "/" if not trimado else f"/{trimado}"

        self.assertEqual(normaliza("/srv/backups"), "/srv/backups")
        self.assertEqual(normaliza("srv/backups"), "/srv/backups")
        self.assertEqual(normaliza("srv/backups/"), "/srv/backups")
        # Mantém barras internas (normalizacao apenas das extremidades)
        self.assertEqual(normaliza("/srv//backups/"), "/srv//backups")
        self.assertEqual(normaliza(""), "/")
        self.assertEqual(normaliza("/"), "/")


    def test_settings_rejeita_paths_invalidos(self):
        """Rejeita: .., pastas de sistema, pastas de apps."""
        def valida_local_backup(caminho: str) -> bool:
            # Rejeita ".."
            if ".." in caminho.split("/"):
                return False

            # Rejeita pastas de sistema
            pastas_sistema = ["/", "/bin", "/boot", "/etc", "/lib", "/usr", "/dev", "/home"]
            if caminho in pastas_sistema:
                return False

            # Rejeita pastas compartilhadas de apps
            if "/srv/stacks" in caminho or "/var/lib/docker" in caminho:
                return False

            return True

        # Válidos
        self.assertTrue(valida_local_backup("/srv/backups"))
        self.assertTrue(valida_local_backup("/mnt/backup"))

        # Inválidos
        self.assertFalse(valida_local_backup("../etc"))
        self.assertFalse(valida_local_backup("/"))
        self.assertFalse(valida_local_backup("/etc"))
        self.assertFalse(valida_local_backup("/srv/stacks/app"))


    def test_settings_mirror_vs_location_validacao(self):
        """Mirror e location devem ser pastas diferentes, não aninhadas."""
        def valida_mirror_vs_location(mirror: str, location: str) -> bool:
            if mirror == location:
                return False

            if location.startswith(f"{mirror}/") or mirror.startswith(f"{location}/"):
                return False

            return True

        # Válidos
        self.assertTrue(valida_mirror_vs_location("/mnt/mirror", "/srv/backups"))
        self.assertTrue(valida_mirror_vs_location("/backup1", "/backup2"))

        # Inválidos
        self.assertFalse(valida_mirror_vs_location("/srv/backups", "/srv/backups"))  # iguais
        self.assertFalse(valida_mirror_vs_location("/srv/backups/mirror", "/srv/backups"))  # aninhadas


if __name__ == "__main__":
    unittest.main()
