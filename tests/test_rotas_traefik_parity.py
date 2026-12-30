"""Paridade das rotas do Traefik: o Python e o Rust leem tests/fixtures/rotas_traefik_casos.json."""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import app_route  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "rotas_traefik_casos.json").read_text(encoding="utf-8"))


class ParidadeDasRotas(unittest.TestCase):
    def test_lista_de_rotas(self):
        for caso in FIXTURE["rotas"]:
            with self.subTest(caso=caso["nome"]):
                self.assertEqual(app_route.from_routers(caso["routers"]), caso["esperado"])

    def test_regra_de_resposta(self):
        for caso in FIXTURE["resposta"]:
            with self.subTest(codigo=caso["codigo"]):
                self.assertEqual(app_route.responds(caso["codigo"]), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
