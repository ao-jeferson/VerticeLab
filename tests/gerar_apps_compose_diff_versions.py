#!/usr/bin/env python3
"""Gera fixtures de paridade para GET /api/apps/{name}/compose, diff, versions."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def run_git(args: list[str], cwd: Path) -> str:
    """Roda git em um diretório."""
    resultado = subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {resultado.stderr}")
    return resultado.stdout.strip()


def criar_repo_temporario():
    """Cria um repositório Git com apps falsos junto ao fixture, para portabilidade."""
    # Salva o repositório ao lado do fixture para ser portável entre máquinas
    fixtures_dir = RAIZ / "tests" / "fixtures"
    temp = fixtures_dir / ".repo"

    # Remove repo anterior se existir (para regenerar limpo)
    if temp.exists():
        shutil.rmtree(temp)
    temp.mkdir(parents=True)

    # Inicia repositório
    run_git(["init"], temp)
    run_git(["config", "user.email", "test@test.com"], temp)
    run_git(["config", "user.name", "Test User"], temp)

    # Cria um app simples
    app1 = temp / "App" / "myapp"
    app1.mkdir(parents=True)
    (app1 / "docker-compose.yml").write_text("version: '3'\nservices:\n  web:\n    image: nginx:latest\n")

    # Primeiro commit
    run_git(["add", "."], temp)
    run_git(["commit", "-m", "feat(app): myapp v1"], temp)
    commit1 = run_git(["rev-parse", "HEAD"], temp)

    # Modifica o app
    (app1 / "docker-compose.yml").write_text("version: '3'\nservices:\n  web:\n    image: nginx:1.19\n")

    # Segundo commit
    run_git(["add", "."], temp)
    run_git(["commit", "-m", "feat(app): myapp v2"], temp)
    commit2 = run_git(["rev-parse", "HEAD"], temp)

    # Cria outro app
    app2 = temp / "App" / "otherw"
    app2.mkdir(parents=True)
    (app2 / "docker-compose.yml").write_text("version: '3'\nservices:\n  api:\n    image: python:3.11\n")

    # Terceiro commit
    run_git(["add", "."], temp)
    run_git(["commit", "-m", "feat(app): otherw v1"], temp)
    commit3 = run_git(["rev-parse", "HEAD"], temp)

    return temp, commit1, commit2, commit3


def gerar_fixtures():
    """Gera o arquivo de fixtures."""
    temp, commit1, commit2, commit3 = criar_repo_temporario()

    casos = [
        {"tipo": "compose", "nome": "myapp", "repo": str(temp), "esperado_status": 200},
        {"tipo": "compose", "nome": "otherw", "repo": str(temp), "esperado_status": 200},
        {"tipo": "compose", "nome": "nonexistent", "repo": str(temp), "esperado_status": 404},
        {"tipo": "diff", "nome": "myapp", "commit": commit1, "to_apply": False, "repo": str(temp), "esperado_status": 200},
        {"tipo": "diff", "nome": "myapp", "commit": commit2, "to_apply": False, "repo": str(temp), "esperado_status": 200},
        {"tipo": "diff", "nome": "myapp", "commit": commit1, "to_apply": True, "repo": str(temp), "esperado_status": 200},
        {"tipo": "versions", "nome": "myapp", "repo": str(temp), "esperado_status": 200},
        {"tipo": "versions", "nome": "otherw", "repo": str(temp), "esperado_status": 200},
        {"tipo": "versions", "nome": "nonexistent", "repo": str(temp), "esperado_status": 404},
    ]

    destino = RAIZ / "tests" / "fixtures" / "apps_compose_diff_versions_casos.json"
    destino.parent.mkdir(parents=True, exist_ok=True)

    saida = {"repo": str(temp), "commit1": commit1, "commit2": commit2, "commit3": commit3, "casos": casos}
    destino.write_text(json.dumps(saida, indent=2) + "\n", encoding="utf-8")
    print(f"✓ Gerado {destino} com {len(casos)} casos")
    print(f"  Repositório em: {temp}")


if __name__ == "__main__":
    gerar_fixtures()
