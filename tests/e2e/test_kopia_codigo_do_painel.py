"""Teste de ponta a ponta com o código do painel (app/kopia.py) e o Kopia 0.23.1 de verdade.

Só roda com KOPIA_E2E=1 (o job do GitHub Actions define). O painel chama o Kopia por host_helper, que
usa a API do Docker; aqui trocamos isso por um `docker run` direto com a mesma imagem. Assim a cópia
e a restauração passam pelo mesmo caminho de código que o painel usa.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "app"
sys.path.insert(0, str(APP))

IMAGE = os.getenv("KOPIA_IMAGE", "kopia/kopia:0.23.1")


def docker_run(argv, *, mounts=(), volumes=None, environment=None, timeout=None, cap_add=(), **_):
    """Mesmo contrato de host_helper.run: código, stdout e stderr; código diferente de zero não levanta."""
    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}", "--tmpfs", "/tmp"]
    for k, v in (environment or {}).items():
        cmd += ["-e", f"{k}={v}"]
    for host, spec in (volumes or {}).items():
        cmd += ["-v", f"{host}:{spec['bind']}:{spec.get('mode', 'rw')}"]
    for m in mounts:
        ro = ":ro" if m.get("ReadOnly") else ""
        cmd += ["-v", f"{m['Source']}:{m['Target']}{ro}"]
    cmd += [IMAGE, *argv[1:]]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout or 600)
    return type("R", (), {"code": done.returncode, "stdout": done.stdout, "stderr": done.stderr})()


@unittest.skipUnless(os.getenv("KOPIA_E2E") == "1", "só no job do Kopia (KOPIA_E2E=1)")
class CopiaERestauracaoPeloPainel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.location = self.tmp / "backups"
        self.location.mkdir()
        self.config = self.tmp / "config"
        self.config.mkdir()
        self.pasta = self.tmp / "dados-do-app"
        (self.pasta / "sub").mkdir(parents=True)
        (self.pasta / "video.bin").write_bytes(os.urandom(64 * 1024))
        (self.pasta / "sub" / "app.env").write_text("TOKEN=valor-de-teste\n")
        self.destino = self.tmp / "restaurado"
        self.destino.mkdir()

        import kopia

        self.kopia = kopia
        self.patches = [
            mock.patch.object(kopia.host_helper, "run", side_effect=docker_run),
            mock.patch.object(kopia, "CONFIG_DIR", str(self.config)),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        subprocess.run(["docker", "run", "--rm", "-v", f"{self.tmp}:/w", "--entrypoint", "sh", IMAGE,
                        "-c", "chmod -R u+rwX /w"], capture_output=True)
        import shutil

        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_copia_do_painel_volta_igual(self):
        kopia = self.kopia
        repo = kopia.Repository(str(self.location), "senha-de-teste-do-e2e")
        repo.create()
        folder = {"key": "dados", "kind": "bind", "source": str(self.pasta), "path": "/dados"}
        made = repo.snapshot("app-teste", [folder], {"motivo": "teste"}, "{}")
        repo.verify(made["id"], 100)

        place = "/apps/restaurar/dados"
        destino_folder = {"key": "dados", "kind": "bind", "source": str(self.destino), "path": "/dados"}
        repo._run(
            ["restore", f"{made['root']}/dados", place, "--delete-extra", "--no-progress"],
            mounts=[kopia.folder_mount(destino_folder, place, False)],
            caps=("CHOWN", "FOWNER", "FSETID", "MKNOD"),
            timeout=kopia.LONG,
        )
        self.assertEqual((self.destino / "video.bin").read_bytes(), (self.pasta / "video.bin").read_bytes())
        self.assertEqual((self.destino / "sub" / "app.env").read_text(), "TOKEN=valor-de-teste\n")



@unittest.skipUnless(os.getenv("KOPIA_E2E") == "1", "só no job do Kopia (KOPIA_E2E=1)")
class MidiaEmRepositorioProprio(CopiaERestauracaoPeloPainel):
    """Fase 1 da mídia por app: pasta marcada vai para um segundo repositório, e a restauração junta os dois.
    Cópias feitas antes da marcação (só no repositório principal) continuam voltando iguais."""

    def setUp(self):
        super().setUp()
        self.midia_pasta = self.tmp / "midia-do-app"
        (self.midia_pasta / "fotos").mkdir(parents=True)
        (self.midia_pasta / "fotos" / "capa.bin").write_bytes(os.urandom(32 * 1024))
        self.midia_location = self.tmp / "midia"
        self.midia_location.mkdir()
        # Destino separado: a restauração da pasta principal apaga o que não estiver nela.
        self.midia_destino = self.tmp / "restaurado-midia"
        self.midia_destino.mkdir()

    def test_copia_antiga_volta_igual_depois_de_criar_o_repositorio_de_midia(self):
        kopia = self.kopia
        repo = kopia.Repository(str(self.location), "senha-de-teste-do-e2e")
        repo.create()
        dados = {"key": "dados", "kind": "bind", "source": str(self.pasta), "path": "/dados"}
        antiga = repo.snapshot("app-teste", [dados], {"motivo": "antes"}, "{}")
        repo.verify(antiga["id"], 100)

        # Criar o repositório de mídia não pode mexer na cópia antiga.
        midia_repo = kopia.Repository(str(self.midia_location), "senha-de-teste-do-e2e")
        midia_repo.create()

        destino_dados = {"key": "dados", "kind": "bind", "source": str(self.destino), "path": "/dados"}
        repo.restore(antiga["root"], [(dados, destino_dados)])
        self.assertEqual((self.destino / "video.bin").read_bytes(), (self.pasta / "video.bin").read_bytes())
        self.assertEqual((self.destino / "sub" / "app.env").read_text(), "TOKEN=valor-de-teste\n")

    def test_pasta_marcada_volta_junto_com_o_repositorio_principal(self):
        kopia = self.kopia
        repo = kopia.Repository(str(self.location), "senha-de-teste-do-e2e")
        repo.create()
        midia_repo = kopia.Repository(str(self.midia_location), "senha-de-teste-do-e2e")
        midia_repo.create()

        dados = {"key": "dados", "kind": "bind", "source": str(self.pasta), "path": "/dados"}
        midia = {"key": "midia", "kind": "bind", "source": str(self.midia_pasta), "path": "/midia"}
        copia_dados = repo.snapshot("app-teste", [dados], {"motivo": "principal"}, "{}")
        copia_midia = midia_repo.snapshot("app-teste", [midia], {"motivo": "midia"}, "{}")
        repo.verify(copia_dados["id"], 100)
        midia_repo.verify(copia_midia["id"], 100)

        destino_dados = {"key": "dados", "kind": "bind", "source": str(self.destino), "path": "/dados"}
        destino_midia = {"key": "midia", "kind": "bind", "source": str(self.midia_destino), "path": "/midia"}
        repo.restore(copia_dados["root"], [(dados, destino_dados)])
        midia_repo.restore(copia_midia["root"], [(midia, destino_midia)])

        self.assertEqual((self.destino / "video.bin").read_bytes(), (self.pasta / "video.bin").read_bytes())
        self.assertEqual(
            (self.midia_destino / "fotos" / "capa.bin").read_bytes(),
            (self.midia_pasta / "fotos" / "capa.bin").read_bytes(),
        )
        # A mídia não pode ficar no repositório principal.
        self.assertFalse(any(s["id"] == copia_midia["id"] for s in repo.snapshots("app-teste")))


if __name__ == "__main__":
    unittest.main()
