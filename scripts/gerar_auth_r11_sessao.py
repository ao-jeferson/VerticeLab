#!/usr/bin/env python3
"""[R11] Gera a parte de sessão/bloqueio do tests/fixtures/auth_r11_casos.json a partir do app/auth.py.

Uso: python3 scripts/gerar_auth_r11_sessao.py  (regrava o fixture; os casos de TOTP e senha ficam)
"""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import auth  # noqa: E402

FIXTURE = RAIZ / "tests" / "fixtures" / "auth_r11_casos.json"
AGORA = 1_700_000_000.0


def chave(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def sessao_casos():
    tok_ok, tok_velho, tok_lixo = "token-valido-r11", "token-vencido-r11", "token-lixo-r11"
    arquivo = {
        chave(tok_ok): ["jef", AGORA + 100],
        chave(tok_velho): ["jef", AGORA - 1],
        chave(tok_lixo): "nao-e-lista",
        "chave-curta": ["ana", AGORA + 5],
    }
    with tempfile.TemporaryDirectory() as tmp:
        caminho = Path(tmp) / "sessions.json"
        caminho.write_text(json.dumps(arquivo), encoding="utf-8")
        with mock.patch.object(auth, "SESSIONS_FILE", caminho), mock.patch("auth.time.time", return_value=AGORA):
            carregadas = auth._load_sessions()
    return {
        "arquivo": arquivo,
        "agora": AGORA,
        # chave -> usuário, só as sessões que o Python aceita ao carregar
        "validas": {k: v[0] for k, v in carregadas.items()},
        "tokens": [
            {"token": tok_ok, "usuario": "jef"},
            {"token": tok_velho, "usuario": None},
            {"token": "token-inexistente-r11", "usuario": None},
        ],
    }


def bloqueio_casos():
    casos = []
    for nome, falhas, esperado in [
        ("quatro_falhas_recentes_nao_bloqueia", [-10, -20, -30, -40], False),
        ("cinco_falhas_recentes_bloqueia", [-10, -20, -30, -40, -50], True),
        ("cinco_falhas_antigas_nao_bloqueia", [-301, -302, -303, -304, -305], False),
        ("mistura_so_conta_as_recentes", [-301, -10, -20, -30, -40], False),
    ]:
        with mock.patch("auth.time.time", return_value=AGORA):
            auth.FAILURES_FILE.unlink(missing_ok=True)
            auth.FAILURES_FILE.write_text(json.dumps({"10.0.0.9": [AGORA + d for d in falhas]}), encoding="utf-8")
            got = auth.is_locked("10.0.0.9")
        casos.append({"nome": nome, "falhas_segundos_atras": [-d for d in falhas], "agora": AGORA,
                      "bloqueado": esperado})
        assert got == esperado, (nome, got)
    auth.FAILURES_FILE.unlink(missing_ok=True)
    return casos


def main():
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    sessao = sessao_casos()
    for token in sessao["tokens"]:
        k = chave(token["token"])
        assert (sessao["validas"].get(k) == token["usuario"]) or (token["usuario"] is None and k not in sessao["validas"])
    dados["sessao"] = sessao
    dados["bloqueio"] = bloqueio_casos()
    dados["cookie"] = {"max_age": auth.SESSION_TTL, "atributos": ["HttpOnly", "Path=/", "SameSite=strict"]}
    FIXTURE.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("ok")


if __name__ == "__main__":
    main()
