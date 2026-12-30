"""Gera tests/fixtures/volumes_fisicos_casos.json: a descoberta de discos e volumes sobre um sysfs e um /proc falsos.

A árvore (ARVORE) é a mesma que o Rust monta em backend-rs/src/discos_host.rs. Cada entrada é um dir, um arquivo
ou um link. Aqui se roda host_disks.physical_disks() e host_disks.host_volumes() de verdade, com SYS e HOST_PROC
apontando para a árvore.
"""
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_disks  # noqa: E402

MOUNTINFO = "\n".join([
    "36 35 8:1 / / rw,relatime shared:1 - ext4 /dev/sda1 rw",
    "37 35 253:0 / /dados rw,relatime - ext4 /dev/mapper/cryptroot rw",
    "38 35 0:40 / /run rw - tmpfs tmpfs rw",
    "39 35 0:50 / /tank rw - zfs tank rw",
    "40 35 8:2 /x /mnt/ro\\040copia ro,relatime - ext4 /dev/sda2 ro",
    "41 35 8:1 / /var/lib/x rw - ext4 /dev/sda1 rw",
    "42 35 0:60 / /mnt/fuse rw - fuse.mergerfs mergerfs rw",
    "",
])

# (tipo, caminho relativo à raiz, conteúdo ou alvo)
ARVORE = [
    ("arquivo", "sys/block/sda/size", "1953125000\n"),
    ("arquivo", "sys/block/sda/queue/rotational", "1\n"),
    ("arquivo", "sys/block/sda/device/model", "ST4000VN008   \n"),
    ("arquivo", "sys/block/sda/sda1/partition", "1\n"),
    ("arquivo", "sys/block/sda/sda1/size", "2048\n"),
    ("arquivo", "sys/block/sda/sda2/partition", "2\n"),
    ("arquivo", "sys/block/sda/sda2/size", "1953000000\n"),
    ("arquivo", "sys/block/nvme0n1/size", "1000215216\n"),
    ("arquivo", "sys/block/nvme0n1/queue/rotational", "0\n"),
    ("arquivo", "sys/block/nvme0n1/device/model", "Samsung SSD 980\n"),
    ("arquivo", "sys/block/dm-0/size", "1953000000\n"),
    ("arquivo", "sys/block/dm-0/dm/name", "cryptroot\n"),
    ("arquivo", "sys/block/loop0/size", "0\n"),
    ("link", "sys/class/block/sda", "../../block/sda"),
    ("link", "sys/class/block/sda1", "../../block/sda/sda1"),
    ("link", "sys/class/block/sda2", "../../block/sda/sda2"),
    ("link", "sys/class/block/nvme0n1", "../../block/nvme0n1"),
    ("link", "sys/class/block/dm-0", "../../block/dm-0"),
    ("dir", "sys/block/dm-0/slaves", None),
    ("link", "sys/block/dm-0/slaves/sda2", "../../sda/sda2"),
    ("link", "sys/dev/block/8:1", "../../block/sda/sda1"),
    ("link", "sys/dev/block/8:2", "../../block/sda/sda2"),
    ("link", "sys/dev/block/253:0", "../../block/dm-0"),
    ("arquivo", "proc/1/mountinfo", MOUNTINFO),
]


def montar(raiz: Path):
    for tipo, caminho, valor in ARVORE:
        alvo = raiz / caminho
        if tipo == "dir":
            alvo.mkdir(parents=True, exist_ok=True)
        elif tipo == "arquivo":
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_text(valor, encoding="utf-8")
        else:
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.symlink_to(valor)


def rodar():
    with tempfile.TemporaryDirectory() as pasta:
        raiz = Path(pasta)
        montar(raiz)
        antigo_sys, antigo_proc = host_disks.SYS, host_disks.HOST_PROC
        host_disks.SYS, host_disks.HOST_PROC = raiz / "sys", raiz / "proc"
        try:
            discos = host_disks.physical_disks()
            volumes = host_disks.host_volumes()
        finally:
            host_disks.SYS, host_disks.HOST_PROC = antigo_sys, antigo_proc
    return {"arvore": [{"tipo": t, "caminho": c, "valor": v} for t, c, v in ARVORE],
            "discos": discos, "volumes": volumes}


if __name__ == "__main__":
    saida = rodar()
    destino = RAIZ / "tests" / "fixtures" / "volumes_fisicos_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(saida["discos"], ensure_ascii=False))
    print(json.dumps(saida["volumes"], ensure_ascii=False))
