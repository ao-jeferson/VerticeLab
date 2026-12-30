"""Gera tests/fixtures/sensores_host_casos.json: sensores de CPU, temperatura e memória do host.

Cada caso monta uma árvore de /sys (hwmon e thermal) e um meminfo. O Python (app/host_info.py) diz
quais sensores de CPU saem, a temperatura e a memória que o alerta usa. O Rust
(backend-rs/src/alertas_host.rs) monta a mesma árvore e tem de dar o mesmo resultado.
"""
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_info  # noqa: E402

MEMINFO = "MemTotal:       16384000 kB\nMemFree:         1000000 kB\nMemAvailable:    4096000 kB\n"
MEMINFO_TIE = "MemTotal:       8388608 kB\nMemAvailable:    5242880 kB\n"  # 3 GB em uso, total 8,0 GB

CASOS = [
    {"nome": "coretemp com pacote e núcleos",
     "hwmon": [{"nome": "hwmon0", "driver": "coretemp", "entradas": {
         "temp1_input": "45000", "temp1_label": "Package id 0", "temp1_max": "100000",
         "temp2_input": "41000", "temp2_label": "Core 0",
         "temp3_input": "42500", "temp3_label": "Core 1"}}],
     "thermal": [], "meminfo": MEMINFO},
    {"nome": "sem rótulo usa o índice do sensor",
     "hwmon": [{"nome": "hwmon1", "driver": "k10temp", "entradas": {"temp1_input": "61250"}}],
     "thermal": [], "meminfo": MEMINFO_TIE},
    {"nome": "hwmon de disco não é CPU e fica de fora",
     "hwmon": [{"nome": "hwmon2", "driver": "nvme", "entradas": {"temp1_input": "55000", "temp1_label": "Composite"}},
               {"nome": "hwmon3", "driver": "coretemp", "entradas": {"temp1_input": "50000", "temp1_label": "Package id 0"}}],
     "thermal": [], "meminfo": MEMINFO},
    {"nome": "sem hwmon de CPU usa a zona térmica da CPU",
     "hwmon": [],
     "thermal": [{"nome": "thermal_zone0", "tipo": "x86_pkg_temp", "temp": "63000"},
                 {"nome": "thermal_zone1", "tipo": "acpitz", "temp": "38000"}],
     "meminfo": MEMINFO},
    {"nome": "zona que já aparece em hwmon não conta duas vezes",
     "hwmon": [{"nome": "hwmon0", "driver": "cpu_thermal", "entradas": {"temp1_input": "70000", "temp1_label": "CPU"}}],
     "thermal": [{"nome": "thermal_zone0", "tipo": "cpu-thermal", "temp": "70000", "com_hwmon": True}],
     "meminfo": MEMINFO},
    {"nome": "leitura fora da faixa e sensor desligado somem",
     "hwmon": [{"nome": "hwmon0", "driver": "coretemp", "entradas": {
         "temp1_input": "0", "temp1_label": "Desligado", "temp2_input": "160000", "temp2_label": "Absurdo",
         "temp3_input": "47500", "temp3_label": "Package id 0"}}],
     "thermal": [], "meminfo": MEMINFO},
    {"nome": "sem nenhum sensor de CPU",
     "hwmon": [], "thermal": [], "meminfo": ""},
]


def monta(raiz: Path, caso: dict) -> None:
    sysdir = raiz / "sys" / "class"
    for h in caso["hwmon"]:
        d = sysdir / "hwmon" / h["nome"]
        d.mkdir(parents=True)
        (d / "name").write_text(h["driver"] + "\n")
        for arquivo, valor in h["entradas"].items():
            (d / arquivo).write_text(valor + "\n")
    for z in caso["thermal"]:
        d = sysdir / "thermal" / z["nome"]
        d.mkdir(parents=True)
        (d / "type").write_text(z["tipo"] + "\n")
        (d / "temp").write_text(z["temp"] + "\n")
        if z.get("com_hwmon"):
            (d / "hwmon0").mkdir()


def rodar(caso: dict) -> dict:
    with tempfile.TemporaryDirectory() as pasta:
        raiz = Path(pasta)
        monta(raiz, caso)
        original = host_info.SYS
        host_info.SYS = raiz / "sys"
        try:
            sensores = host_info.cpu_sensors()
        finally:
            host_info.SYS = original
    used_kb, total_kb = host_info.memory_kb(caso["meminfo"])
    return {
        "sensores": [{"label": s["label"], "temp_c": s["temp_c"], "kind": s["kind"]} for s in sensores],
        "temp_c": host_info.cpu_temperature(sensores),
        "mem_used_gb": round(used_kb / 1024 / 1024, 1),
        "mem_total_gb": round(total_kb / 1024 / 1024, 1),
    }


if __name__ == "__main__":
    saida = [{**caso, "esperado": rodar(caso)} for caso in CASOS]
    destino = RAIZ / "tests" / "fixtures" / "sensores_host_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for caso in saida:
        print(caso["nome"], "->", caso["esperado"])
