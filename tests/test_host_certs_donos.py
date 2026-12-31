import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import host_certs  # noqa: E402


class DonosDasPortas(unittest.TestCase):
    def test_porta_publicada_leva_o_nome_do_container_e_o_resto_fica_vazio(self):
        # [C11]: sem evidência o dono fica vazio; o rótulo genérico "sistema"
        # escondia SSH, SMB e todo o resto atrás da mesma palavra.
        donos = host_certs.donos_das_portas({22, 8080, 53}, {8080: "immich-web"})
        self.assertEqual(donos, [
            {"porta": 22, "dono": ""},
            {"porta": 53, "dono": ""},
            {"porta": 8080, "dono": "immich-web"},
        ])

    def test_sem_escuta_nao_ha_donos(self):
        self.assertEqual(host_certs.donos_das_portas(set(), {80: "x"}), [])


class Identificar(unittest.TestCase):
    def test_dono_por_docker_processo_e_sem_evidencia(self):
        sockets = [
            {"porta": 22, "protocolo": "tcp", "endereco": "0.0.0.0", "inode": "1"},
            {"porta": 8000, "protocolo": "tcp", "endereco": "0.0.0.0", "inode": "3"},
            {"porta": 43097, "protocolo": "tcp", "endereco": "127.0.0.1", "inode": "4"},
        ]
        publicadas = {(8000, "tcp"): {"container": "verticelab-ui", "porta_interna": 8000}}
        processos = {"1": {"processo": "sshd", "pid": 900, "container_id": ""}}
        itens = host_certs.identificar(sockets, publicadas, processos)
        por_porta = {i["porta"]: i for i in itens}
        self.assertEqual(por_porta[22]["processo"], "sshd")
        self.assertEqual(por_porta[22]["servico_conhecido"], "SSH")
        self.assertEqual(por_porta[8000]["container"], "verticelab-ui")
        self.assertEqual(por_porta[43097]["dono_tipo"], "")
        self.assertEqual(por_porta[43097]["exposicao"], "local")


if __name__ == "__main__":
    unittest.main()
