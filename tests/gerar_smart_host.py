"""Gera tests/fixtures/smart_host_casos.json: resumo do SMART a partir da saída do smartctl.

app/host_disks.py::parse_smart diz o estado, a saúde e os contadores que os alertas usam. O Rust
(backend-rs/src/alertas_host.rs) lê o mesmo fixture. Os casos são saídas do smartctl (JSON) pequenas e reais
na forma, sem leitura de disco.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_disks  # noqa: E402

ATA = {
    "model_name": "ST4000VN008", "serial_number": "ZDH1", "firmware_version": "SC60",
    "smart_support": {"available": True}, "smart_status": {"passed": True},
    "temperature": {"current": 34}, "power_on_time": {"hours": 12345}, "power_cycle_count": 210,
    "ata_smart_attributes": {"table": [
        {"id": 5, "raw": {"value": 0}}, {"id": 197, "raw": {"value": 2}}, {"id": 198, "raw": {"value": 0}}]},
    "ata_smart_data": {"capabilities": {"self_tests_supported": True}, "self_test": {"status": {"value": 0x00}}},
    "ata_smart_self_test_log": {"standard": {"table": [
        {"status": {"passed": True, "string": "Completed without error"}, "lifetime_hours": 12300}]}},
}
ATA_FALHANDO = {**ATA, "smart_status": {"passed": False},
                "ata_smart_attributes": {"table": [{"id": 5, "raw": {"value": 40}}, {"id": 197, "raw": {"value": 0}},
                                                    {"id": 198, "raw": {"value": 3}}]}}
ATA_TESTANDO = {**ATA, "ata_smart_data": {"capabilities": {"self_tests_supported": True},
                                           "self_test": {"status": {"value": 0xF9, "remaining_percent": 60}}}}
NVME = {
    "model_name": "Samsung SSD 980", "serial_number": "S6X1", "firmware_version": "3B2QGXA7",
    "smart_support": {"available": True}, "smart_status": {"passed": True},
    "temperature": {"current": 41}, "power_on_time": {"hours": 900}, "power_cycle_count": 55,
    "nvme_smart_health_information_log": {"media_errors": 0, "percentage_used": 3},
    "nvme_optional_admin_commands": {"self_test": True},
    "nvme_self_test_log": {"table": [{"self_test_result": {"value": 0, "string": "Passed"}, "power_on_hours": 880}]},
}
NVME_TESTANDO = {**NVME, "nvme_self_test_log": {"table": []},
                 "nvme_self_test_log_current": None,
                 "nvme_smart_health_information_log": {"media_errors": 1, "percentage_used": 4}}

CASOS = [
    {"nome": "ata saudável", "codigo": 0, "dados": ATA},
    {"nome": "ata prevendo falha", "codigo": 0, "dados": ATA_FALHANDO},
    {"nome": "ata com teste em andamento", "codigo": 0, "dados": ATA_TESTANDO},
    {"nome": "nvme saudável", "codigo": 0, "dados": NVME},
    {"nome": "nvme com erro de mídia e teste", "codigo": 0, "dados": NVME_TESTANDO},
    {"nome": "disco em standby", "codigo": 3, "dados": {}},
    {"nome": "sem suporte a SMART", "codigo": 0, "dados": {"smart_support": {"available": False}}},
    {"nome": "falha ao abrir o disco", "codigo": 2, "dados": {"smart_support": {"available": False},
                                                           "smartctl": {"messages": [{"string": "Permission denied"}]}}},
]

if __name__ == "__main__":
    saida = [{**c, "esperado": host_disks.parse_smart(c["codigo"], c["dados"])} for c in CASOS]
    destino = RAIZ / "tests" / "fixtures" / "smart_host_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for c in saida:
        print(c["nome"], "->", c["esperado"]["state"], c["esperado"].get("healthy"), c["esperado"].get("reallocated"))
