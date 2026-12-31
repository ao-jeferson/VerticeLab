"""Gera tests/fixtures/disco_do_backup_casos.json com o _disks_of do Python sobre um mountinfo de fixture.

Os discos reais vêm do /sys; aqui cada volume ganha o disco "d:<ponto de montagem>" para comparar só o dono
do caminho e a união mergerfs. Rode da raiz do repositório.
"""
import json
import os
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
os.environ["HOST_PROC"] = str(RAIZ / "tests/fixtures/host_proc")
sys.path.insert(0, str(RAIZ / "app"))

import host_disks  # noqa: E402
import app_backup  # noqa: E402

original = host_disks.install_volumes


def volumes_de_teste():
    out = []
    for v in original():
        v = dict(v)
        v["disks"] = [] if v["fs"] == "mergerfs" else [f"d:{v['mount']}"]
        out.append(v)
    return out


host_disks.install_volumes = volumes_de_teste
CAMINHOS = ["/srv/backups", "/srv/backups/kopia", "/srv/dados/app", "/mnt/uniao/x", "/etc/nginx", "/"]
casos = [{"caminho": c, "esperado": sorted(app_backup._disks_of(c))} for c in CAMINHOS]
print(json.dumps(casos, indent=2))
