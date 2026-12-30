"""Lado Python da comparação ao vivo de discos e volumes: host_disks.physical_disks e host_volumes desta máquina.

Usa HOST_PROC (o CI aponta para uma cópia do mountinfo) e o /sys real. Imprime JSON ordenado.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_disks  # noqa: E402


if __name__ == "__main__":
    print(json.dumps({"discos": host_disks.physical_disks(), "volumes": host_disks.host_volumes(),
                      "instalaveis": host_disks.install_volumes()},
                     sort_keys=True, ensure_ascii=False))
