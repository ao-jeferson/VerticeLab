#!/usr/bin/env python3
"""[R11] Grupo 3: TOTP completo e códigos de recuperação de uso único, gerados pelo app/auth.py.

Uso: python3 scripts/gerar_auth_r11_totp.py  (regrava a seção "segundo_fator" do fixture)
"""
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import auth  # noqa: E402
import totp  # noqa: E402

FIXTURE = RAIZ / "tests" / "fixtures" / "auth_r11_casos.json"
AGORA = 1_700_000_000.0
SEGREDO = "JBSWY3DPEHPK3PXP"  # segredo de teste, não é de conta real


def loja(usuarios):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    tmp.write(json.dumps({"users": usuarios}))
    tmp.close()
    return Path(tmp.name)


def conta(senha="senha-r11-totp", extra=None):
    base = {"password": auth.hash_password(senha), "role": "admin", "must_change_password": False,
            "created_at": 1, "language": "en"}
    base.update(extra or {})
    return base


def erro(fn, *args):
    try:
        fn(*args)
        return "ok"
    except ValueError as exc:
        return str(exc)
    except KeyError:
        return "nao_encontrado"


def ativacao_casos():
    base = AGORA
    atual = totp.code_at(SEGREDO, int(base) // 30)
    saida = []
    for nome, extra, codigo in [
        ("sem_configuracao_pendente", {}, atual),
        ("codigo_errado", {"totp_pending": SEGREDO}, "000000"),
        ("ativacao_ok", {"totp_pending": SEGREDO}, atual),
    ]:
        path = loja({"jef": conta(extra=extra)})
        with mock.patch.object(auth, "AUTH_FILE", path), mock.patch.object(auth, "PENDING_FILE", path.with_name("login_pendente.json")), mock.patch("totp.time.time", return_value=base):
            msg = erro(auth.totp_confirm_setup, "jef", codigo)
            ativo = json.loads(path.read_text(encoding="utf-8"))["users"]["jef"].get("totp") is not None
        saida.append({"nome": nome, "extra": extra, "codigo": codigo, "agora": base,
                      "mensagem": msg, "ativo_depois": ativo})
        path.unlink(missing_ok=True)
    return saida


def consumo_casos():
    """Sequência sobre uma conta com TOTP ativo e 2 códigos de recuperação de uso único."""
    base = int(AGORA) // 30
    recuperacao = ["aaaa1111-bbbb2222", "cccc3333-dddd4444"]
    hashes = [auth.hash_password(c) for c in recuperacao]
    passos = [
        ("codigo_do_app", totp.code_at(SEGREDO, base)),
        ("mesmo_codigo_do_app_de_novo", totp.code_at(SEGREDO, base)),
        ("recuperacao_com_maiusculas", "AAAA1111-BBBB2222"),
        ("recuperacao_ja_usada", "aaaa1111-bbbb2222"),
        ("recuperacao_errada", "eeee5555-ffff6666"),
        ("segunda_recuperacao_ok", "cccc3333-dddd4444"),
    ]
    tot = {"secret": SEGREDO, "last_counter": -1, "recovery": hashes}
    path = loja({"jef": conta(extra={"totp": tot})})
    saida = []
    with mock.patch.object(auth, "AUTH_FILE", path), mock.patch.object(auth, "PENDING_FILE", path.with_name("login_pendente.json")), mock.patch("totp.time.time", return_value=AGORA):
        for nome, codigo in passos:
            ok = auth.check_second_factor("jef", codigo)
            saida.append({"nome": nome, "codigo": codigo, "aceito": ok})
    path.unlink(missing_ok=True)
    return {"agora": AGORA, "recuperacao_em_texto": recuperacao, "hashes": hashes, "passos": saida}


def pendente_casos():
    """Token de primeira etapa: 5 erros invalidam, e depois disso nem o código certo vale."""
    base = int(AGORA) // 30
    path = loja({"jef": conta(extra={"totp": {"secret": SEGREDO, "last_counter": -1, "recovery": []}})})
    resultados = []
    with mock.patch.object(auth, "AUTH_FILE", path), mock.patch.object(auth, "PENDING_FILE", path.with_name("login_pendente.json")), mock.patch("auth.time.time", return_value=AGORA), \
            mock.patch("totp.time.time", return_value=AGORA):
        auth.PENDING_FILE.unlink(missing_ok=True)
        token = auth.create_pending_login("jef")
        for _ in range(4):
            resultados.append(auth.take_pending_login(token, "000000") is None)
        resultados.append(auth.take_pending_login(token, totp.code_at(SEGREDO, base)) == "jef")
        auth.PENDING_FILE.unlink(missing_ok=True)
        token2 = auth.create_pending_login("jef")
        for _ in range(5):
            auth.take_pending_login(token2, "000000")
        ultimo = auth.take_pending_login(token2, totp.code_at(SEGREDO, base))
        auth.PENDING_FILE.unlink(missing_ok=True)
        token3 = auth.create_pending_login("jef")
    with mock.patch.object(auth, "AUTH_FILE", path), mock.patch.object(auth, "PENDING_FILE", path.with_name("login_pendente.json")), mock.patch("auth.time.time", return_value=AGORA + 301):
        vencido = auth.take_pending_login(token3, totp.code_at(SEGREDO, base))
    path.unlink(missing_ok=True)
    auth.PENDING_FILE.unlink(missing_ok=True)
    return {"agora": AGORA, "max_tentativas": auth.PENDING_MAX_ATTEMPTS, "ttl": auth.PENDING_TTL,
            "quatro_erros_depois_codigo_certo_aceito": resultados[:4] == [True] * 4 and resultados[4] is True,
            "cinco_erros_depois_codigo_certo": ultimo, "vencido_depois_de_5_minutos": vencido}


def desativacao_casos():
    out = []
    for nome, senha in [("senha_errada", "errada-r11"), ("senha_certa", "senha-r11-totp")]:
        path = loja({"jef": conta(extra={"totp": {"secret": SEGREDO, "last_counter": -1, "recovery": []}})})
        with mock.patch.object(auth, "AUTH_FILE", path), mock.patch.object(auth, "PENDING_FILE", path.with_name("login_pendente.json")):
            msg = erro(auth.totp_disable, "jef", senha)
            ativo = "totp" in json.loads(path.read_text(encoding="utf-8"))["users"]["jef"]
        out.append({"nome": nome, "senha": senha, "mensagem": msg, "ativo_depois": ativo})
        path.unlink(missing_ok=True)
    return out


def main():
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    dados["segundo_fator"] = {
        "ativacao": ativacao_casos(),
        "consumo": consumo_casos(),
        "pendente": pendente_casos(),
        "desativacao": desativacao_casos(),
    }
    FIXTURE.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(dados["segundo_fator"], ensure_ascii=False)[:600])


if __name__ == "__main__":
    main()
