"""Gera tests/fixtures/endereco_compose_casos.json chamando as funções reais de app/main.py e app/app_options.py:
_app_url, _fill_address e repair_yaml. Só as entradas são trocadas: admin_sync.read_setting (LAN_IP), DOMAIN e _app_details (catálogo)."""
import json
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_options  # noqa: E402
import main  # noqa: E402

COMPOSES = {
    "rede do servidor": "services:\n  meuapp:\n    image: x\n    network_mode: host\n",
    "com porta publicada": "services:\n  meuapp:\n    image: x\n    ports:\n      - \"8100:80\"\n",
    "sem porta publicada": "services:\n  meuapp:\n    image: x\n",
    "https da porta interna": "services:\n  meuapp:\n    image: x\n    ports:\n      - \"8443:443\"\n    labels:\n      - traefik.http.services.meuapp.loadbalancer.server.port=443\n",
}
CASOS = []
for nome, compose in COMPOSES.items():
    for dominio in ["exemplo.com", ""]:
        for lan in ["10.0.0.5", ""]:
            for https in [None, 443]:
                req = main.PublishRequest(app_id="meuapp", image="x", port=443 if "https" in nome else 80, subdomain="app")
                with mock.patch.object(main, "DOMAIN", dominio), \
                     mock.patch.object(main.admin_sync, "read_setting", side_effect=lambda k, v=lan: v if k == "LAN_IP" else ""), \
                     mock.patch.object(main, "_app_details", return_value={"https_port": https} if https else {}):
                    url = main._app_url(req, compose)
                CASOS.append({"nome": nome, "compose": compose, "app": "meuapp", "sub": "app", "dominio": dominio,
                              "lan": lan, "https_port": https, "port": req.port, "esperado": url})

PREENCHE = []
texto = "services:\n  meuapp:\n    environment:\n      URL: {endereco}\n      HOST: {host}\n      SENHA: ${SENHA}\n"
for lan in ["10.0.0.5", ""]:
    opcoes = app_options.Options(env=[{"name": "URL", "value": "{endereco}", "secret": False}])
    req = main.PublishRequest(app_id="meuapp", image="x", port=80, subdomain="app", options=opcoes)
    with mock.patch.object(main, "DOMAIN", "exemplo.com"), mock.patch.object(main.admin_sync, "read_setting", return_value=lan), \
         mock.patch.object(main, "_app_details", return_value={}):
        try:
            saida = main._fill_address(req, texto)
        except main.HTTPException:
            saida = None
    PREENCHE.append({"lan": lan, "texto": texto, "esperado": saida})

REPARA = []
for entrada in ["a: 1\n", "services:\n  x:\n    command:\n      -\n        \"abc\"\n", "x: \"aberta\n  fecha\"\n", "x: \"a\"\r\ny: 'b'\n"]:
    REPARA.append({"entrada": entrada, "esperado": list(app_options.repair_yaml(entrada))})

Path(__file__).parent.joinpath("fixtures", "endereco_compose_casos.json").write_text(
    json.dumps({"url": CASOS, "preenche": PREENCHE, "repara": REPARA}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(CASOS), len(PREENCHE), len(REPARA))
