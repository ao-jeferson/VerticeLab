#!/usr/bin/env python3
"""[R11] Item 2: respostas HTTP de login, logout, me, senha, usuários, TOTP e recuperação, geradas pelo
app Python com TestClient. O Rust (backend-rs/src/auth_r11_rotas.rs, só em teste) lê a mesma seção
"http" do tests/fixtures/auth_r11_casos.json e precisa responder igual: status, JSON, cookie e erro.

Normalização (vale nos dois lados): "pending" vira "<token>"; "recovery_codes" vira {"quantidade": n}.
Sem sessão, token falso e administrador ou usuário comum são cobertos. Senhas e segredos são falsos.
Uso: python3 scripts/gerar_auth_r11_http.py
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
SEGREDO = "JBSWY3DPEHPK3PXP"  # segredo de teste
COUNTER = int(AGORA) // 30

ESTADO_INICIAL = {
    "jef": {"password": "senha-admin-r11", "role": "admin", "created_at": 1700000000, "language": "en"},
    "ana": {"password": "senha-ana-r11", "role": "user", "created_at": 1700000001, "language": "en"},
}

# Depois de ativar com o código do contador N, o mesmo código não vale de novo (replay): o login usa N+1.
# Cada passo: nome, método, caminho, sessão (rótulo do cookie, "falso" ou None), corpo,
# e rótulo onde guardar o cookie que a resposta criar. "$codigo_atual" e "$pendente" são trocados.
PASSOS = [
    {"nome": "me_sem_sessao", "m": "GET", "p": "/api/auth/me"},
    {"nome": "login_senha_errada", "m": "POST", "p": "/api/auth/login", "c": {"username": "jef", "password": "errada-r11"}},
    {"nome": "login_admin", "m": "POST", "p": "/api/auth/login", "c": {"username": "jef", "password": "senha-admin-r11"}, "g": "admin"},
    {"nome": "me_admin", "m": "GET", "p": "/api/auth/me", "s": "admin"},
    {"nome": "login_comum", "m": "POST", "p": "/api/auth/login", "c": {"username": "ana", "password": "senha-ana-r11"}, "g": "comum"},
    {"nome": "lista_usuarios_comum", "m": "GET", "p": "/api/users", "s": "comum"},
    {"nome": "criar_usuario_sendo_comum", "m": "POST", "p": "/api/users", "s": "comum", "c": {"username": "bia", "password": "senha-bia-r11", "role": "user", "language": "en"}},
    {"nome": "criar_usuario_nome_curto", "m": "POST", "p": "/api/users", "s": "admin", "c": {"username": "a", "password": "senha-r11", "role": "user"}},
    {"nome": "criar_usuario_ok", "m": "POST", "p": "/api/users", "s": "admin", "c": {"username": "bia", "password": "senha-bia-r11", "role": "user", "language": "en"}},
    {"nome": "remover_usuario_sendo_comum", "m": "DELETE", "p": "/api/users/bia", "s": "comum"},
    {"nome": "remover_a_propria_conta", "m": "DELETE", "p": "/api/users/jef", "s": "admin"},
    {"nome": "remover_inexistente", "m": "DELETE", "p": "/api/users/zed", "s": "admin"},
    {"nome": "remover_usuario_ok", "m": "DELETE", "p": "/api/users/bia", "s": "admin"},
    {"nome": "senha_atual_errada", "m": "POST", "p": "/api/auth/password", "s": "comum", "c": {"current": "errada-r11", "new": "nova-ana-r11"}},
    {"nome": "troca_senha_ok", "m": "POST", "p": "/api/auth/password", "s": "comum", "c": {"current": "senha-ana-r11", "new": "nova-ana-r11"}},
    {"nome": "me_com_token_falso", "m": "GET", "p": "/api/auth/me", "s": "falso"},
    {"nome": "totp_status_inicial", "m": "GET", "p": "/api/auth/totp", "s": "admin"},
    {"nome": "totp_setup", "m": "POST", "p": "/api/auth/totp/setup", "s": "admin"},
    {"nome": "totp_ativar_codigo_certo", "m": "POST", "p": "/api/auth/totp/enable", "s": "admin", "c": {"code": "$codigo_atual"}},
    {"nome": "totp_status_ativo", "m": "GET", "p": "/api/auth/totp", "s": "admin"},
    {"nome": "login_com_totp_pede_segundo_fator", "m": "POST", "p": "/api/auth/login", "c": {"username": "jef", "password": "senha-admin-r11"}, "guarda_pendente": True},
    {"nome": "segundo_fator_errado", "m": "POST", "p": "/api/auth/login/totp", "c": {"pending": "$pendente", "code": "000000"}},
    {"nome": "segundo_fator_certo", "m": "POST", "p": "/api/auth/login/totp", "c": {"pending": "$pendente", "code": "$codigo_proximo"}, "g": "admin2"},
    {"nome": "desativar_totp_senha_errada", "m": "POST", "p": "/api/auth/totp/disable", "s": "admin2", "c": {"password": "errada-r11"}},
    {"nome": "language_idioma_invalido", "m": "POST", "p": "/api/auth/language", "s": "admin2", "c": {"language": "invalid"}},
    {"nome": "language_ok", "m": "POST", "p": "/api/auth/language", "s": "admin2", "c": {"language": "pt-BR"}},
    {"nome": "me_apos_mudar_language", "m": "GET", "p": "/api/auth/me", "s": "admin2"},
    {"nome": "logout", "m": "POST", "p": "/api/auth/logout", "s": "admin2"},
    {"nome": "me_depois_do_logout", "m": "GET", "p": "/api/auth/me", "s": "admin2"},
    {"nome": "pedir_codigo_recuperacao", "m": "POST", "p": "/api/auth/recover/request", "c": {"username": "jef"}},
    {"nome": "confirmar_recuperacao_codigo_errado", "m": "POST", "p": "/api/auth/recover/confirm", "c": {"username": "jef", "code": "000000", "new_password": "nova-jef-r11"}},
    {"nome": "pedir_recuperacao_conta_inexistente", "m": "POST", "p": "/api/auth/recover/request", "c": {"username": "zed"}},
    {"nome": "login_conta_inexistente", "m": "POST", "p": "/api/auth/login", "c": {"username": "zed", "password": "x-r11"}},
]


def normaliza(body):
    if isinstance(body, dict):
        out = dict(body)
        if "pending" in out:
            out["pending"] = "<token>"
        if isinstance(out.get("recovery_codes"), list):
            out["recovery_codes"] = {"quantidade": len(out["recovery_codes"])}
        return out
    return body


def cookie_resumo(resp):
    valor = resp.headers.get("set-cookie")
    if not valor:
        return None
    partes = [p.strip() for p in valor.split(";")]
    resumo = {"nome": partes[0].split("=")[0], "max_age": None, "httponly": False, "path": None, "samesite": None}
    for atributo in partes[1:]:
        k, _, v = atributo.partition("=")
        k = k.lower()
        if k == "max-age":
            resumo["max_age"] = int(v)
        elif k == "httponly":
            resumo["httponly"] = True
        elif k == "path":
            resumo["path"] = v
        elif k == "samesite":
            resumo["samesite"] = v.lower()
    return resumo


def gera():
    import main
    from fastapi.testclient import TestClient

    tmp = tempfile.TemporaryDirectory()
    store = Path(tmp.name) / "auth.json"
    store.write_text(json.dumps({"users": {
        nome: {**dados, "password": auth.hash_password(dados["password"]), "must_change_password": False}
        for nome, dados in ESTADO_INICIAL.items()}}), encoding="utf-8")
    sessoes = Path(tmp.name) / "sessions.json"

    rotulos = {}
    pendente = {}
    resultados = []
    client = TestClient(main.app)
    patches = [
        mock.patch.object(auth, "AUTH_FILE", store),
        mock.patch.object(auth, "PENDING_FILE", store.with_name("login_pendente.json")),
        mock.patch.object(auth, "FAILURES_FILE", store.with_name("falhas_login.json")),
        mock.patch.object(auth, "SESSIONS_FILE", sessoes),
        mock.patch("auth.time.time", return_value=AGORA),
        mock.patch("totp.time.time", return_value=AGORA),
        mock.patch("totp.generate_secret", return_value=SEGREDO),
        mock.patch.object(main, "_sync_panels", return_value=[]),
        mock.patch.object(main, "_log_activity", return_value=None),
        mock.patch.object(main, "wallpapers", create=True),
        mock.patch.object(main, "home_widgets", create=True),
        mock.patch.object(main, "print", create=True, new=lambda *a, **k: None),
    ]
    for p in patches:
        p.start()
    try:
        auth._sessions.clear()
        auth.FAILURES_FILE.unlink(missing_ok=True)
        auth.PENDING_FILE.unlink(missing_ok=True)
        auth._recovery.clear()
        for passo in PASSOS:
            client.cookies.clear()
            cabecalhos = {}
            if passo.get("s") == "falso":
                cabecalhos["cookie"] = "vl_session=token-falso-r11"
            elif passo.get("s"):
                cabecalhos["cookie"] = f"vl_session={rotulos[passo['s']]}"
            corpo = json.loads(json.dumps(passo.get("c")).replace("$codigo_atual", str(totp.code_at(SEGREDO, COUNTER))).replace("$codigo_proximo", str(totp.code_at(SEGREDO, COUNTER + 1))).replace("$pendente", pendente.get("valor", "")))  if passo.get("c") is not None else None
            resp = client.request(passo["m"], passo["p"], json=corpo, headers=cabecalhos)
            try:
                body = normaliza(resp.json())
            except ValueError:
                body = resp.text
            ck = cookie_resumo(resp)
            if passo.get("g") and ck:
                rotulos[passo["g"]] = resp.cookies.get("vl_session")
            if passo.get("guarda_pendente"):
                pendente["valor"] = resp.json().get("pending", "")
            resultados.append({"nome": passo["nome"], "entrada": {
                "metodo": passo["m"], "caminho": passo["p"], "sessao": passo.get("s"),
                "corpo": passo.get("c"), "guarda_como": passo.get("g"),
                "guarda_pendente": bool(passo.get("guarda_pendente"))},
                "status": resp.status_code, "corpo": body, "cookie": ck})
    finally:
        for p in patches:
            p.stop()
        auth._sessions.clear()
    return {"agora": AGORA, "segredo": SEGREDO, "contador": COUNTER, "estado_inicial": ESTADO_INICIAL,
            "senhas_de_teste": {"jef": "senha-admin-r11", "ana": "senha-ana-r11"}, "passos": resultados}


def main_fn():
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    dados["http"] = gera()
    FIXTURE.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for p in dados["http"]["passos"]:
        print(p["status"], p["nome"])


if __name__ == "__main__":
    main_fn()
