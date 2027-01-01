"""Gera tests/fixtures/app_diagnostico_casos.json: a função diagnose do app/app_diagnosis.py com fatos falsos.

Não toca no Docker nem na rede; só a parte pura do diagnóstico. Rodar a partir da raiz do repositório.
"""
import json
import pathlib
import sys

raiz = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(raiz / "app"))
import app_diagnosis as ad  # noqa: E402

casos_entrada = [
    ("ausente", {"name": "meuapp", "exists": False}),
    ("parado com código", {"name": "meuapp", "exists": True, "status": "exited", "exit_code": 2}),
    ("morto sem código", {"name": "meuapp", "exists": True, "status": "dead", "exit_code": None}),
    ("criado", {"name": "meuapp", "exists": True, "status": "created"}),
    ("pausado", {"name": "meuapp", "exists": True, "status": "paused"}),
    ("loop de reinicio", {"name": "meuapp", "exists": True, "status": "running", "restart_count": 4}),
    ("reiniciando", {"name": "meuapp", "exists": True, "status": "restarting", "restart_count": 0}),
    ("tarefa que terminou", {"name": "meuapp", "exists": True, "status": "exited", "finished": True, "exit_code": 0}),
    ("OOM", {"name": "meuapp", "exists": True, "status": "running", "oom_killed": True}),
    ("saúde falhando e porta fechada", {"name": "meuapp", "exists": True, "status": "running", "health": "unhealthy", "port_open": False, "networks": ["proxy"]}),
    ("sem rede", {"name": "meuapp", "exists": True, "status": "running", "networks": []}),
    ("vizinho parado", {"name": "meuapp", "exists": True, "status": "running", "networks": ["proxy"], "dependencies": [{"service": "db", "status": "exited"}, {"service": "cache", "status": "running"}]}),
    ("rota ausente", {"name": "meuapp", "exists": True, "status": "running", "networks": ["proxy"], "expects_route": True, "route": None}),
    ("rota 502", {"name": "meuapp", "exists": True, "status": "running", "networks": ["proxy"], "expects_route": True, "route": {"ok": False, "code": 502}}),
    ("rota 404", {"name": "meuapp", "exists": True, "status": "running", "networks": ["proxy"], "expects_route": True, "route": {"ok": False, "code": 404}}),
    ("rota 500", {"name": "meuapp", "exists": True, "status": "running", "networks": ["proxy"], "expects_route": True, "route": {"ok": False, "code": 500}}),
    ("pressão de memória e CPU", {"name": "meuapp", "exists": True, "status": "running", "networks": ["proxy"], "resources": {"memory_percent": 95.0, "cpu_percent": 91.5}}),
    ("atualização disponível", {"name": "meuapp", "exists": True, "status": "running", "networks": ["proxy"], "update_available": True}),
    ("problema do log com passos", {"name": "meuapp", "exists": True, "status": "running", "networks": ["proxy"], "last_error": "boom", "log_problems": [{"id": "permissao", "titulo": "Sem permissão", "explicacao": "A pasta é do root.", "passos": [{"onde": "recriar", "texto": "Clique em Recriar."}, {"onde": "yaml", "texto": "Confira o :ro."}]}]}),
    ("tudo certo", {"name": "meuapp", "exists": True, "status": "running", "networks": ["proxy"], "health": "healthy", "port_open": True}),
]

casos = []
for titulo, facts in casos_entrada:
    casos.append({"titulo": titulo, "facts": facts, "resultado": ad.diagnose(facts)})

destino = raiz / "tests" / "fixtures" / "app_diagnostico_casos.json"
destino.write_text(json.dumps({"casos": casos}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("fixture gravada:", destino, len(casos), "casos")
