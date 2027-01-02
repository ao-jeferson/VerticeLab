"""Discos físicos do host, uso dos volumes e SMART.

A lista de discos vem do /sys e a de volumes do mountinfo do PID 1, que o painel já lê.
Ocupação e SMART exigem alcançar o host: rodam em container auxiliar (ver host_helper).
"""
from __future__ import annotations


from __future__ import annotations
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import host_helper

SYS = Path("/sys")
HOST_PROC = Path(os.getenv("HOST_PROC", "/proc"))
USAGE_TTL = 300
SMART_TTL = 600
SMART_TESTING_TTL = 15
GIB = 1024**3
# Código que o smartctl devolve para disco em repouso (-n standby,N). Nenhum erro real usa este valor.
STANDBY_CODE = 3

USAGE_SCRIPT = """
import json, os, sys
out = {}
for path in sys.argv[1:]:
    try:
        s = os.statvfs("/host" + path)
    except OSError:
        continue
    out[path] = [s.f_blocks * s.f_frsize, (s.f_blocks - s.f_bfree) * s.f_frsize, s.f_bavail * s.f_frsize]
print(json.dumps(out))
"""


class Background:
    """Guarda o último valor e o renova em segundo plano, para a tela não esperar o auxiliar."""

    def __init__(self, read, ttl):
        self._read, self._ttl = read, ttl
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._read_at = 0.0
        self._expired = False
        self.value = None
        self.error = ""

    def _refresh(self) -> None:
        try:
            self.value, self.error = self._read(), ""
        except Exception as exc:
            print(f"[discos] leitura falhou: {type(exc).__name__}: {exc}", flush=True)
            self.error = "O container auxiliar não conseguiu ler os discos."
        self._read_at = time.time()

    def get(self, wait: bool = False):
        """Valor atual. Com wait, espera a leitura em andamento quando ainda não há valor."""
        with self._lock:
            ttl = self._ttl(self.value) if callable(self._ttl) else self._ttl
            running = self._thread is not None and self._thread.is_alive()
            if not running and (self._expired or time.time() - self._read_at > ttl):
                self._expired = False
                self._thread = threading.Thread(target=self._refresh, daemon=True)
                self._thread.start()
            thread = self._thread
        if wait and self.value is None and thread:
            thread.join()
        return self.value

    def expire(self) -> None:
        # Marca à parte: uma leitura em andamento não pode apagar o pedido ao terminar.
        self._expired = True


def _text(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def _disk_type(name: str, block: Path) -> str:
    if name.startswith("nvme"):
        return "NVMe"
    if name.startswith("mmcblk"):
        return "Cartão SD ou eMMC"
    if name.startswith(("vd", "xvd")):
        return "Disco virtual"
    return "HD" if _text(block / "queue/rotational") == "1" else "SSD"


def physical_disks() -> list[dict]:
    disks = []
    for block in sorted((SYS / "block").glob("*")):
        name = block.name
        # Só o que tem dispositivo por trás: ficam fora loop, zram, LVM e RAID, além de CD e partições da eMMC.
        if not (block / "device").exists() or re.match(r"sr|fd|nbd|mmcblk\d+(boot|rpmb)", name):
            continue
        size = int(_text(block / "size") or 0) * 512
        if size and _text(block / "hidden") != "1":
            disks.append({"device": name, "model": _text(block / "device/model"),
                          "type": _disk_type(name, block), "size_gb": round(size / GIB, 1)})
    return disks


def _base_disks(name: str) -> set[str]:
    """Discos físicos sob um dispositivo de bloco, passando por partição, LVM, RAID e criptografia."""
    node = SYS / "class/block" / name
    if (node / "partition").exists():
        return _base_disks(Path(os.path.realpath(node)).parent.name)
    slaves = [p.name for p in (node / "slaves").glob("*")]
    return set().union(*(_base_disks(s) for s in slaves)) if slaves else {name}


def _block_names(majmin: str, source: str) -> list[str]:
    """Dispositivos de bloco de um volume montado."""
    link = SYS / "dev/block" / majmin
    if link.exists():
        return [os.path.basename(os.path.realpath(link))]
    # O btrfs usa número próprio: parte da origem e inclui os outros discos do mesmo volume.
    name = os.path.basename(source)
    if source.startswith("/dev/mapper/"):
        name = next((p.parent.parent.name for p in (SYS / "block").glob("dm-*/dm/name") if _text(p) == name), name)
    for devices in (SYS / "fs/btrfs").glob("*/devices"):
        members = [p.name for p in devices.glob("*")]
        if name in members:
            return members
    return [name]


def host_volumes() -> list[dict]:
    """Volumes montados em disco no host, um por sistema de arquivos (o ponto de montagem mais curto)."""
    volumes: dict[str, dict] = {}
    for line in _text(HOST_PROC / "1/mountinfo").splitlines():
        left, _, right = line.partition(" - ")
        fields, tail = left.split(), right.split()
        if len(fields) < 5 or len(tail) < 2:
            continue
        fs_type, source = tail[0], tail[1]
        if fs_type != "zfs" and (not source.startswith("/dev/") or fs_type in ("devtmpfs", "squashfs", "iso9660")):
            continue
        mount = re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), fields[4])
        key = source if fs_type in ("zfs", "btrfs") else fields[2]
        if key in volumes and len(volumes[key]["mount"]) <= len(mount):
            continue
        disks = set() if fs_type == "zfs" else set().union(*(_base_disks(n) for n in _block_names(fields[2], source)))
        volumes[key] = {"mount": mount, "source": source, "fs": fs_type, "disks": sorted(disks),
                        "read_only": len(tail) > 2 and tail[2].split(",")[0] == "ro"}
    return list(volumes.values())


def install_volumes() -> list[dict]:
    """Volumes onde um app pode guardar dados: os de host_volumes() e as uniões mergerfs."""
    found = {v["mount"]: v for v in host_volumes()}
    for line in _text(HOST_PROC / "1/mountinfo").splitlines():
        left, _, right = line.partition(" - ")
        fields, tail = left.split(), right.split()
        if len(fields) < 5 or len(tail) < 2 or tail[0] != "fuse.mergerfs":
            continue
        mount = re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), fields[4])
        found.setdefault(mount, {"mount": mount, "source": tail[1], "fs": "mergerfs", "disks": [],
                                 "read_only": len(tail) > 2 and tail[2].split(",")[0] == "ro"})
    return sorted(found.values(), key=lambda v: v["mount"])


def _read_usage() -> dict:
    mounts = [v["mount"] for v in host_volumes()]
    if not mounts:
        return {}
    result = host_helper.run(
        ["python", "-I", "-c", USAGE_SCRIPT, *mounts],
        # Só atravessar pastas restritas para medir o volume; a montagem é somente leitura.
        cap_add=("DAC_READ_SEARCH",),
        volumes={"/": {"bind": "/host", "mode": "ro"}},
    )
    if result.code != 0:
        raise RuntimeError(result.stderr.strip()[-200:])
    return json.loads(result.stdout)


_usage = Background(_read_usage, USAGE_TTL)


def _amounts(sizes: list[list[int]]) -> dict:
    """Soma volumes. O percentual é o do df: usado sobre o que dá para usar, sem o reservado ao root."""
    total, used, avail = (sum(s[i] for s in sizes) for i in range(3))
    usable = used + avail
    return {
        "used_gb": round(used / GIB, 1) if sizes else None,
        "total_gb": round(total / GIB, 1) if sizes else None,
        "percent": round(100 * used / usable, 1) if usable else None,
    }


def storage() -> dict:
    """Discos com seus volumes. O disco do sistema vem primeiro."""
    return montar(
        _usage.get() or {},
        host_volumes(),
        [v for v in install_volumes() if v["fs"] == "mergerfs"],
        physical_disks(),
        _usage.error,
        _usage.value is None and not _usage.error,
    )


def montar(usage: dict, volumes: list[dict], unions: list[dict], disks: list[dict],
           error: str = "", loading: bool = False) -> dict:
    """Monta a lista de discos a partir do que já foi lido: uso por ponto de montagem, volumes, uniões e discos.

    Função pura (o Rust em backend-rs/src/alertas_host.rs faz o mesmo e lê o mesmo fixture).
    """
    # Uma união mergerfs é uma unidade só: os discos dos volumes que ela junta somem da lista e entram nela.
    branch_of: dict[str, str] = {}
    union_units = []
    for union in unions:
        branches = [v for v in volumes if v["mount"] in union["source"].split(":")]
        if not branches:
            continue
        for v in branches:
            branch_of[v["mount"]] = union["mount"]
        sizes = [usage[v["mount"]] for v in branches if v["mount"] in usage]
        disks_of_union = sorted({d for v in branches for d in v["disks"]})
        volume = {"mount": union["mount"], "source": union["source"], "fs": "mergerfs", "disks": disks_of_union,
                  "read_only": union["read_only"], **_amounts(sizes)}
        union_units.append({"device": union["mount"], "model": "", "type": "União mergerfs", "size_gb": volume["total_gb"],
                            "mount": union["mount"], **_amounts(sizes), "volumes": [volume]})
    out = []
    for disk in disks:
        own = sorted((v for v in volumes if disk["device"] in v["disks"]), key=lambda v: v["mount"])
        if own and all(v["mount"] in branch_of for v in own):
            continue
        out.append({
            **disk,
            "mount": own[0]["mount"] if own else disk["device"],
            **_amounts([usage[v["mount"]] for v in own if v["mount"] in usage]),
            "volumes": [{**v, **_amounts([usage[v["mount"]]] if v["mount"] in usage else [])} for v in own],
        })
    # O ZFS não diz ao sysfs em que discos está: cada pool entra como uma unidade própria.
    pools: dict[str, list[dict]] = {}
    for v in volumes:
        if v["fs"] == "zfs":
            pools.setdefault(v["source"].split("/")[0], []).append(v)
    for pool, own in sorted(pools.items()):
        sizes = [usage[v["mount"]] for v in own if v["mount"] in usage]
        used, avail = sum(s[1] for s in sizes), max((s[2] for s in sizes), default=0)
        amounts = _amounts([[used + avail, used, avail]] if sizes else [])
        out.append({"device": pool, "model": "", "type": "Pool ZFS", "size_gb": amounts["total_gb"],
                    "mount": pool, **amounts, "volumes": []})
    out += union_units
    out.sort(key=lambda d: d["mount"] != "/")
    return {"disks": out, "error": error, "loading": loading}


def writable_volumes_de(disks: list[dict]) -> list[dict]:
    """Volumes com ocupação conhecida, em todos os discos. Somente leitura não enche, então fica de fora."""
    return [
        {"device": disk["device"], "mount": volume["mount"], "percent": volume["percent"]}
        for disk in disks
        for volume in disk["volumes"] or [{**disk, "read_only": False}]
        if not volume["read_only"] and volume["percent"] is not None
    ]


def writable_volumes() -> list[dict]:
    return writable_volumes_de(storage()["disks"])


# ---------- SMART ----------

def _smartctl(disk: dict, *args: str) -> tuple[int, dict]:
    path = f"/dev/{disk['device']}"
    # Enviar comandos SMART exige SYS_ADMIN no NVMe e SYS_RAWIO nos demais, e abrir o disco para escrita.
    cap = "SYS_ADMIN" if disk["type"] == "NVMe" else "SYS_RAWIO"

    def call(*extra: str) -> tuple[int, dict]:
        result = host_helper.run(["smartctl", "-j", *args, *extra, path], timeout=45, cap_add=(cap,),
                                 devices=(f"{path}:{path}:rw",))
        return result.code, json.loads(result.stdout or "{}")

    code, data = call()
    if "USB bridge" in _messages(data):
        code, data = call("-d", "sat")
    return code, data


def _messages(data: dict) -> str:
    return " ".join(m.get("string", "") for m in (data.get("smartctl") or {}).get("messages", []))


def _self_test(data: dict) -> dict:
    """Andamento e último resultado do teste, no formato do ATA ou do NVMe."""
    ata = data.get("ata_smart_data") or {}
    status = (ata.get("self_test") or {}).get("status") or {}
    ata_last = (((data.get("ata_smart_self_test_log") or {}).get("standard") or {}).get("table") or [None])[0]
    nvme = data.get("nvme_self_test_log")
    nvme_last = ((nvme or {}).get("table") or [None])[0]
    test = {"available": False, "running": False, "progress": None, "last": None}
    if ata:
        test["available"] = bool((ata.get("capabilities") or {}).get("self_tests_supported"))
        # Os 4 bits altos do estado valem 15 enquanto o teste roda.
        test["running"] = status.get("value", 0) >> 4 == 15
        if test["running"]:
            test["progress"] = 100 - status.get("remaining_percent", 100)
        if ata_last:
            result = ata_last.get("status") or {}
            test["last"] = {"passed": result.get("passed"), "detail": result.get("string", ""),
                            "hours": ata_last.get("lifetime_hours")}
    elif nvme is not None or "nvme_optional_admin_commands" in data:
        test["available"] = bool((data.get("nvme_optional_admin_commands") or {}).get("self_test", nvme is not None))
        test["running"] = bool(((nvme or {}).get("current_self_test_operation") or {}).get("value"))
        if test["running"]:
            test["progress"] = nvme.get("current_self_test_completion_percent")
        if nvme_last:
            result = nvme_last.get("self_test_result") or {}
            test["last"] = {"passed": result.get("value") == 0, "detail": result.get("string", ""),
                            "hours": nvme_last.get("power_on_hours")}
    return test


def parse_smart(code: int, data: dict) -> dict:
    """Resumo do smartctl. state: ok, standby, unsupported ou error."""
    if code == STANDBY_CODE:
        return {"state": "standby"}
    health = data.get("nvme_smart_health_information_log") or {}
    supported = (data.get("smart_support") or {}).get("available", bool(health or data.get("smart_status")))
    if not supported:
        # Bits 0 e 1: o smartctl não conseguiu nem abrir o disco. Tipo desconhecido é falta de suporte.
        failed = code & 3 and not re.search(r"USB bridge|Unable to detect device type", _messages(data))
        return {"state": "error" if failed else "unsupported"}
    raw = {a.get("id"): (a.get("raw") or {}).get("value")
           for a in (data.get("ata_smart_attributes") or {}).get("table", [])}
    return {
        "state": "ok",
        "model": data.get("model_name") or data.get("scsi_model_name") or "",
        "serial": data.get("serial_number"),
        "firmware": data.get("firmware_version"),
        "healthy": (data.get("smart_status") or {}).get("passed"),
        "temp_c": (data.get("temperature") or {}).get("current"),
        "power_on_hours": (data.get("power_on_time") or {}).get("hours"),
        "power_cycles": data.get("power_cycle_count"),
        "reallocated": raw.get(5),
        "pending": raw.get(197),
        "uncorrectable": raw.get(198),
        "media_errors": health.get("media_errors"),
        "wear_percent": health.get("percentage_used"),
        "test": _self_test(data),
    }


def _read_disk_smart(disk: dict) -> dict:
    base = {"device": f"/dev/{disk['device']}", "name": disk["device"], "model": disk["model"] or disk["type"]}
    if disk["type"] in ("Disco virtual", "Cartão SD ou eMMC"):
        return {**base, "state": "unsupported"}
    try:
        # Disco em repouso não é acordado só para a leitura.
        smart = parse_smart(*_smartctl(disk, "-a", "-n", f"standby,{STANDBY_CODE}"))
    except Exception as exc:
        print(f"[discos] SMART de {disk['device']} falhou: {type(exc).__name__}: {exc}", flush=True)
        smart = {"state": "error"}
    if smart["state"] == "error":
        smart["error"] = "Leitura SMART falhou."
    return {**base, **smart, "model": smart.get("model") or base["model"]}


def _read_smart() -> list[dict]:
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(_read_disk_smart, physical_disks()))


def _smart_ttl(value) -> int:
    testing = any((d.get("test") or {}).get("running") for d in value or [])
    return SMART_TESTING_TTL if testing else SMART_TTL


_smart = Background(_read_smart, _smart_ttl)


def smart() -> dict:
    disks = _smart.get(wait=True)
    return {"available": disks is not None, "disks": disks or [], "message": _smart.error}


def smart_latest(max_age: float) -> tuple[float, list[dict]]:
    """(instante, discos) da última leitura, sem esperar. Mais velha que max_age, pede outra em segundo plano."""
    if time.time() - _smart._read_at > max_age:
        _smart.get()
    return _smart._read_at, (_smart.value or []) if not _smart.error else []


def start_test(name: str, kind: str) -> None:
    """Inicia o teste no próprio disco. ValueError explica por que não dá."""
    disk = next((d for d in physical_disks() if d["device"] == name), None)
    if not disk or kind not in ("short", "long"):
        raise ValueError("Disco ou tipo de teste inválido.")
    current = _read_disk_smart(disk)
    test = current.get("test") or {}
    if current["state"] != "standby" and not test.get("available"):
        raise ValueError("Este disco não oferece teste SMART.")
    if test.get("running"):
        raise ValueError("Já há um teste em andamento neste disco.")
    code, data = _smartctl(disk, "-t", kind)
    # Bits 0 a 2: comando inválido, disco não abriu ou recusou o teste. Os demais são avisos de saúde.
    if code & 7:
        print(f"[discos] teste em {name} recusado: {_messages(data)}", flush=True)
        raise ValueError("O disco recusou o teste SMART.")
    _smart.expire()


def smart_sensors(known: list[dict]) -> list[dict]:
    """Temperatura do SMART para os discos que o kernel não expõe como sensor."""
    devices = [s["device"] for s in known if s["kind"] == "disk" and s["device"]]
    return [
        {"kind": "disk", "source": d["model"], "device": d["name"], "label": "SMART",
         "temp_c": d["temp_c"], "max_c": None, "crit_c": None}
        for d in _smart.get() or []
        if d.get("temp_c") and not any(d["name"].startswith(k) for k in devices)
    ]
