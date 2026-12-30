"""Lado Python da comparação ao vivo do SMART: host_disks._read_disk_smart, pelo auxiliar.

Imprime {nome: estado} dos discos do host e de um disco que não existe (caminho de erro).
Precisa de um container `verticelab-ui` (no CI, com python). Compara só os estados, que não mudam entre leituras.
"""
import contextlib
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_disks  # noqa: E402


if __name__ == "__main__":
    # O registro de falha do host_disks vai para o stderr: no stdout fica só o JSON.
    with contextlib.redirect_stdout(sys.stderr):
        estados = {d["device"]: host_disks._read_disk_smart(d)["state"] for d in host_disks.physical_disks()}
        ausente = {"device": "sdzz", "type": "HD", "model": ""}
        estados["fake:sdzz"] = host_disks._read_disk_smart(ausente)["state"]
    print(json.dumps(estados, sort_keys=True))
