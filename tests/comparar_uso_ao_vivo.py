"""Lado Python da comparação ao vivo do uso dos volumes: host_disks._read_usage, pelo auxiliar.

Precisa de um container `verticelab-ui` (no CI, com python). Imprime {caminho: total em bytes}: o uso
gasto muda entre as leituras, por isso só caminhos e totais são comparados.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_disks  # noqa: E402


if __name__ == "__main__":
    uso = host_disks._read_usage()
    print(json.dumps({caminho: valores[0] for caminho, valores in uso.items()}, sort_keys=True))
