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


if __name__ == "__main__":
    unittest.main()
