#!/usr/bin/env python3
"""[R11] Item 1: recuperação por código enviado, gerada pelo app/auth.py.

Cada caso guarda a mensagem do Python. O código de 6 dígitos é fixo no caso (secrets.randbelow mockado),
e nunca é impresso. Uso: python3 scripts/gerar_auth_r11_recuperacao.py
"""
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
CODIGO = 123456  # só para o teste; o Python gera 6 dígitos com secrets.randbelow


def loja(usuarios):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    tmp.write(json.dumps({"users": usuarios}))
    tmp.close()
    return Path(tmp.name)


def conta():
    return {"password": auth.hash_password("senha-antiga-r11"), "role": "admin",
            "must_change_password": False, "created_at": 1, "language": "en"}


def pede(usuario, agora):
    """Devolve o código em claro (só nos testes) ou None, como request_recovery."""
    with mock.patch("auth.time.time", return_value=agora), mock.patch("auth.secrets.randbelow", return_value=CODIGO):
        return auth.request_recovery(usuario)


def casos_pedido():
    path = loja({"jef": conta()})
    saida = []
    with mock.patch.object(auth, "AUTH_FILE", path):
        auth._recovery.clear()
        saida.append({"nome": "usuario_inexistente", "agora_s": 0, "gera": pede("ze", AGORA) is not None})
        saida.append({"nome": "primeiro_pedido", "agora_s": 0, "gera": pede("jef", AGORA) is not None})
        saida.append({"nome": "segundo_pedido_em_59s", "agora_s": 59, "gera": pede("jef", AGORA + 59) is not None})
        saida.append({"nome": "novo_pedido_em_60s", "agora_s": 60, "gera": pede("jef", AGORA + 60) is not None})
    path.unlink(missing_ok=True)
    auth._recovery.clear()
    return saida


def erro(fn, *a):
    try:
        fn(*a)
        return "ok"
    except ValueError as exc:
        return str(exc)


def casos_confirmacao():
    cenarios = [
        ("codigo_errado", "000000", "nova-senha-r11", 0, True, "Código inválido ou expirado. Peça um novo."),
        ("senha_curta", str(CODIGO), "ab", 0, True, "A senha precisa ter pelo menos 3 caracteres."),
        ("senha_igual_ao_nome", str(CODIGO), "JEF", 0, True, "A senha não pode ser igual ao usuário."),
        ("codigo_certo", str(CODIGO), "nova-senha-r11", 0, True, "ok"),
        ("codigo_vencido_em_901s", str(CODIGO), "nova-senha-r11", 901, True, "Código inválido ou expirado. Peça um novo."),
        ("conta_removida", str(CODIGO), "nova-senha-r11", 0, False, "Código inválido ou expirado. Peça um novo."),
    ]
    saida = []
    for nome, codigo, nova, atraso, existe, esperado in cenarios:
        path = loja({"jef": conta()} if existe else {"outro": conta()})
        with mock.patch.object(auth, "AUTH_FILE", path):
            auth._recovery.clear()
            pede("jef", AGORA)
            msg = None
            with mock.patch("auth.time.time", return_value=AGORA + atraso):
                msg = erro(auth.confirm_recovery, "jef", codigo, nova)
        saida.append({"nome": nome, "codigo": codigo, "nova": nova, "atraso_s": atraso,
                      "conta_existe": existe, "mensagem": msg})
        assert msg == esperado, (nome, msg)
        path.unlink(missing_ok=True)
        auth._recovery.clear()
    # Cinco erros e o certo depois: o sexto envio é recusado com a mensagem de muitas tentativas.
    path = loja({"jef": conta()})
    with mock.patch.object(auth, "AUTH_FILE", path):
        auth._recovery.clear()
        pede("jef", AGORA)
        with mock.patch("auth.time.time", return_value=AGORA):
            msgs = [erro(auth.confirm_recovery, "jef", "000000", "nova-senha-r11") for _ in range(5)]
            msgs.append(erro(auth.confirm_recovery, "jef", str(CODIGO), "nova-senha-r11"))
    path.unlink(missing_ok=True)
    auth._recovery.clear()
    saida.append({"nome": "seis_tentativas", "mensagens": msgs})
    return saida


def main():
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    dados["recuperacao"] = {
        "agora": AGORA, "codigo": str(CODIGO), "ttl": auth.RECOVERY_TTL,
        "cooldown": auth.RECOVERY_COOLDOWN, "max_tentativas": auth.RECOVERY_MAX_ATTEMPTS,
        "pedido": casos_pedido(), "confirmacao": casos_confirmacao(),
    }
    FIXTURE.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("ok")


if __name__ == "__main__":
    main()
