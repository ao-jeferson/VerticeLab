#!/usr/bin/env python3
"""[R11] Grupo 2: gera a parte de senha, usuários e limpeza do tests/fixtures/auth_r11_casos.json
a partir do app/auth.py, app/home_widgets.py e app/wallpapers.py. Cada caso guarda a mensagem exata
que o Python devolve ("ok" se passa), para o Rust reproduzir a mesma resposta.

Uso: python3 scripts/gerar_auth_r11_usuarios.py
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


def mensagem(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
        return "ok"
    except ValueError as exc:
        return str(exc)
    except KeyError:
        return "nao_encontrado"


def loja(usuarios):
    """Cria um auth.json temporário com as contas dadas (senhas falsas de teste)."""
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    tmp.write(json.dumps({"users": usuarios}))
    tmp.close()
    return Path(tmp.name)


def conta(senha, papel="admin", idioma="en", criado=1):
    return {"password": auth.hash_password(senha), "role": papel, "must_change_password": False,
            "created_at": criado, "language": idioma}


def casos_senha():
    base = {"ana": conta("senha-atual-r11", papel="user")}
    cenarios = [
        ("troca_ok", "senha-atual-r11", "nova-senha-r11"),
        ("atual_errada", "outra-senha", "nova-senha-r11"),
        ("nova_curta", "senha-atual-r11", "ab"),
        ("nova_igual_a_atual", "senha-atual-r11", "senha-atual-r11"),
        ("nova_igual_ao_usuario", "senha-atual-r11", "ANA"),
    ]
    saida = []
    for nome, atual, nova in cenarios:
        path = loja(base)
        with mock.patch.object(auth, "AUTH_FILE", path):
            msg = mensagem(auth.change_password, "ana", atual, nova, None)
        saida.append({"nome": nome, "atual": atual, "nova": nova, "usuario": "ana",
                      "atual_confere": atual == "senha-atual-r11", "mensagem": msg})
        path.unlink(missing_ok=True)
    return saida


def casos_criacao():
    base = {"jef": conta("senha-admin-r11", papel="admin", criado=1)}
    cenarios = [
        ("usuario_curto", "a", "senha-r11", "user", "en"),
        ("senha_curta", "bia", "ab", "user", "en"),
        ("papel_invalido", "bia", "senha-r11", "dono", "en"),
        ("nome_repetido", "jef", "senha-r11", "user", "en"),
        ("idioma_invalido", "bia", "senha-r11", "user", "fr"),
        ("senha_igual_ao_usuario", "bia", "BIA", "user", "en"),
        ("criacao_ok", "bia", "senha-r11", "user", "pt-BR"),
    ]
    saida = []
    for nome, usuario, senha, papel, idioma in cenarios:
        path = loja(base)
        with mock.patch.object(auth, "AUTH_FILE", path):
            msg = mensagem(auth.create_user, usuario, senha, papel, idioma)
        saida.append({"nome": nome, "usuario": usuario, "senha": senha, "papel": papel,
                      "idioma": idioma, "mensagem": msg})
        path.unlink(missing_ok=True)
    return saida


def casos_remocao():
    cenarios = [
        ("remover_a_propria_conta", "jef", "jef", {"jef": ("admin", 1), "ana": ("user", 2)}),
        ("usuario_inexistente", "ze", "jef", {"jef": ("admin", 1)}),
        ("ultimo_administrador", "jef", "ana", {"jef": ("admin", 1), "ana": ("user", 2)}),
        ("remover_usuario_comum", "ana", "jef", {"jef": ("admin", 1), "ana": ("user", 2)}),
        ("um_admin_entre_dois", "ana", "jef", {"jef": ("admin", 1), "ana": ("admin", 2)}),
    ]
    saida = []
    for nome, alvo, ator, contas in cenarios:
        base = {k: conta("senha-r11", papel=p, criado=c) for k, (p, c) in contas.items()}
        path = loja(base)
        with mock.patch.object(auth, "AUTH_FILE", path):
            msg = mensagem(auth.delete_user, alvo, ator)
            restante = sorted(json.loads(path.read_text(encoding="utf-8"))["users"].keys()) if msg == "ok" else sorted(base)
        saida.append({"nome": nome, "alvo": alvo, "ator": ator,
                      "contas": {k: {"papel": p, "criado": c} for k, (p, c) in contas.items()},
                      "mensagem": msg, "restantes": restante})
        path.unlink(missing_ok=True)
    return saida


def casos_limpeza():
    widgets = {"jef": [{"id": "w1"}], "ana": [{"id": "w2"}]}
    papeis = {"ana/abc.png": {"owner": "ana", "ext": "png"}, "jef/xyz.jpg": {"owner": "jef", "ext": "jpg"}}
    return {
        "widgets": widgets,
        "widgets_depois_de_remover_ana": {k: v for k, v in widgets.items() if k != "ana"},
        "papeis_de_parede": papeis,
        "papeis_depois_de_remover_ana": {k: v for k, v in papeis.items() if v["owner"] != "ana"},
    }


def main():
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    dados["usuarios"] = {
        "minimo_senha": auth.MIN_PASSWORD_LEN,
        "troca_senha": casos_senha(),
        "criacao": casos_criacao(),
        "remocao": casos_remocao(),
        "limpeza": casos_limpeza(),
    }
    FIXTURE.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for grupo in ("troca_senha", "criacao", "remocao"):
        for c in dados["usuarios"][grupo]:
            print(grupo, c["nome"], "->", c["mensagem"])


if __name__ == "__main__":
    main()
