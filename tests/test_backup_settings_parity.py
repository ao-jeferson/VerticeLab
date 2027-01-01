#!/usr/bin/env python3
"""
Parity tests for PUT /api/app-backups/settings between Rust and Python backends.
Runs against fake data (no real backups, no real data).
"""

import json
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.paridade_http import (
    carrega_casos,
    compara_response,
    executa_teste,
    relatorio,
)


async def main():
    """Load test cases and run parity tests."""

    fixture_file = "tests/fixtures/backup_settings_casos.json"

    with open(fixture_file) as f:
        dados = json.load(f)

    casos = dados.get("casos", [])

    if not casos:
        print(f"Erro: nenhum caso encontrado em {fixture_file}")
        return 1

    print(f"[backup_settings_parity] {len(casos)} casos carregados")

    resultados = []
    for caso in casos:
        resultado = await executa_teste(caso)
        resultados.append(resultado)

        status = "✓" if resultado["ok"] else "✗"
        print(f"{status} {caso['id']}: {caso['description']}")
        if not resultado["ok"]:
            print(f"  Erro: {resultado.get('erro', 'desconhecido')}")

    # Gera relatório
    ok_count = sum(1 for r in resultados if r["ok"])
    total_count = len(resultados)

    print(f"\nResumo: {ok_count}/{total_count} casos passaram")

    if ok_count == total_count:
        print("[backup_settings_parity] sucesso: todos os testes passaram")
        return 0
    else:
        print(f"[backup_settings_parity] falha: {total_count - ok_count} testes falharam")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
