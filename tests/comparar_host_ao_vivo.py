"""Lado Python da comparação ao vivo do host: memória e temperatura, lidas de /proc e /sys desta máquina.

Usa as mesmas funções de app/host_info.py que o painel usa. Imprime JSON ordenado; o job de CI compara com o Rust.
"""
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_info  # noqa: E402


def metricas():
    # Mesmo instantâneo para os dois lados: o CI copia /proc/meminfo uma vez e passa o caminho em MEMINFO.
    caminho = os.environ.get("MEMINFO", "/proc/meminfo")
    usado_kb, total_kb = host_info.memory_kb(Path(caminho).read_text(errors="replace"))
    temp = host_info.cpu_temperature(host_info.cpu_sensors())
    return {
        "mem_used_gb": round(usado_kb / 1024 / 1024, 1),
        "mem_total_gb": round(total_kb / 1024 / 1024, 1),
        "temp_c": None if temp is None else round(temp, 1),
    }


if __name__ == "__main__":
    print(json.dumps(metricas(), sort_keys=True))
