"""Gera as fixtures de erro 422 com o Pydantic/FastAPI do projeto. Rodar: python3 gerar_erros_pydantic.py > erros_pydantic.json"""
import json
from typing import Literal, Optional
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

app = FastAPI()


class Nota(BaseModel):
    rev: int
    title: str = ""
    text: str = ""


class Span(BaseModel):
    span: Literal[1, 2]


class Altura(BaseModel):
    height: int = Field(ge=0, le=800)


class Tarefa(BaseModel):
    id: str = Field(max_length=40)
    text: str = Field(max_length=400)
    done: bool = False


class Tarefas(BaseModel):
    items: list[Tarefa] = Field(max_length=50)


class Lugar(BaseModel):
    name: str
    region: str = ""
    lat: float = Field(allow_inf_nan=False)
    lon: float = Field(allow_inf_nan=False)


@app.put("/lugar")
def lugar(b: Lugar): return {}


class Ordem(BaseModel):
    ids: list[str] = Field(max_length=20)  # home_widgets.LIMIT no app


@app.put("/nota")
def nota(b: Nota): return {}


@app.put("/span")
def span(b: Span): return {}


@app.put("/altura")
def altura(b: Altura): return {}


@app.put("/tarefas")
def tarefas(b: Tarefas): return {}


@app.put("/ordem")
def ordem(b: Ordem): return {}


casos = {
    "nota_rev_texto": ("/nota", "PUT", {"rev": "x"}),
    "nota_rev_ausente": ("/nota", "PUT", {"title": "a"}),
    "nota_title_numero": ("/nota", "PUT", {"rev": 1, "title": 5}),
    "nota_rev_bool": ("/nota", "PUT", {"rev": True}),
    "nota_rev_decimal": ("/nota", "PUT", {"rev": 1.5}),
    "span_3": ("/span", "PUT", {"span": 3}),
    "span_ausente": ("/span", "PUT", {}),
    "altura_99999": ("/altura", "PUT", {"height": 99999}),
    "altura_negativa": ("/altura", "PUT", {"height": -1}),
    "altura_texto": ("/altura", "PUT", {"height": "x"}),
    "tarefa_texto_longo": ("/tarefas", "PUT", {"items": [{"id": "a", "text": "x" * 401}]}),
    "tarefa_sem_texto": ("/tarefas", "PUT", {"items": [{"id": "a", "done": True}]}),
    "tarefa_done_texto": ("/tarefas", "PUT", {"items": [{"id": "a", "text": "t", "done": "talvez"}]}),
    "tarefas_nao_lista": ("/tarefas", "PUT", {"items": "x"}),
    "ordem_muitos": ("/ordem", "PUT", {"ids": ["x"] * 201}),
    "lugar_lat_texto": ("/lugar", "PUT", {"name": "Rio", "lat": "x", "lon": 1}),
    "lugar_sem_nome": ("/lugar", "PUT", {"lat": 1, "lon": 1}),
    "lugar_lon_ausente": ("/lugar", "PUT", {"name": "Rio", "lat": 1}),
    "lugar_lat_bool": ("/lugar", "PUT", {"name": "Rio", "lat": True, "lon": 1}),
    "lugar_lat_numero_texto": ("/lugar", "PUT", {"name": "Rio", "lat": "-22.9", "lon": "-43.2"}),
    "lugar_region_numero": ("/lugar", "PUT", {"name": "Rio", "region": 5, "lat": 1, "lon": 1}),
    "lugar_lat_fora": ("/lugar", "PUT", {"name": "Rio", "lat": 95, "lon": 1}),
    "corpo_lista": ("/span", "PUT", [1, 2]),
    "corpo_texto": ("/span", "PUT", "span"),
    "corpo_nulo": ("/span", "PUT", None),
}

cli = TestClient(app, raise_server_exceptions=False)
saida = {}
for nome, (caminho, metodo, corpo) in casos.items():
    r = cli.request(metodo, caminho, json=corpo)
    saida[nome] = {"status": r.status_code, "corpo": r.json()}
# JSON inválido: corpo cru
r = cli.put("/span", content=b'{"span": ', headers={"content-type": "application/json"})
saida["json_invalido"] = {"status": r.status_code, "corpo": r.json()}
print(json.dumps(saida, ensure_ascii=False, indent=2))
