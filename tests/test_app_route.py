"""Endereço do app no domínio (rota do Traefik): python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_route as ar  # noqa: E402
import app_protection as ap  # noqa: E402

COMPOSE = """services:
  wiki:
    image: wiki:1
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.wiki.rule=Host(`wiki.exemplo.com`)"
      - "traefik.http.routers.wiki.entrypoints=websecure"
      - "traefik.http.services.wiki.loadbalancer.server.port=80"
"""


class Subdominio(unittest.TestCase):
    def test_aceita_e_normaliza(self):
        self.assertEqual(ar.subdomain("  Wiki-2 "), "wiki-2")
        self.assertEqual(ar.subdomain("a"), "a")

    def test_recusa_formato_invalido(self):
        for bad in ("", " ", "-wiki", "wiki-", "wi ki", "wiki.x", "ç", "a" * 64):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ar.subdomain(bad)

    def test_recusa_nome_da_plataforma(self):
        for bad in ("vertice", "Komodo", "kopia", "traefik"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ar.subdomain(bad)


class Rota(unittest.TestCase):
    def test_troca_so_o_host(self):
        doc = yaml.safe_load(COMPOSE)
        labels = doc["services"]["wiki"]["labels"]
        new = ar.with_host(labels, "wiki", "docs.exemplo.com")
        self.assertIn("traefik.http.routers.wiki.rule=Host(`docs.exemplo.com`)", new)
        self.assertEqual(len(new), len(labels))
        self.assertEqual([x for x in new if "rule" not in x], [x for x in labels if "rule" not in x])

    def test_sem_rota_acrescenta(self):
        new = ar.with_host(["traefik.enable=true"], "wiki", "w.exemplo.com")
        self.assertEqual(new, ["traefik.enable=true", "traefik.http.routers.wiki.rule=Host(`w.exemplo.com`)"])

    def test_host_nao_muda_com_o_mesmo_nome(self):
        labels = yaml.safe_load(COMPOSE)["services"]["wiki"]["labels"]
        self.assertEqual(sorted(ar.with_host(labels, "wiki", "wiki.exemplo.com")), sorted(labels))

    def test_rota_nova_segue_o_roteador_com_entrada(self):
        # A rota continua ligada ao roteador do app: a proteção de acesso lê o mesmo nome.
        new = ar.with_host(yaml.safe_load(COMPOSE)["services"]["wiki"]["labels"], "wiki", "d.exemplo.com")
        self.assertEqual(ap.routed_service({"services": {"wiki": {"labels": new}}}, "wiki")["labels"], new)


class Conflito(unittest.TestCase):
    def test_outro_app_com_o_mesmo_host(self):
        others = [{"labels": ["traefik.http.routers.blog.rule=Host(`docs.exemplo.com`)"]}]
        self.assertIsNotNone(ar.conflict(others, "docs.exemplo.com"))
        self.assertIsNone(ar.conflict(others, "wiki.exemplo.com"))

    def test_sem_outros_apps(self):
        self.assertIsNone(ar.conflict([], "wiki.exemplo.com"))


class RotaRespondeTest(unittest.TestCase):
    def test_codigos_de_sucesso_e_redirecionamento_contam(self):
        for code in (200, 204, 301, 302):
            self.assertTrue(ar.responds(code), code)

    def test_pedido_de_login_conta_como_resposta(self):
        # Kopia responde 401 sem senha: o serviço está de pé, não "Não responde".
        self.assertTrue(ar.responds(401))
        self.assertTrue(ar.responds(403))

    def test_erro_do_servidor_e_falta_de_resposta_nao_contam(self):
        for code in (0, 404, 500, 502, 503):
            self.assertFalse(ar.responds(code), code)

if __name__ == "__main__":
    unittest.main()
