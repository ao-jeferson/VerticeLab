"""Gera tests/fixtures/komodo_deploy_casos.json a partir de app/komodo_setup.py real.

Cobre interrupted_by_prune e failure_reason, que decidem se um deploy do Komodo é repetido e o motivo da falha.
Uso: python3 tests/gerar_komodo_deploy.py
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import komodo_setup  # noqa: E402

CASOS = [
    ("sucesso", {"success": True, "target": {"id": "s1"}, "logs": []}),
    ("sem_alvo", {"success": False, "target": {}, "logs": [{"success": False, "stderr": "lease x does not exist"}]}),
    ("limpeza_de_imagem", {"success": False, "target": {"id": "s1"},
                           "logs": [{"success": True, "stderr": ""},
                                    {"success": False, "stderr": "failed to get lease: lease abc does not exist"}]}),
    ("outra_falha", {"success": False, "target": {"id": "s1"}, "logs": [{"success": False, "stderr": "boom"}]}),
    ("quebra_de_linha_na_mensagem", {"success": False, "target": {"id": "s1"},
                                     "logs": [{"success": False, "stderr": "lease\nx does not exist"}]}),
    ("motivo_sem_logs", {"success": False, "target": {"id": "s1"}, "logs": []}),
    ("motivo_com_ansi_e_tags", {"success": False, "target": {"id": "s1"},
                                "logs": [{"success": True, "stage": "Pull", "stdout": "ok"},
                                         {"success": False, "stage": "Deploy",
                                          "stderr": "\x1b[31mErro\x1b[0m <b>fim</b>", "stdout": ""}]}),
    ("motivo_so_na_saida", {"success": False, "target": {"id": "s1"},
                            "logs": [{"success": False, "stage": "Build", "stderr": "", "stdout": "  saída  "}]}),
    ("motivo_vazio", {"success": False, "target": {"id": "s1"},
                      "logs": [{"success": False, "stage": "Build", "stderr": "", "stdout": ""}]}),
    ("motivo_longo", {"success": False, "target": {"id": "s1"},
                      "logs": [{"success": False, "stage": "Deploy", "stderr": "ç" * 500 + "FIM"}]}),
]

saida = {"casos": []}
for nome, update in CASOS:
    saida["casos"].append({
        "nome": nome,
        "update": update,
        "interrompido_por_limpeza": komodo_setup.interrupted_by_prune(update),
        "motivo": komodo_setup.failure_reason(update),
    })
destino = RAIZ / "tests" / "fixtures" / "komodo_deploy_casos.json"
destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gerado", destino, len(saida["casos"]), "casos")
