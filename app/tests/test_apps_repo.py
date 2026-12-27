"""O clone do repositório de apps some quando o painel é recriado: python -m unittest discover -s tests (dentro de app/)."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True)


class AppsRepoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.remote = self.root / "remoto"
        app = self.remote / "App" / "gitea"
        app.mkdir(parents=True)
        git("init", "-b", "main", cwd=self.remote)
        (app / "docker-compose.yml").write_text("services: {}\n")
        git("add", ".", cwd=self.remote)
        git("commit", "-m", "feat(app): publica gitea", cwd=self.remote)
        self.use(GIT_REPO_URL=str(self.remote), GIT_BRANCH="main", GITHUB_TOKEN="", REPO_DIR=self.root / "clone", _clone_failure=(0.0, ""))

    def use(self, **values):
        for name, value in values.items():
            patcher = mock.patch.object(main, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_baixa_o_repositorio_que_falta_ao_pedir_as_versoes(self):
        main._app_repo_ready("gitea")
        self.assertEqual([v["subject"] for v in main._app_versions("gitea")], ["feat(app): publica gitea"])

    def test_sem_repositorio_configurado_diz_que_falta_configurar(self):
        self.use(GIT_REPO_URL="")
        with self.assertRaises(HTTPException) as ctx:
            main._app_repo_ready("gitea")
        self.assertEqual(ctx.exception.status_code, 409)

    def test_clone_que_falha_avisa_e_nao_repete_a_cada_pedido(self):
        self.use(GIT_REPO_URL=str(self.root / "nao-existe"))
        with mock.patch.object(main, "_sync_apps_repo", side_effect=main._sync_apps_repo) as sync:
            for _ in range(2):
                with self.assertRaises(HTTPException) as ctx:
                    main._app_repo_ready("gitea")
                self.assertEqual(ctx.exception.status_code, 502)
        self.assertEqual(sync.call_count, 1)
        self.assertFalse(main.REPO_DIR.exists())

    def test_restaurar_com_a_versao_fixa_a_imagem_e_da_para_soltar(self):
        """O compose com a imagem exata não é igual a nenhuma versão: nenhuma é a atual, e aplicar a de origem volta à tag."""
        git("config", "receive.denyCurrentBranch", "ignore", cwd=self.remote)
        file = self.remote / "App" / "gitea" / "docker-compose.yml"
        text = "services:\n  gitea:\n    image: gitea/gitea:latest\n"
        for extra in ("", "    restart: always\n", "    restart: always\n    cpu_shares: 256\n"):
            file.write_text(text + extra)
            git("commit", "-am", "feat(app): publica gitea", cwd=self.remote)
        self.use(_komodo_sync_and_deploy=lambda *a: ([], ""), _log_activity=lambda *a: None,
                 _require_session=lambda r: None, _container_exists=lambda n: False)
        main._app_repo_ready("gitea")

        def shown():
            return [(v["current"], v["pinned"]) for v in main.app_versions("gitea", None)["versions"]][:3]

        self.assertEqual(shown(), [(True, False), (False, False), (False, False)])
        middle = main._app_versions("gitea")[1]["sha"]
        pin = "gitea/gitea:latest@sha256:" + "a" * 64
        main._apply_app_version("gitea", middle, "ana", True, pins={"gitea": pin})
        compose = main.REPO_DIR / "App" / "gitea" / "docker-compose.yml"
        self.assertIn(pin, compose.read_text())
        self.assertEqual(shown(), [(False, False), (False, True), (False, False)])
        self.assertEqual(main._git_version("gitea"), middle)

        main._apply_app_version("gitea", middle, "ana", True)
        self.assertNotIn("sha256", compose.read_text())
        self.assertEqual(shown(), [(False, False), (True, False), (False, False)])

        # Uma atualização desfeita aplica de novo o commit da restauração: a origem continua sendo a mesma.
        main._apply_app_version("gitea", middle, "ana", True, pins={"gitea": pin})
        restored = main._run_git(["rev-parse", "HEAD"], cwd=main.REPO_DIR).strip()
        compose.write_text(compose.read_text().replace("a" * 64, "b" * 64))
        main._run_git(["add", "."], cwd=main.REPO_DIR)
        main._commit_and_push("feat(app): gitea atualiza gitea latest (ana)")
        self.assertEqual(shown()[0], (True, False))
        main._apply_app_version("gitea", restored, "ana", True)
        self.assertEqual(shown(), [(False, False), (False, False), (False, True)])
        main._apply_app_version("gitea", middle, "ana", True)

        # Publicar de novo com a tag também solta a imagem.
        main._apply_app_version("gitea", middle, "ana", True, pins={"gitea": pin})
        compose.write_text(text)
        main._run_git(["add", "."], cwd=main.REPO_DIR)
        main._commit_and_push("feat(app): publica gitea via VerticeLab")
        self.assertEqual(shown()[0], (True, False))


class DirectHttpsTest(unittest.TestCase):
    """App que, por IP, só abre na porta HTTPS dele."""

    def setUp(self):
        app = {"origin": "curado", "port": 8080, "https_port": 8181}
        for target, value in (("CATALOG", {"calibre": app}), ("DOMAIN", ""), ("_host_ports_in_use", lambda a: (set(), []))):
            patcher = mock.patch.object(main, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(main.admin_sync, "read_setting", lambda k: "10.0.0.5")
        patcher.start()
        self.addCleanup(patcher.stop)

    def container(self, name, ports):
        bindings = {f"{inside}/tcp": [{"HostIp": "", "HostPort": str(host)}] for inside, host in ports.items()}
        c = mock.Mock(labels={}, attrs={"HostConfig": {"PortBindings": bindings}})
        c.name = name
        return c

    def test_instala_e_abre_pela_porta_https(self):
        req = main.PublishRequest(app_id="calibre", image="x/calibre:latest", port=8080, volumes=[], options={})
        compose = main._build_app_compose(req)
        self.assertIn('- "8080:8181"', compose)
        self.assertEqual(main._app_url(req, compose), "https://10.0.0.5:8080")

    def test_com_dominio_o_traefik_fala_https_na_porta_https(self):
        with mock.patch.object(main, "DOMAIN", "exemplo.com"):
            req = main.PublishRequest(app_id="calibre", image="x/calibre:latest", port=8080, volumes=[], auth_mode="public", options={})
            compose = main._build_app_compose(req)
            self.assertIn("loadbalancer.server.port=8181", compose)
            self.assertIn("loadbalancer.server.scheme=https", compose)
            self.assertIn("serversTransports.calibre-tls.insecureSkipVerify=true", compose)
            self.assertIn("loadbalancer.serversTransport=calibre-tls@docker", compose)

    def test_app_http_com_dominio_segue_sem_https(self):
        with mock.patch.object(main, "DOMAIN", "exemplo.com"), mock.patch.object(main, "CATALOG", {"outro": {"port": 8080}}):
            req = main.PublishRequest(app_id="outro", image="x/outro:latest", port=8080, volumes=[], auth_mode="public", options={})
            compose = main._build_app_compose(req)
            self.assertIn("loadbalancer.server.port=8080", compose)
            self.assertNotIn("scheme=https", compose)

    def test_link_do_container(self):
        url = lambda name, ports: main._extract_container_url(self.container(name, ports))  # noqa: E731
        self.assertEqual(url("calibre", {8080: 8082, 8181: 8181}), "https://10.0.0.5:8181")
        self.assertEqual(url("calibre", {8080: 8082}), "http://10.0.0.5:8082")
        self.assertEqual(url("outro", {8181: 8181}), "http://10.0.0.5:8181")


if __name__ == "__main__":
    unittest.main()
