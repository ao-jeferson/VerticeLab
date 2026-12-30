"""As entradas brutas das 600 rodadas são as que o gerador produz hoje (o Rust lê o mesmo fixture)."""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
import gerar_entradas_laco  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "entradas_laco_casos.json").read_text(encoding="utf-8"))


class EntradasDoLaco(unittest.TestCase):
    def test_entradas_batem_com_o_fixture(self):
        self.assertEqual(FIXTURE["t0"], gerar_entradas_laco.T0)
        self.assertEqual(FIXTURE["rodadas"], gerar_entradas_laco.rodadas())

    def test_tem_as_falhas_e_os_vazios_previstos(self):
        rodadas = FIXTURE["rodadas"]
        self.assertEqual(len(rodadas), 600)
        self.assertEqual(rodadas[260]["containers"]["error"], "Docker indisponível")
        self.assertEqual(rodadas[315]["rotas"]["error"], "Traefik não respondeu")
        self.assertIsNone(rodadas[405]["metricas"]["temp_c"])
        self.assertTrue(rodadas[92]["metricas"]["disks_loading"])
        self.assertEqual(rodadas[435]["smart"], [])
        self.assertEqual(rodadas[452]["smart"][0]["state"], "standby")
        self.assertIsNone(rodadas[10]["backup_estado"])
        self.assertEqual(rodadas[358]["backup_estado"], "{não é json")


if __name__ == "__main__":
    unittest.main()
