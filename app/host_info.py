"""Nome e sensores do host, sem acesso além do que o container já tem.

O nome vem do daemon do Docker (o do container é o id dele). Os sensores vêm do /sys,
que o Docker expõe somente leitura e mostra o hardware do host.
"""
from __future__ import annotations


from __future__ import annotations
import os
import re
import socket
import time
from pathlib import Path

import docker

SYS = Path("/sys")
CPU_DRIVERS = {"coretemp", "k10temp", "zenpower", "cpu_thermal"}
CPU_ZONE_RE = re.compile(r"x86_pkg_temp|cpu|soc|package", re.IGNORECASE)
DRIVER_KINDS = {
    **dict.fromkeys(CPU_DRIVERS, "cpu"),
    **dict.fromkeys(("drivetemp", "nvme"), "disk"),
    **dict.fromkeys(("jc42", "spd5118"), "memory"),
    **dict.fromkeys(("amdgpu", "radeon", "nouveau", "i915", "xe"), "gpu"),
}
HOSTNAME_TTL = 60
_hostname: tuple[float, str] = (0.0, "")


def hostname() -> str:
    """Nome do SO do host. Vazio se o Docker nunca respondeu: o id do container não serve."""
    global _hostname
    read_at, name = _hostname
    if name and time.time() - read_at < HOSTNAME_TTL:
        return name
    try:
        name = docker.from_env(timeout=5).info().get("Name") or name
    except Exception:
        if not name and not os.path.exists("/.dockerenv"):
            name = socket.gethostname()
    _hostname = (time.time(), name)
    return name


def _text(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def memory_kb(text: str) -> tuple[int, int]:
    """(em uso, total) em KB, do conteúdo de /proc/meminfo. Zero para o que não aparece."""
    total = available = 0
    for line in text.splitlines():
        if line.startswith("MemTotal:"):
            total = int(line.split()[1])
        elif line.startswith("MemAvailable:"):
            available = int(line.split()[1])
    return total - available, total


def _celsius(path: Path) -> float | None:
    """Leitura em milésimos de grau. None para ausente, erro ou valor que sensor desligado devolve."""
    try:
        value = int(_text(path)) / 1000.0
    except ValueError:
        return None
    return round(value, 1) if 0 < value < 150 else None


def _device_name(hwmon: Path, driver: str) -> tuple[str, str]:
    """(nome no sistema, modelo) do disco a que o sensor pertence."""
    device = hwmon / "device"
    if driver == "drivetemp":
        name = next((p.name for p in sorted((device / "block").glob("*"))), "")
    else:
        name = os.path.basename(os.path.realpath(device))
    return name, _text(device / "model")


def _hwmon(only_cpu: bool) -> list[dict]:
    sensors = []
    for hwmon in sorted((SYS / "class/hwmon").glob("hwmon*")):
        driver = _text(hwmon / "name")
        kind = DRIVER_KINDS.get(driver, "other")
        if only_cpu and kind != "cpu":
            continue
        device, model = _device_name(hwmon, driver) if kind == "disk" else ("", "")
        inputs = sorted(hwmon.glob("temp*_input"), key=lambda p: int(re.sub(r"\D", "", p.name) or 0))
        for path in inputs:
            temp = _celsius(path)
            if temp is None:
                continue
            index = path.name.removesuffix("_input")
            sensors.append({
                "kind": kind,
                "source": model or driver,
                "device": device,
                "label": _text(hwmon / f"{index}_label") or index,
                "temp_c": temp,
                "max_c": _celsius(hwmon / f"{index}_max"),
                "crit_c": _celsius(hwmon / f"{index}_crit"),
            })
    return sensors


def fans() -> list[dict]:
    """Ventoinhas em RPM, lidas do hwmon. Lista vazia se o host não expõe nenhuma."""
    out = []
    for hwmon in sorted((SYS / "class/hwmon").glob("hwmon*")):
        driver = _text(hwmon / "name")
        for path in sorted(hwmon.glob("fan*_input"), key=lambda p: int(re.sub(r"\D", "", p.name) or 0)):
            try:
                rpm = int(_text(path))
            except ValueError:
                continue
            index = path.name.removesuffix("_input")
            out.append({"label": _text(hwmon / f"{index}_label") or driver or index, "rpm": rpm})
    return out


def _thermal_zones() -> list[dict]:
    sensors = []
    for zone in sorted((SYS / "class/thermal").glob("thermal_zone*")):
        # Zona que também aparece em hwmon já foi lida lá.
        if any(zone.glob("hwmon*")):
            continue
        name = _text(zone / "type")
        temp = _celsius(zone / "temp")
        if temp is not None:
            kind = "cpu" if CPU_ZONE_RE.search(name) else "other"
            sensors.append({"kind": kind, "source": name, "device": "", "label": name,
                            "temp_c": temp, "max_c": None, "crit_c": None})
    return sensors


def cpu_sensors() -> list[dict]:
    return _hwmon(only_cpu=True) or [s for s in _thermal_zones() if s["kind"] == "cpu"]


def cpu_temperature(sensors: list[dict]) -> float | None:
    """Temperatura do pacote; sem ela, o núcleo mais quente. None se não há sensor de CPU."""
    package = [s["temp_c"] for s in sensors if re.search(r"Package|Tctl|Tdie", s["label"], re.IGNORECASE)]
    return max(package or [s["temp_c"] for s in sensors], default=None)


def all_sensors() -> list[dict]:
    """Todos os sensores. Só sob demanda: ler o de um HD pode adiar o repouso do disco."""
    return _hwmon(only_cpu=False) + _thermal_zones()
