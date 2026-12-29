import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import host_certs  # noqa: E402


class DonosDasPortas(unittest.TestCase):
    def test_porta_publicada_leva_o_nome_do_container_e_o_resto_e_sistema(self):
        donos = host_certs.donos_das_portas({22, 8080, 53}, {8080: "immich-web"})
        self.assertEqual(donos, [
            {"porta": 22, "dono": "sistema"},
            {"porta": 53, "dono": "sistema"},
            {"porta": 8080, "dono": "immich-web"},
        ])

    def test_sem_escuta_nao_ha_donos(self):
        self.assertEqual(host_certs.donos_das_portas(set(), {80: "x"}), [])


if __name__ == "__main__":
    unittest.main()
