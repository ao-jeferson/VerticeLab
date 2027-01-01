"""Gera as fixtures de corpo JSON ilegível com o Python e o FastAPI da imagem do painel.

Rodar com o mesmo Python do app/Dockerfile (3.12) e o FastAPI de app/requirements.txt:
  uv run --python 3.12 --with fastapi==0.115.6 --with httpx==0.28.1 \
    python gerar_json_invalido.py > json_invalido_casos.json

Cada caso guarda o corpo cru (hex), o tipo do conteúdo e o que o FastAPI respondeu.
O Rust (`corpo_json.rs`) tem de dar a mesma resposta ou repassar ao Python quando o
Python aceitaria o corpo (NaN, BOM, UTF-16, surrogate).
"""
import json
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

app = FastAPI()


class Span(BaseModel):
    span: int


class Todo(BaseModel):
    text: str
    done: bool = False


class Layout(BaseModel):
    # Como HomeLayoutSave: todos os campos têm padrão, mas o corpo continua obrigatório.
    order: list[str] = Field(default_factory=list)


@app.put("/span")
def span(b: Span): return {"ok": True}


@app.post("/todos")
def todos(b: list[Todo]): return {"ok": True}


@app.put("/layout")
def layout(b: Layout): return {"ok": True}


TEXTOS = [
    '{"items": ', "{", "[", " ", "\n", "\t\r\n ",
    '{"a" 1}', '{"a": 1 "b": 2}', '{"a": 1,}', "[1,]", "[1 2]", "{'a': 1}", "{,}", "[,]",
    '{"a": tru}', '{"a": nul', '{"a": nul}', '{"a": fals}', "nulo", "truex", "null x",
    '{"a": "abc', '{"a": "ab\\', '{"a": "\\x"}', '{"a": "\\u12"}', '{"a": "\\u12G4"}',
    '{"a": "\\u0041', '{"a": "\\u0041"', '{"a": "\\ud800\\u12G4"}', '{"a": "\\ud800\\uDC0"}',
    '{"a": "\\ud800\\udc00" x', '{"a": "\\ud800x"} y',
    '{"a": "tab\there"}', '{"a": "linha\nnova"}', '{"a": "\x1f"}', '{"a": "\x7f"} x',
    '{"a": 1} x', "{} {}", '{"a": 1}}', "[] ]",
    '{"á": "ç", "b": }', '"😀" x', '{"emoji😀": 1,, }', '["ção", ',
    "-", "-x", "01", "1.", "1.e5", "1e", "1e+", "1e+x", "1E5 x", ".5", "+1", "0x10",
    "[1.5e]", '{"a": -}', "[-0.0e-0, 1.2.3]", "[1e5e]", "-Infinit", "[-Infinity x]",
    "[Infinit]", "[NaN x]", "[Na]",
    '{"a": NaN}', '{"a": Infinity}', "-Infinity", '{"a": "\\ud800"}', '{"a": 1e400}',
    '{"span": "x"', "[" * 100, "[" * 190 + "x", "[" * 300,
    '{"a": [1, {"b": [true, false, null, "x\\n\\"\\/\\b\\f\\r\\t\\\\"]}], "c": }',
]

BYTES = [
    b'{"a": "\xff"}', b"\xc3", b'{"a": "\xc3\x28"}', b'{"a": "\xed\xa0\x80"}',
    b'{"a": "\xed\xa0\x80\xff"}', b"\x00{", b"{\x00", b"{\x00\x00\x00",
    b"\xef\xbb\xbf{}", b"\xef\xbb\xbf{", b"\xff\xfe{\x00", b"\x00", b"{\x00}",
    b"", b'{"span": 1' + b"\x80",
]

TIPOS = ["application/json", "application/json; charset=utf-8", "Application/JSON",
         "application/vnd.api+json", "text/json", "application/x-json"]

cli = TestClient(app, raise_server_exceptions=False)


def caso(caminho, metodo, corpo, tipo):
    r = cli.request(metodo, caminho, content=corpo, headers={"content-type": tipo})
    try:
        resposta = r.json()
    except ValueError:
        resposta = r.text
    return {"caminho": caminho, "metodo": metodo, "tipo": tipo, "corpo_hex": corpo.hex(),
            "status": r.status_code, "resposta": resposta}


saida = []
for texto in TEXTOS:
    saida.append(caso("/span", "PUT", texto.encode("utf-8"), "application/json"))
for corpo in BYTES:
    saida.append(caso("/span", "PUT", corpo, "application/json"))
for caminho, metodo in (("/todos", "POST"), ("/layout", "PUT")):
    saida.append(caso(caminho, metodo, b"", "application/json"))
    saida.append(caso(caminho, metodo, b'{"x": ', "application/json"))
for tipo in TIPOS:
    saida.append(caso("/span", "PUT", b'{"span": ', tipo))
json.dump({"python": sys.version.split()[0], "casos": saida}, sys.stdout, ensure_ascii=False, indent=1)
print()
