"""Gera tests/fixtures/version_notes_casos.json: version_notes.images, changes, message e parse, cada frase com caso próprio."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import version_notes  # noqa: E402

BASE = """services:
  meuapp:
    image: nginx:1
    environment:
      MODO: a
      SAI: x
    volumes:
      - /srv/x:/dados
    ports:
      - "8080:80"
    labels:
      - traefik.http.routers.meuapp.rule=Host(`meuapp.exemplo.com`)
    restart: always
"""
CASOS_MUDANCA = {
    "imagem muda": BASE.replace("nginx:1", "nginx:2"),
    "variavel entra": BASE.replace("      SAI: x\n", "      SAI: x\n      NOVA: y\n"),
    "variavel sai": BASE.replace("      SAI: x\n", ""),
    "valor muda (sem mostrar o valor)": BASE.replace("MODO: a", "MODO: b"),
    "pasta entra": BASE.replace("      - /srv/x:/dados\n", "      - /srv/x:/dados\n      - /srv/y:/outra\n"),
    "porta sai": BASE.replace('      - "8080:80"\n', ""),
    "endereco muda": BASE.replace("meuapp.exemplo.com", "outro.exemplo.com"),
    "outra opcao muda": BASE.replace("restart: always", "restart: no"),
    "servico entra": BASE + "  extra:\n    image: redis\n",
    "servico sai": BASE + "  extra:\n    image: redis\n",
}
mudancas = []
for nome, depois in CASOS_MUDANCA.items():
    antes = BASE
    if nome == "servico sai":
        antes, depois = depois, BASE
    mudancas.append({"nome": nome, "antes": antes, "depois": depois, "esperado": version_notes.changes(antes, depois)})

imagens = [{"entrada": BASE + "  outro:\n    build: .\n", "esperado": version_notes.images(BASE + "  outro:\n    build: .\n")}]
mensagem = []
exemplo = version_notes.message("Atualiza meuapp", "Fulano", "painel", {"meuapp": "nginx:1"}, {"meuapp": "nginx:2"},
                                ["Imagem: nginx:1 passa a nginx:2"])
mensagem.append({"entrada": {"assunto": "Atualiza meuapp", "quem": "Fulano", "origem": "painel",
                             "instalado": {"meuapp": "nginx:1"}, "entrando": {"meuapp": "nginx:2"},
                             "mudancas": ["Imagem: nginx:1 passa a nginx:2"]}, "esperado": exemplo})
mensagem.append({"entrada": {"assunto": "Vazio", "quem": "x", "origem": "y", "instalado": {}, "entrando": {}, "mudancas": []},
                 "esperado": version_notes.message("Vazio", "x", "y", {}, {}, [])})
leitura = [{"entrada": exemplo, "esperado": version_notes.parse(exemplo)},
           {"entrada": "Commit antigo\n\nfeito à mão", "esperado": version_notes.parse("Commit antigo\n\nfeito à mão")}]
saida = {"mudancas": mudancas, "imagens": imagens, "mensagem": mensagem, "leitura": leitura}
Path(__file__).parent.joinpath("fixtures", "version_notes_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for m in mudancas:
    print(m["nome"], "->", m["esperado"])
