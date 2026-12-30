"""Mídia por app com o Kopia 0.23.1 de verdade: copiar, restaurar junto, restaurar cópia sem mídia,
e queda no meio seguida da recuperação. Só roda com KOPIA_E2E=1 (o job do GitHub Actions define).

Usa o mesmo caminho de código do painel (app/kopia.py e app/app_backup.py); o Docker é trocado por
`docker run` direto, como em test_kopia_codigo_do_painel.py.
"""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_kopia_codigo_do_painel import docker_run  # noqa: E402

APP = Path(__file__).resolve().parents[2] / "app"
sys.path.insert(0, str(APP))

SENHA_PRINCIPAL = "senha-principal-do-e2e"
SENHA_MIDIA = "senha-da-midia-do-e2e"


@unittest.skipUnless(os.getenv("KOPIA_E2E") == "1", "só no job do Kopia (KOPIA_E2E=1)")
class MidiaComKopiaReal(unittest.TestCase):
    def setUp(self):
        import app_backup
        import kopia

        self.ab, self.kopia = app_backup, kopia
        self.tmp = Path(tempfile.mkdtemp())
        self.location = self.tmp / "backups"
        self.location.mkdir()
        self.config = self.tmp / "config"
        self.config.mkdir()

        self.dados = self.tmp / "dados-app"
        (self.dados / "sub").mkdir(parents=True)
        (self.dados / "video.bin").write_bytes(os.urandom(32 * 1024))
        (self.dados / "sub" / "app.env").write_text("TOKEN=do-backup\n")
        self.midia = self.tmp / "midia-app"
        (self.midia / "fotos").mkdir(parents=True)
        (self.midia / "fotos" / "capa.bin").write_bytes(os.urandom(16 * 1024))

        self.dest_dados = self.tmp / "dest-dados"
        self.dest_dados.mkdir()
        self.dest_midia = self.tmp / "dest-midia"
        self.dest_midia.mkdir()

        self.folder_dados = {"key": "dados", "kind": "bind", "source": str(self.dados), "path": "/dados"}
        self.folder_midia = {"key": "midia", "kind": "bind", "source": str(self.midia), "path": "/midia"}
        self.target_dados = {"key": "dados", "kind": "bind", "source": str(self.dest_dados), "path": "/dados"}
        self.target_midia = {"key": "midia", "kind": "bind", "source": str(self.dest_midia), "path": "/midia"}

        self.state = {
            "settings": {"location": str(self.location), "password": SENHA_PRINCIPAL, "mirror": ""},
            "media": {"app-teste": {"password": SENHA_MIDIA}},
            "apps": {}, "journal": None,
        }
        self.patches = [
            mock.patch.object(kopia.host_helper, "run", side_effect=docker_run),
            mock.patch.object(kopia, "CONFIG_DIR", str(self.config)),
        ]
        for p in self.patches:
            p.start()

        self.principal = kopia.Repository(str(self.location), SENHA_PRINCIPAL)
        self.principal.create()
        # Como o painel faz antes de criar o repositório de mídia: a pasta precisa existir.
        Path(app_backup.media_location(str(self.location), "app-teste")).mkdir(parents=True)
        self.midia_repo = kopia.Repository(app_backup.media_location(str(self.location), "app-teste"), SENHA_MIDIA)
        self.midia_repo.create()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _copia_completa(self):
        """Backup como o painel faz: principal e mídia, a mídia ligada ao principal pela tag."""
        main = self.principal.snapshot("app-teste", [self.folder_dados], {"motivo": "manual"}, "{}")
        media = self.midia_repo.snapshot("app-teste", [self.folder_midia],
                                         {"motivo": "manual", "principal": main["id"]}, "{}")
        return main, media

    def test_copiar_e_restaurar_junto(self):
        main, media = self._copia_completa()
        self.principal.verify(main["id"], 100)
        self.midia_repo.verify(media["id"], 100)
        self.principal.restore(main["root"], [(self.folder_dados, self.target_dados)])
        self.midia_repo.restore(media["root"], [(self.folder_midia, self.target_midia)])
        self.assertEqual((self.dest_dados / "video.bin").read_bytes(), (self.dados / "video.bin").read_bytes())
        self.assertEqual((self.dest_midia / "fotos" / "capa.bin").read_bytes(), (self.midia / "fotos" / "capa.bin").read_bytes())

    def test_restaurar_copia_sem_midia_nao_mexe_na_midia_atual(self):
        main = self.principal.snapshot("app-teste", [self.folder_dados], {"motivo": "antes-da-midia"}, "{}")
        (self.dest_midia / "atual.txt").write_text("mídia que já está no servidor\n")
        self.assertIsNone(self.ab._media_copy_of(self.state, "app-teste", {"id": main["id"]}))
        self.principal.restore(main["root"], [(self.folder_dados, self.target_dados)])
        self.assertEqual((self.dest_midia / "atual.txt").read_text(), "mídia que já está no servidor\n")
        self.assertEqual((self.dest_dados / "sub" / "app.env").read_text(), "TOKEN=do-backup\n")

    def _queda(self, depois_da_midia: bool):
        main, media = self._copia_completa()
        (self.dest_dados / "antes.txt").write_text("dados de antes\n")
        (self.dest_midia / "antes-midia.txt").write_text("mídia de antes\n")

        # Etapas da restauração, como o painel grava: cópias de segurança e diário antes de mexer nas pastas.
        safe_main = self.principal.snapshot("app-teste", [self.target_dados], {"motivo": "antes de restaurar"}, "{}")
        safe_media = self.midia_repo.snapshot("app-teste", [self.target_midia], {"motivo": "antes de restaurar"}, "{}")
        undo = {
            "root": safe_main["root"],
            "folders": [{k: t[k] for k in ("key", "kind", "source")} for t in [self.target_dados]],
            "midia": {"app": "app-teste", "root": safe_media["root"],
                      "folders": [{k: t[k] for k in ("key", "kind", "source")} for t in [self.target_midia]]},
        }
        self.state["journal"] = {"app": "app-teste", "stopped": [], "undo": undo}

        # A queda acontece depois da restauração do principal, e depois ou não da mídia.
        self.principal.restore(main["root"], [(self.folder_dados, self.target_dados)])
        self.assertFalse((self.dest_dados / "antes.txt").exists())
        if depois_da_midia:
            self.midia_repo.restore(media["root"], [(self.folder_midia, self.target_midia)])
            self.assertFalse((self.dest_midia / "antes-midia.txt").exists())

        # Recuperação, como a do painel ao subir de novo.
        self.ab._undo_restore(self.state, self.state["journal"]["undo"])

        self.assertEqual((self.dest_dados / "antes.txt").read_text(), "dados de antes\n")
        self.assertFalse((self.dest_dados / "video.bin").exists())
        self.assertEqual((self.dest_midia / "antes-midia.txt").read_text(), "mídia de antes\n")

    def test_queda_antes_da_midia_recuperacao_devolve_os_dois(self):
        self._queda(depois_da_midia=False)

    def test_queda_depois_da_midia_recuperacao_devolve_os_dois(self):
        self._queda(depois_da_midia=True)

if __name__ == "__main__":
    unittest.main()
