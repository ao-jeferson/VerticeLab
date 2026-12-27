"""python -m unittest discover -s tests (dentro de app/). Dados fictícios: nada de servidor real."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app_options
import importer


def container(name, image="ghcr.io/exemplo/app:1.2", env=None, ports=None, mounts=None, host=None, labels=None):
    return {
        "Name": f"/{name}",
        "Config": {
            "Image": image,
            "Env": env if env is not None else ["PATH=/usr/bin", "TZ=America/Sao_Paulo", "DB_PASSWORD=senha-teste-123"],
            "Labels": labels or {},
            "ExposedPorts": {"80/tcp": {}},
        },
        "HostConfig": {
            "PortBindings": ports if ports is not None else {"80/tcp": [{"HostIp": "", "HostPort": "8080"}]},
            "RestartPolicy": {"Name": "always"},
            "NetworkMode": "bridge",
            **(host or {}),
        },
        "Mounts": mounts if mounts is not None else [
            {"Type": "bind", "Source": "/mnt/antigo/exemplo", "Destination": "/config", "RW": True},
            {"Type": "volume", "Name": "exemplo_cache", "Destination": "/var/cache/app", "RW": True},
        ],
    }


class ParseTest(unittest.TestCase):
    def test_rejects_non_json(self):
        with self.assertRaises(ValueError):
            importer.parse("não é json")

    def test_rejects_output_without_containers(self):
        with self.assertRaises(ValueError):
            importer.parse(json.dumps([]))

    def test_accepts_single_object(self):
        self.assertEqual(len(importer.parse(json.dumps(container("exemplo-app")))), 1)


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self.plan = importer.plan([container("exemplo-app")])
        self.entry = self.plan["apps"][0]

    def test_ready_and_publishable(self):
        self.assertEqual(self.entry["status"], "pronto", self.entry["reason"])
        publish = self.entry["publish"]
        self.assertEqual(publish["app_id"], "exemplo-app")
        self.assertEqual(publish["port"], 80)
        opts = app_options.Options(**publish["options"])
        app_options.check(opts)  # o mesmo teste que a Loja aplica
        self.assertEqual(opts.host_port, 8080)
        self.assertEqual(opts.restart, "always")

    def test_secret_goes_to_komodo_not_to_plain_env(self):
        opts = self.entry["publish"]["options"]
        by_name = {e["name"]: e for e in opts["env"]}
        self.assertTrue(by_name["DB_PASSWORD"]["secret"])
        self.assertEqual(by_name["DB_PASSWORD"]["value"], "senha-teste-123")
        self.assertFalse(by_name["TZ"]["secret"])
        self.assertNotIn("PATH", by_name)

    def test_bind_and_volume_become_stack_folders(self):
        folders = self.entry["publish"]["options"]["host_folders"]
        hosts = {f["container"]: f["host"] for f in folders}
        self.assertEqual(hosts["/config"], "/srv/stacks/exemplo-app/config")
        self.assertEqual(hosts["/var/cache/app"], "/srv/stacks/exemplo-app/var-cache-app")
        kinds = {d["kind"] for d in self.entry["data"]}
        self.assertEqual(kinds, {"bind", "volume"})

    def test_public_view_hides_secret_values(self):
        view = importer.public_view(self.plan)
        env = view["apps"][0]["publish"]["options"]["env"]
        secret = next(e for e in env if e["secret"])
        self.assertEqual(secret["value"], "••••")
        # o plano original continua com o valor, para a aplicação
        self.assertEqual(self.entry["publish"]["options"]["env"][1]["value"], "senha-teste-123")

    def test_unsafe_secret_is_left_blank_with_warning(self):
        entry = importer.plan([container("exemplo-app", env=["API_TOKEN=abc'def"])])["apps"][0]
        env = entry["publish"]["options"]["env"][0]
        self.assertTrue(env["secret"])
        self.assertEqual(env["value"], "")
        self.assertTrue(any("Komodo" in w for w in entry["warnings"]))

    def test_host_network_has_no_ports(self):
        entry = importer.plan([container("exemplo-app", host={"NetworkMode": "host"},
                                         ports={})])["apps"][0]
        self.assertEqual(entry["status"], "pronto", entry["reason"])
        opts = entry["publish"]["options"]
        self.assertEqual(opts["network"], "host")
        self.assertEqual(opts["ports"], [])
        app_options.check(app_options.Options(**opts))

    def test_name_collision_gets_suffix(self):
        result = importer.plan([container("Exemplo App"), container("exemplo-app")])
        self.assertEqual([e["app_id"] for e in result["apps"]], ["exemplo-app", "exemplo-app-2"])


class PlanTest(unittest.TestCase):
    def test_compose_project_with_several_services_needs_review(self):
        labels = {"com.docker.compose.project": "exemplo"}
        result = importer.plan([container("exemplo-web", labels=labels), container("exemplo-db", labels=labels)])
        self.assertEqual([e["status"] for e in result["apps"]], ["revisar", "revisar"])
        self.assertIn("compose revisado", result["apps"][0]["reason"])
        self.assertEqual(result["resumo"]["revisar"], 2)

    def test_panel_containers_are_ignored(self):
        result = importer.plan([container("komodo"), container("exemplo-app")])
        self.assertEqual(result["apps"][0]["status"], "ignorado")
        self.assertEqual(result["apps"][1]["status"], "pronto")

    def test_docker_socket_is_warned(self):
        mounts = [{"Type": "bind", "Source": "/var/run/docker.sock", "Destination": "/var/run/docker.sock", "RW": True}]
        entry = importer.plan([container("exemplo-app", mounts=mounts)])["apps"][0]
        self.assertTrue(any("Docker" in w for w in entry["warnings"]))


class TransferScriptTest(unittest.TestCase):
    def test_script_copies_bind_and_volume_inside_helper(self):
        entry = importer.plan([container("exemplo-app")])["apps"][0]
        script = importer.transfer_script(entry, "usuario@antigo", 22, False)
        self.assertIn("rsync -a --numeric-ids", script)
        self.assertIn("/mnt/antigo/exemplo/", script)
        self.assertIn("/dest/config", script)
        self.assertIn("docker cp exemplo-app:/var/cache/app/. -", script)
        self.assertIn("/run/import/key", script)
        self.assertNotIn("docker stop", script)  # sem corte, a origem não é parada

    def test_stop_only_when_asked(self):
        entry = importer.plan([container("exemplo-app")])["apps"][0]
        script = importer.transfer_script(entry, "usuario@antigo", 22, True)
        self.assertIn("docker stop exemplo-app", script)

    def test_run_transfer_fails_with_reason_when_helper_fails(self):
        import types
        from unittest import mock
        entry = importer.plan([container("exemplo-app")])["apps"][0]
        client = mock.MagicMock()
        cont = client.containers.create.return_value
        cont.exec_run.return_value = (2, b"rsync: connection refused\n")
        with self.assertRaises(ValueError) as ctx:
            importer.run_transfer(client, entry, "usuario@antigo", 22, "KEY", False)
        self.assertIn("connection refused", str(ctx.exception))
        cont.remove.assert_called_once()
        # a chave vai só para o helper, por put_archive
        self.assertTrue(cont.put_archive.called)

    def test_run_transfer_ok_and_skips_apps_without_data(self):
        from unittest import mock
        entry = importer.plan([container("exemplo-app")])["apps"][0]
        client = mock.MagicMock()
        client.containers.create.return_value.exec_run.return_value = (0, b"")
        self.assertEqual(importer.run_transfer(client, entry, "usuario@antigo", 22, "KEY"), "copiado")
        bare = importer.plan([container("exemplo-app", mounts=[])])["apps"][0]
        self.assertEqual(importer.run_transfer(mock.MagicMock(), bare, "usuario@antigo", 22, "KEY"), "")



class SshTest(unittest.TestCase):
    def test_command_is_read_only_and_validated(self):
        cmd = importer.ssh_command("servidor.exemplo", "admin", 22, "/app/data/chave")
        self.assertIn("admin@servidor.exemplo", cmd)
        self.assertIn("BatchMode=yes", cmd)
        self.assertNotIn("docker stop", cmd[-1])
        with self.assertRaises(ValueError):
            importer.ssh_command("bad host; rm", "admin", 22, "/k")
        with self.assertRaises(ValueError):
            importer.ssh_command("servidor.exemplo", "Root Admin", 22, "/k")
        with self.assertRaises(ValueError):
            importer.ssh_command("servidor.exemplo", "admin", 0, "/k")

    def test_read_ssh_parses_output_and_reports_failure(self):
        import types
        ok = types.SimpleNamespace(returncode=0, stdout=json.dumps([container("exemplo-app")]), stderr="")
        self.assertEqual(len(importer.read_ssh("servidor.exemplo", "admin", 22, "/k", run=lambda *a, **k: ok)), 1)
        bad = types.SimpleNamespace(returncode=255, stdout="", stderr="denied")
        with self.assertRaises(ValueError):
            importer.read_ssh("servidor.exemplo", "admin", 22, "/k", run=lambda *a, **k: bad)


if __name__ == "__main__":
    unittest.main()
