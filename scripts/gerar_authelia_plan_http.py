#!/usr/bin/env python3
"""Paridade HTTP de GET /api/authelia/plan entre Python e Rust.

O Rust (backend-rs/src/main.rs, authelia_plan) lê a mesma resposta
que o Python gera quando há domínio real, usuários prontos e Authelia
desligado ou ligado. Sem domínio, status é "sem_dominio". Com domínio,
status é "plano" e o diff é mascarado.

Normalização: diff e env_keys precisam bater em ordem (determinístico).
Segredos aparecem como "<segredo>" no diff mascarado.

Uso: python3 scripts/gerar_authelia_plan_http.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))

FIXTURE = RAIZ / "tests" / "fixtures" / "authelia_plan_casos.json"

CASOS = [
    ("sem_dominio", "", "", []),
    ("dominio_placeholder", "seudominio.com", "", []),
    ("dominio_real_sem_usuarios", "exemplo.com.br", "", []),
    ("dominio_real_com_admin", "exemplo.com.br", "/srv/stacks/authelia/authelia", [
        ("jef", "$scrypt$ln=14,r=8,p=1$c2FsdA$aGFzaA", True)
    ]),
]


def gera():
    import auth  # noqa: E402
    import api.deps  # noqa: E402
    import main  # noqa: E402
    from fastapi.testclient import TestClient

    resultados = []
    admin_user = {"username": "admin", "role": "admin"}

    for nome, dominio, authelia_dir, usuarios in CASOS:
        tmp = tempfile.TemporaryDirectory()
        base = Path(tmp.name)
        infra = base / "infra"
        infra.mkdir()

        env_text = f"DOMAIN={dominio}\n" if dominio else ""
        (infra / ".env").write_text(env_text)

        if authelia_dir:
            authelia_full = base / authelia_dir.lstrip("/")
            authelia_full.mkdir(parents=True)

        patches = [
            mock.patch.dict(os.environ, {
                "DOMAIN": dominio,
                "VERTICELAB_HOST_INFRA": str(infra),
                "VL_AUTHELIA_DIR": authelia_dir or "/srv/stacks/authelia/authelia",
                "VL_AUTHELIA_APPLY": "1",
            }),
            mock.patch.object(auth, "authelia_users", return_value=(usuarios, [])),
            mock.patch.object(main, "_require_session", return_value=admin_user),
            mock.patch.object(main, "_require_admin", return_value=admin_user),
            mock.patch.object(main, "_has_authelia", return_value=False),
        ]

        for p in patches:
            p.start()

        try:
            client = TestClient(main.app)
            resp = client.get("/api/authelia/plan")

            body = resp.json()
            if body.get("env_keys"):
                body["env_keys"] = sorted(set(body["env_keys"]))

            if body.get("files"):
                for f in body["files"]:
                    if "diff" in f:
                        lines = f["diff"].split("\n")
                        f["diff"] = "\n".join([l for l in lines
                                             if not (l.startswith("+ AUTHELIA_") and "SECRET=" in l)])

            resultados.append({
                "nome": nome,
                "status": resp.status_code,
                "body": body,
            })
        finally:
            for p in patches:
                p.stop()
            tmp.cleanup()

    return {"casos": resultados}


if __name__ == "__main__":
    fixture = gera()
    FIXTURE.write_text(json.dumps(fixture, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✓ Gerado {FIXTURE} com {len(fixture['casos'])} casos")
