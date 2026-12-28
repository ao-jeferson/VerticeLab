"""Opções de instalação dos apps: python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_options as ao  # noqa: E402


def compose(opts: ao.Options, volumes: str = "", ports: str = "") -> str:
    return (
        "services:\n  app:\n    image: x:1\n    container_name: app\n"
        f"    restart: {opts.restart}\n{ao.env_lines(opts)}    volumes:\n      - /srv/stacks/app/data:/data\n{ao.folder_lines(opts)}"
        f"{ao.extra_lines(opts)}    ports:\n      - \"8081:80\"\n{ao.port_lines(opts)}"
    )


FULL = {
    "env": [{"name": "TZ", "value": "America/Sao_Paulo", "secret": False}, {"name": "FORMULA", "value": 'a$b "c": #d', "secret": False},
            {"name": "PORTA", "value": "8080", "secret": False}, {"name": "SENHA", "value": "", "secret": True}],
    "host_port": 8081,
    "ports": [{"host": 53, "container": 53, "protocol": "udp", "ip": ""}],
    "host_folders": [{"host": "/mnt/hd/Meus Filmes", "container": "/filmes", "read_only": True}],
    "network": "proxy", "restart": "always", "memory_mb": 512, "cpu": "low",
    "command": "serve --nome 'dois termos'",
    "devices": [{"host": "/dev/dri", "container": "/dev/dri"}],
    "capabilities": ["NET_ADMIN"], "privileged": True, "docker_socket": False,
}


class RoundTrip(unittest.TestCase):
    def test_o_que_foi_escolhido_volta_igual_ao_abrir_de_novo(self):
        got = ao.read(compose(ao.Options(**FULL)), "app", ["/data"])
        self.assertEqual(got["options"], FULL)
        self.assertEqual((got["image"], got["port"], got["volumes"]), ("x:1", 80, ["/data"]))

    def test_socket_do_docker_vai_e_volta_como_opcao(self):
        opts = ao.Options(docker_socket=True)
        text = compose(opts)
        self.assertIn("/var/run/docker.sock:/var/run/docker.sock", text)
        got = ao.read(text, "app", ["/data"])
        self.assertTrue(got["options"]["docker_socket"])
        self.assertEqual(got["options"]["host_folders"], [])

    def test_pasta_manual_no_caminho_do_socket_e_recusada(self):
        opts = ao.Options(docker_socket=True, host_folders=[ao.HostFolder(host="/mnt/x", container="/var/run/docker.sock")])
        with self.assertRaises(ValueError):
            ao.check(opts)

    def test_padrao_nao_acrescenta_linhas(self):
        opts = ao.Options()
        self.assertEqual(ao.env_lines(opts) + ao.folder_lines(opts) + ao.port_lines(opts) + ao.extra_lines(opts), "")

    def test_cifrao_nao_vira_variavel_do_compose(self):
        env = yaml.safe_load(compose(ao.Options(**FULL)))["services"]["app"]["environment"]
        self.assertEqual(env["FORMULA"], 'a$$b "c": #d')

    def test_compose_antigo_ganha_as_pastas_do_catalogo(self):
        old = "services:\n  app:\n    image: x\n    volumes:\n      - /srv/stacks/app/data:/data\n"
        self.assertEqual(ao.read(old, "app", ["/config"])["volumes"], ["/config", "/data"])

    def test_porta_presa_a_um_ip_continua_presa(self):
        text = compose(ao.Options()) + '      - "127.0.0.1:9000:9000"\n'
        port = ao.read(text, "app", [])["options"]["ports"][0]
        self.assertEqual(ao.port_lines(ao.Options(ports=[port])), '      - "127.0.0.1:9000:9000"\n')

    def test_app_com_dominio(self):
        text = """services:
  app:
    image: x
    labels:
      - "traefik.http.routers.app.rule=Host(`a.b.exemplo.com`)"
      - "traefik.http.services.app.loadbalancer.server.port=3000"
    ports:
      - "2222:22"
"""
        got = ao.read(text, "app", [], "exemplo.com")
        self.assertEqual((got["subdomain"], got["port"], got["auth_mode"]), ("a.b", 3000, "public"))
        self.assertEqual(got["options"]["ports"], [{"host": 2222, "container": 22, "protocol": "tcp", "ip": ""}])


class Secrets(unittest.TestCase):
    OPTS = ao.Options(env=[{"name": "SENHA", "value": "s3$gredo", "secret": True}, {"name": "TZ", "value": "UTC"}])

    def test_senha_nunca_vai_para_os_arquivos_do_git(self):
        self.assertNotIn("s3$gredo", compose(self.OPTS) + ao.env_example(self.OPTS))
        self.assertIn("${SENHA:?", compose(self.OPTS))

    def test_senha_nova_troca_so_a_propria_linha_no_komodo(self):
        got = ao.merge_environment("# nota\nSENHA=velha\nOUTRA = x\nSENHA_2=y\n", ao.secrets(self.OPTS))
        self.assertEqual(got, "# nota\nOUTRA = x\nSENHA_2=y\nSENHA='s3$gredo'\n")

    def test_em_branco_mantem_a_do_komodo(self):
        self.assertEqual(ao.secrets(ao.Options(env=[{"name": "SENHA", "secret": True}])), {})


class Validation(unittest.TestCase):
    def test_recusa_o_que_quebraria_o_compose(self):
        bad = [
            {"env": [{"name": "A B"}]}, {"env": [{"name": "A"}, {"name": "A"}]}, {"env": [{"name": "A", "value": "x\ny"}]},
            {"env": [{"name": "A", "value": "it's", "secret": True}]},
            {"host_folders": [{"host": "mnt", "container": "/x"}]}, {"host_folders": [{"host": "/a:/b", "container": "/x"}]},
            {"host_folders": [{"host": "/a/../etc", "container": "/x"}]}, {"host_folders": [{"host": "/a", "container": "/"}]},
            {"devices": [{"host": "/etc/passwd"}]}, {"devices": [{"host": "/dev/../etc"}]},
            {"capabilities": ["TUDO"]}, {"command": 'x "y'},
            {"host_port": 90, "ports": [{"host": 90, "container": 1}]},
            {"network": "host", "ports": [{"host": 90, "container": 1}]},
        ]
        for opts in bad:
            with self.subTest(opts), self.assertRaises(ValueError):
                ao.check(ao.Options(**opts))
        ao.check(ao.Options(**FULL))


class Risks(unittest.TestCase):
    def test_app_comum_nao_pede_confirmacao(self):
        self.assertEqual(ao.risks(compose(ao.Options(memory_mb=512, command="x")), "app"), [])

    def test_cada_acesso_amplo_e_explicado(self):
        text = " ".join(ao.risks(compose(ao.Options(**FULL)), "app"))
        for part in ("privilegiado", "NET_ADMIN", "/dev/dri", "/mnt/hd/Meus Filmes do servidor: o app pode ler o que"):
            self.assertIn(part, text)

    def test_docker_sock_e_rede_do_servidor(self):
        text = "services:\n  app:\n    network_mode: host\n    volumes:\n      - /var/run/docker.sock:/var/run/docker.sock:ro\n      - /:/host\n"
        found = ao.risks(text, "app")
        self.assertEqual(len(found), 3)

    def test_pasta_de_outro_app_tambem_conta(self):
        self.assertEqual(len(ao.risks("services:\n  app:\n    volumes:\n      - /srv/stacks/outro/data:/x\n", "app")), 1)


class Authelia(unittest.TestCase):
    def test_so_vale_o_container_que_cria_o_middleware(self):
        uses = {"traefik.http.routers.memos.middlewares": "authelia@docker"}
        creates = {"traefik.http.middlewares.authelia.forwardAuth.address": "http://authelia:9091"}
        self.assertFalse(ao.creates_authelia([uses, {}]))
        self.assertTrue(ao.creates_authelia([uses, creates]))


if __name__ == "__main__":
    unittest.main()
