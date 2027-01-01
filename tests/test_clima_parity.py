"""Paridade de GET /api/weather: o Python e o Rust (clima.rs) leem o mesmo tests/fixtures/clima_casos.json.

O fixture sai de tests/gerar_clima_casos.py; este teste falha se o Python mudar sem regerar.
A chamada ao wttr.in fica de fora.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
# api.deps abre o histórico ao importar; fora do servidor, numa pasta temporária.
os.environ.setdefault("VERTICELAB_DATA_DIR", tempfile.mkdtemp())
from api import clima  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "clima_casos.json").read_text(encoding="utf-8"))["casos"]


class ParidadeDaRotaDeClima(unittest.TestCase):
    def test_casos_batem_com_o_fixture(self):
        self.assertGreater(len(CASOS), 10)
        for caso in CASOS:
            with self.subTest(caso=caso["nome"]):
                self.assertEqual(clima._weather_from(caso["city"], caso["entrada"]), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
