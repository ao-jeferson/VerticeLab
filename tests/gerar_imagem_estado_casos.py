"""Gera tests/fixtures/imagem_estado_casos.json: compose_check.image_state com um Docker falso.
Cada caso diz o que o cliente faz: 'local' (já existe), 'registro' (existe no registro), ou o erro dele."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import docker  # noqa: E402
import compose_check  # noqa: E402


class ErroAPI(docker.errors.APIError):
    def __init__(self, texto):
        super().__init__(texto, explanation=texto)


class ErroSemExplicacao(docker.errors.APIError):
    def __init__(self):
        super().__init__("x", explanation=None)


class Imagens:
    def __init__(self, modo, texto=""):
        self.modo, self.texto = modo, texto

    def get(self, ref):
        if self.modo == "local":
            return object()
        raise docker.errors.ImageNotFound("nao existe localmente")

    def get_registry_data(self, ref):
        if self.modo == "registro":
            return object()
        if self.modo == "erro_api":
            raise ErroAPI(self.texto)
        if self.modo == "erro_rede":
            raise ConnectionError(self.texto or "rede")
        raise ErroAPI(self.texto)


class Cliente:
    def __init__(self, imagens):
        self.images = imagens


CASOS = [
    ("local", "nginx:alpine", "local", ""),
    ("registro", "nginx:alpine", "registro", ""),
    ("nao encontrada", "x/y:1", "erro_api", "manifest unknown: manifest unknown"),
    ("negada", "x/privada:1", "erro_api", "denied: requested access to the resource is denied"),
    ("nao autorizada", "x/y:1", "erro_api", "unauthorized: authentication required"),
    ("nome invalido", "Nome Ruim", "erro_api", "invalid reference format"),
    ("outro erro da API", "x/y:1", "erro_api", "too many requests"),
    ("rede", "x/y:1", "erro_rede", "rede caiu"),
    ("variavel", "nginx:${TAG}", "registro", ""),
]
saida = []
for nome, imagem, modo, texto in CASOS:
    esperado = compose_check.image_state(Cliente(Imagens(modo, texto)), imagem)
    saida.append({"nome": nome, "imagem": imagem, "modo": modo, "texto": texto, "esperado": esperado})
Path(__file__).parent.joinpath("fixtures", "imagem_estado_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for c in saida:
    print(c["nome"], "->", c["esperado"]["state"], "|", c["esperado"]["detail"])
