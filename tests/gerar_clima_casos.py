"""Gera tests/fixtures/clima_casos.json a partir de app/api/clima.py real.

Cobre a montagem da resposta de GET /api/weather com o JSON do wttr.in: sucesso, campos que faltam
e tipos trocados (que viram o erro fixo). A chamada ao wttr.in fica de fora.
Uso: python3 tests/gerar_clima_casos.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
# api.deps abre o histórico ao importar; fora do servidor, numa pasta temporária.
os.environ.setdefault("VERTICELAB_DATA_DIR", tempfile.mkdtemp())
from api import clima  # noqa: E402

ATUAL = {"temp_C": "24", "weatherDesc": [{"value": "Partly cloudy"}], "humidity": "70", "FeelsLikeC": "26"}

CASOS = [
    ("sucesso", "Sao Paulo", {"current_condition": [ATUAL]}),
    ("sucesso_com_acento", "São Paulo", {"current_condition": [ATUAL]}),
    ("cidade_vazia", "", {"current_condition": [ATUAL]}),
    ("numeros_em_vez_de_texto", "Curitiba",
     {"current_condition": [{"temp_C": 18, "weatherDesc": [{"value": "Rain"}], "humidity": 91.5}]}),
    ("valores_nulos", "Recife",
     {"current_condition": [{"temp_C": None, "weatherDesc": [{"value": None}], "humidity": None}]}),
    ("usa_so_o_primeiro", "Natal",
     {"current_condition": [ATUAL, {"temp_C": "1", "weatherDesc": [{"value": "x"}], "humidity": "1"}]}),
    ("sem_current_condition", "Sao Paulo", {"weather": []}),
    ("current_condition_vazio", "Sao Paulo", {"current_condition": []}),
    ("current_condition_objeto", "Sao Paulo", {"current_condition": {"0": ATUAL}}),
    ("current_condition_texto", "Sao Paulo", {"current_condition": "abc"}),
    ("item_e_lista", "Sao Paulo", {"current_condition": [["24"]]}),
    ("sem_temp", "Sao Paulo",
     {"current_condition": [{"weatherDesc": [{"value": "Sunny"}], "humidity": "50"}]}),
    ("sem_humidity", "Sao Paulo",
     {"current_condition": [{"temp_C": "30", "weatherDesc": [{"value": "Sunny"}]}]}),
    ("sem_weatherDesc", "Sao Paulo", {"current_condition": [{"temp_C": "30", "humidity": "50"}]}),
    ("weatherDesc_vazio", "Sao Paulo",
     {"current_condition": [{"temp_C": "30", "weatherDesc": [], "humidity": "50"}]}),
    ("weatherDesc_texto", "Sao Paulo",
     {"current_condition": [{"temp_C": "30", "weatherDesc": "Sunny", "humidity": "50"}]}),
    ("weatherDesc_sem_value", "Sao Paulo",
     {"current_condition": [{"temp_C": "30", "weatherDesc": [{"text": "Sunny"}], "humidity": "50"}]}),
    ("weatherDesc_item_texto", "Sao Paulo",
     {"current_condition": [{"temp_C": "30", "weatherDesc": ["Sunny"], "humidity": "50"}]}),
    ("resposta_lista", "Sao Paulo", [{"current_condition": [ATUAL]}]),
    ("resposta_texto", "Sao Paulo", "Unknown location"),
    ("resposta_nula", "Sao Paulo", None),
]

saida = {"casos": [
    {"nome": nome, "city": city, "entrada": entrada, "esperado": clima._weather_from(city, entrada)}
    for nome, city, entrada in CASOS
]}
destino = RAIZ / "tests" / "fixtures" / "clima_casos.json"
destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gerado", destino, len(saida["casos"]), "casos")
