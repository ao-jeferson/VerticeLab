"""Gera tests/fixtures/app_endereco_compose_casos.json chamando app_public_address REAL (app/main.py)
com um compose ausente, inválido, ilegível em UTF-8 e com domínio vazio. Sem rede e sem Docker.
Rodar a partir da raiz do repositório: python3 scripts/gera-fixture-compose-alcance.py
"""
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import main  # noqa: E402

CASOS = [
    ("compose ausente", None, "exemplo.com"),
    ("yaml inválido", b"services: [\n", "exemplo.com"),
    ("compose sem serviço do app", b"services:\n  outro:\n    image: x\n", "exemplo.com"),
    ("ilegível em UTF-8", b"services:\n  meuapp:\n    image: \xff\xfe\n", "exemplo.com"),
    ("sem domínio, nada é lido", b"\xff\xfe", ""),
]


def roda(conteudo, dominio):
    with tempfile.TemporaryDirectory() as tmp:
        if conteudo is not None:
            pasta = Path(tmp) / main.APPS_DIR / "meuapp"
            pasta.mkdir(parents=True)
            (pasta / "docker-compose.yml").write_bytes(conteudo)
        async def cache(chave, ttl, fn):
            return await fn()
        with mock.patch.object(main, "REPO_DIR", Path(tmp)), mock.patch.object(main, "DOMAIN", dominio), \
             mock.patch.object(main, "_require_admin", lambda request: None), \
             mock.patch.object(main, "_cached_async", new=cache):
            try:
                return {"resposta": asyncio.run(main.app_public_address("meuapp", request=None))}
            except Exception as exc:  # FastAPI devolve 500 para exceção não tratada
                return {"erro": type(exc).__name__}


saida = []
for titulo, conteudo, dominio in CASOS:
    saida.append({"titulo": titulo,
                  "conteudo_hex": None if conteudo is None else conteudo.hex(),
                  "dominio": dominio,
                  "resultado": roda(conteudo, dominio)})
destino = RAIZ / "tests" / "fixtures" / "app_endereco_compose_casos.json"
destino.write_text(json.dumps({"casos": saida}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gravado", destino)
for c in saida:
    print(" ", c["titulo"], "->", c["resultado"])
