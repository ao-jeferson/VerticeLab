"""Gera tests/fixtures/auxiliar_host_casos.json: configuração do container auxiliar que a leitura do host usa.

Chama de verdade host_disks._read_usage (uso dos volumes) e host_disks._smartctl (SMART) com o Docker
simulado, e guarda os argumentos que chegariam a containers.create. O dono do auxiliar (UUID por processo)
vira "<dono>" no fixture. O Rust (backend-rs/src/alertas_host.rs::configura_auxiliar) tem de montar o mesmo.
"""
import json
import sys
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_disks  # noqa: E402
import host_helper  # noqa: E402

IMAGEM = "sha256:imagem-do-painel"


class _Container:
    def __init__(self, kwargs):
        self.kwargs = kwargs
        self.attrs = {}

    def start(self):
        pass

    def wait(self, timeout=None):
        return {"StatusCode": 0}

    def logs(self, stdout=True, stderr=False):
        return b"{}" if stdout else b""

    def remove(self, force=False):
        pass


def _capturar(chamada):
    criados = []
    cliente = mock.MagicMock()
    cliente.containers.get.return_value.attrs = {"Image": IMAGEM}

    def criar(image, **kwargs):
        criados.append({"image": image, **kwargs})
        return _Container(kwargs)

    cliente.containers.create.side_effect = criar
    with mock.patch.object(host_helper.docker, "from_env", return_value=cliente):
        chamada()
    assert len(criados) == 1, criados
    c = criados[0]
    c["labels"] = {k: "<dono>" for k in c["labels"]}
    return c


def usage():
    volumes = [{"mount": "/", "device": "sda", "source": "/dev/sda1", "fs": "ext4", "disks": ["sda"], "read_only": False},
               {"mount": "/dados", "device": "sdb", "source": "/dev/sdb1", "fs": "ext4", "disks": ["sdb"], "read_only": False}]
    with mock.patch.object(host_disks, "host_volumes", return_value=volumes):
        return _capturar(lambda: host_disks._read_usage())


def smart_sata():
    disco = {"device": "sda", "type": "SSD", "model": "ST4000"}
    return _capturar(lambda: host_disks._smartctl(disco, "-a", "-n", "standby,3"))


def smart_nvme():
    disco = {"device": "nvme0n1", "type": "NVMe", "model": "Samsung"}
    return _capturar(lambda: host_disks._smartctl(disco, "-a"))


CASOS = [
    {"nome": "uso dos volumes", "chamada": "usage", "criacao": usage},
    {"nome": "SMART de disco SATA em standby", "chamada": "smartctl", "criacao": smart_sata},
    {"nome": "SMART de NVMe", "chamada": "smartctl", "criacao": smart_nvme},
]

if __name__ == "__main__":
    saida = [{"nome": c["nome"], "chamada": c["chamada"], "criacao": c["criacao"]()} for c in CASOS]
    destino = RAIZ / "tests" / "fixtures" / "auxiliar_host_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for c in saida:
        print(c["nome"], "->", c["criacao"]["cap_add"], c["criacao"]["network_mode"], c["criacao"]["read_only"])
