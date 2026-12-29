"""Versões do app: o que o commit guarda e o que a tela mostra, com um repositório Git de verdade."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import main  # noqa: E402
import version_notes as notes  # noqa: E402

A = "services:\n  app:\n    image: x/app:1\n    environment:\n      TZ: a\n      SENHA: segredo\n"
B = "services:\n  app:\n    image: x/app:2\n    environment:\n      TZ: b\n      SENHA: outro\n    volumes:\n      - /srv/a:/data\n  app-db:\n    image: postgres:16\n"


class VersionNotesTest(unittest.TestCase):
    def test_mudancas_nomeiam_variavel_sem_mostrar_valor(self):
        found = notes.changes(A, B)
        self.assertEqual(found, ["Entra o serviço app-db (postgres:16)", "Imagem em app: x/app:1 passa a x/app:2",
                                 "Entra a pasta /data em app", "Muda o valor da variável SENHA em app",
                                 "Muda o valor da variável TZ em app"])
        self.assertFalse(any(v in item for item in found for v in ("segredo", "outro")))
        self.assertEqual(notes.changes(A, A), [])
        self.assertEqual(notes.changes("services: [", A), ["Entra o serviço app (x/app:1)"])

    def test_descricao_vai_e_volta(self):
        text = notes.message("feat(app): publica app", "dona", "Loja", {}, {"app": "x/app:1@sha256:a"}, ["Muda o endereço"])
        found = notes.parse(text.split("\n\n", 1)[1])
        self.assertEqual(found, {"by": "dona", "origin": "Loja", "installed": [], "entering": ["app: x/app:1@sha256:a"], "changes": ["Muda o endereço"]})
        self.assertIsNone(notes.parse("feito à mão")["installed"])

    def test_versoes_do_git(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo, path = Path(tmp.name), Path(tmp.name) / main.APPS_DIR / "app" / "docker-compose.yml"
        path.parent.mkdir(parents=True)
        run = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)  # noqa: E731
        run("init", "-q", "-b", "main"), run("config", "user.name", "Outra"), run("config", "user.email", "a@b")
        path.write_text(A), run("add", "-A"), run("commit", "-qm", "feat(app): publica app via VerticeLab")
        with mock.patch.object(main, "REPO_DIR", repo), mock.patch.object(main, "_running_refs", return_value={"app": "x/app:1@sha256:velho"}), \
                mock.patch.object(main, "_with_digests", side_effect=lambda i: {s: f"{r}@sha256:novo" for s, r in i.items()}):
            path.write_text(B), run("add", "-A")
            main._commit(main._version_message("feat(app): publica app via VerticeLab", "app", "dona", "Loja", A, B))
            versions = main._app_versions("app")
            new = main._version_detail("app", versions[0], versions[1])
            old = main._version_detail("app", versions[1], None)
        self.assertEqual((new["by"], new["origin"], new["installed"]), ("dona", "Loja", ["app: x/app:1@sha256:velho"]))
        self.assertEqual(new["images"][0], {"service": "app", "image": "x/app:2", "digest": "sha256:novo"})
        self.assertIn("Imagem em app: x/app:1 passa a x/app:2", new["changes"])
        self.assertEqual((old["by"], old["origin"], old["installed"], old["images"][0]["digest"]), ("Outra", "Loja", None, ""))


if __name__ == "__main__":
    unittest.main()
