"""Contrato da API: compara o OpenAPI gerado com docs/api-contrato.json.

Falha se uma rota some ou muda de formato sem atualizar o contrato.
Para atualizar de propósito (mudança de API aprovada):
    VERTICELAB_ATUALIZAR_CONTRATO=1 python3 -m unittest tests.test_api_contrato
"""
import json
import os
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import main  # noqa: E402

CONTRATO = RAIZ / "docs" / "api-contrato.json"


def contrato_atual():
    esquema = main.app.openapi()
    # Remove o título e a versão do app: não são parte do contrato das rotas.
    esquema.get("info", {}).pop("version", None)
    return json.dumps(esquema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


class ContratoDaApi(unittest.TestCase):
    def test_contrato_bate_com_o_snapshot(self):
        atual = contrato_atual()
        if os.environ.get("VERTICELAB_ATUALIZAR_CONTRATO") == "1":
            CONTRATO.parent.mkdir(parents=True, exist_ok=True)
            CONTRATO.write_text(atual, encoding="utf-8")
            self.skipTest("contrato atualizado")
        self.assertTrue(CONTRATO.exists(), "docs/api-contrato.json não existe; gere com VERTICELAB_ATUALIZAR_CONTRATO=1")
        salvo = CONTRATO.read_text(encoding="utf-8")
        self.assertEqual(
            salvo, atual,
            "A API mudou em relação ao contrato. Se a mudança é intencional, rode com VERTICELAB_ATUALIZAR_CONTRATO=1 e envie o diff.",
        )


if __name__ == "__main__":
    unittest.main()
