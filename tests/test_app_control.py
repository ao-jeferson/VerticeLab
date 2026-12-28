"""Controle dos apps: python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_control  # noqa: E402


class PublishedPort(unittest.TestCase):
    def test_container_parado_mantem_a_porta(self):
        attrs = {"NetworkSettings": {"Ports": {}}, "HostConfig": {"PortBindings": {"8096/tcp": [{"HostIp": "", "HostPort": "8096"}]}}}
        self.assertEqual(app_control.published_port(attrs), 8096)

    def test_porta_sorteada_vem_do_container_rodando(self):
        attrs = {
            "NetworkSettings": {"Ports": {"80/tcp": [{"HostIp": "0.0.0.0", "HostPort": "49153"}]}},
            "HostConfig": {"PortBindings": {"80/tcp": [{"HostIp": "", "HostPort": "0"}]}},
        }
        self.assertEqual(app_control.published_port(attrs), 49153)

    def test_ignora_udp_e_porta_so_do_proprio_host(self):
        attrs = {"NetworkSettings": {"Ports": {
            "53/udp": [{"HostIp": "0.0.0.0", "HostPort": "53"}],
            "81/tcp": [{"HostIp": "127.0.0.1", "HostPort": "81"}],
            "9000/tcp": None,
            "3000/tcp": [{"HostIp": "0.0.0.0", "HostPort": "3001"}],
        }}}
        self.assertEqual(app_control.published_port(attrs), 3001)

    def test_sem_porta(self):
        self.assertIsNone(app_control.published_port({}))


class Health(unittest.TestCase):
    def test_app_parado_nao_conta_como_sem_resposta(self):
        def state(status, health):
            return app_control.health({"State": {"Status": status, "Health": {"Status": health}}})
        self.assertEqual(state("running", "unhealthy"), "unhealthy")
        self.assertIsNone(state("exited", "unhealthy"))
        self.assertIsNone(app_control.health({"State": {"Status": "running"}}))


class FakeContainer:
    def __init__(self, log, name, status="running", project="wiki", policy=""):
        self.log, self.name, self.status = log, name, status
        self.labels = {app_control.PROJECT_LABEL: project}
        self.attrs = {"State": {"ExitCode": 0}, "HostConfig": {"RestartPolicy": {"Name": policy}}}

    def __getattr__(self, method):
        if method not in ("start", "stop", "restart", "unpause"):
            raise AttributeError(method)
        return lambda: self.log.append(f"{method} {self.name}")


class FakeClient:
    def __init__(self, containers):
        self.containers = self
        self.items = containers

    def list(self, all, filters):
        return self.items


class Act(unittest.TestCase):
    def run_action(self, action, *specs):
        log = []
        app_control.act(FakeClient([FakeContainer(log, *s) for s in specs]), "wiki", action)
        return log

    def test_banco_sobe_antes_e_para_depois(self):
        self.assertEqual(self.run_action("start", ("wiki", "exited"), ("wiki-db", "exited")), ["start wiki-db", "start wiki"])
        self.assertEqual(self.run_action("stop", ("wiki-db",), ("wiki",)), ["stop wiki", "stop wiki-db"])

    def test_tarefa_concluida_nao_roda_de_novo(self):
        self.assertEqual(self.run_action("restart", ("wiki",), ("wiki-init", "exited")), ["restart wiki"])
        self.assertEqual(self.run_action("start", ("wiki", "exited"), ("wiki-init", "exited"), ("wiki-db",)), ["start wiki"])

    def test_servico_parado_a_mao_volta_junto(self):
        self.assertEqual(self.run_action("start", ("wiki",), ("wiki-db", "exited", "wiki", "unless-stopped")), ["start wiki-db"])

    def test_pausado_volta(self):
        self.assertEqual(self.run_action("start", ("wiki", "paused")), ["unpause wiki"])

    def test_plataforma_e_recusada(self):
        with self.assertRaises(app_control.AppError):
            self.run_action("stop", ("verticelab-postgres", "running", "verticelab"))


class Usage(unittest.TestCase):
    def test_conta_igual_ao_docker_stats(self):
        got = app_control.usage_from_stats({
            "cpu_stats": {"cpu_usage": {"total_usage": 300}, "system_cpu_usage": 2000, "online_cpus": 4},
            "precpu_stats": {"cpu_usage": {"total_usage": 100}, "system_cpu_usage": 1000},
            "memory_stats": {"usage": 1000, "stats": {"inactive_file": 400}},
            "networks": {"eth0": {"rx_bytes": 1, "tx_bytes": 2}, "eth1": {"rx_bytes": 3, "tx_bytes": 4}},
        })
        self.assertEqual(got, {"cpu_percent": 20.0, "memory_bytes": 600, "rx_bytes": 4, "tx_bytes": 6})

    def test_leitura_vazia(self):
        self.assertEqual(app_control.usage_from_stats({})["cpu_percent"], 0.0)


class ContainerRole(unittest.TestCase):
    def test_principal_e_o_container_com_o_nome_do_app(self):
        self.assertEqual(app_control.container_role("bentopdf", "bentopdf", "bentopdf", "ghcr.io/x/bentopdf:latest"), "app")

    def test_banco_e_reconhecido_pela_imagem_ou_pelo_servico(self):
        self.assertEqual(app_control.container_role("nc-db", "nextcloud", "db", "postgres:16"), "banco")
        self.assertEqual(app_control.container_role("nc-cache", "nextcloud", "redis", "redis:7"), "banco")

    def test_proxy_e_auxiliar(self):
        self.assertEqual(app_control.container_role("app-proxy", "app", "proxy", "traefik:v3"), "proxy")
        self.assertEqual(app_control.container_role("app-worker", "app", "worker", "ghcr.io/x/worker:1"), "auxiliar")

    def test_ordem_dos_papeis(self):
        self.assertEqual(app_control.ROLE_ORDER, ("app", "banco", "auxiliar", "proxy"))


if __name__ == "__main__":
    unittest.main()
