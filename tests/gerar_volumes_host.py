"""Gera tests/fixtures/volumes_host_casos.json: discos e volumes a partir do que já foi lido.

Cada caso traz o uso por ponto de montagem (statvfs, lido pelo auxiliar), os volumes, as uniões mergerfs
e os discos. app/host_disks.py::montar diz a lista de discos e os volumes graváveis. O Rust
(backend-rs/src/alertas_host.rs) faz a mesma montagem e tem de dar o mesmo resultado.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_disks  # noqa: E402

GIB = 1024**3


def vol(mount, disks, fs="ext4", read_only=False, source=None):
    return {"mount": mount, "source": source or f"/dev/{mount.strip('/') or 'root'}", "fs": fs, "disks": disks,
            "read_only": read_only}


def disco(device, tipo="SSD", size=1.0):
    return {"device": device, "model": f"Modelo {device}", "type": tipo, "size_gb": size}


CASOS = [
    {"nome": "um disco com dois volumes",
     "usage": {"/": [100 * GIB, 60 * GIB, 30 * GIB], "/dados": [200 * GIB, 50 * GIB, 100 * GIB]},
     "volumes": [vol("/", ["sda"]), vol("/dados", ["sdb"])],
     "unions": [], "discos": [disco("sda", "SSD", 100.0), disco("sdb", "HD", 200.0)],
     "erro": "", "carregando": False},
    {"nome": "volume somente leitura fica fora dos graváveis",
     "usage": {"/": [100 * GIB, 10 * GIB, 90 * GIB], "/midia": [50 * GIB, 40 * GIB, 10 * GIB]},
     "volumes": [vol("/", ["sda"]), vol("/midia", ["sda"], read_only=True)],
     "unions": [], "discos": [disco("sda")], "erro": "", "carregando": False},
    {"nome": "união mergerfs engole os discos dos seus ramos",
     "usage": {"/mnt/d1": [1000 * GIB, 300 * GIB, 600 * GIB], "/mnt/d2": [2000 * GIB, 500 * GIB, 1000 * GIB],
               "/": [100 * GIB, 20 * GIB, 60 * GIB]},
     "volumes": [vol("/mnt/d1", ["sdc"]), vol("/mnt/d2", ["sdd"]), vol("/", ["sda"])],
     "unions": [{"mount": "/srv/uniao", "source": "/mnt/d1:/mnt/d2", "fs": "mergerfs", "read_only": False}],
     "discos": [disco("sda"), disco("sdc"), disco("sdd")], "erro": "", "carregando": False},
    {"nome": "pool zfs vira uma unidade e soma os volumes",
     "usage": {"/tank/a": [500 * GIB, 100 * GIB, 300 * GIB], "/tank/b": [500 * GIB, 50 * GIB, 350 * GIB]},
     "volumes": [vol("/tank/a", [], fs="zfs", source="tank/a"), vol("/tank/b", [], fs="zfs", source="tank/b")],
     "unions": [], "discos": [], "erro": "", "carregando": False},
    {"nome": "sem uso lido: percentual e tamanho ficam vazios",
     "usage": {}, "volumes": [vol("/", ["sda"])], "unions": [], "discos": [disco("sda")],
     "erro": "", "carregando": True},
    {"nome": "erro do auxiliar é repassado",
     "usage": {}, "volumes": [], "unions": [], "discos": [disco("sdz")],
     "erro": "O container auxiliar não conseguiu ler os discos.", "carregando": False},
]


def resumo(saida):
    """Forma comparável: discos com percentual, tamanho e volumes, e os graváveis."""
    discos = [{"device": d["device"], "mount": d["mount"], "percent": d["percent"], "used_gb": d["used_gb"],
               "total_gb": d["total_gb"], "volumes": [{"mount": v["mount"], "percent": v["percent"],
                                                       "read_only": v["read_only"]} for v in d["volumes"]]}
              for d in saida["disks"]]
    return {"discos": discos, "graviaveis": host_disks.writable_volumes_de(saida["disks"]),
            "erro": saida["error"], "carregando": saida["loading"]}


if __name__ == "__main__":
    saida = [{**c, "esperado": resumo(host_disks.montar(c["usage"], c["volumes"], c["unions"], c["discos"],
                                                       c["erro"], c["carregando"]))} for c in CASOS]
    destino = RAIZ / "tests" / "fixtures" / "volumes_host_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for c in saida:
        print(c["nome"], "->", json.dumps(c["esperado"]["graviaveis"], ensure_ascii=False))
