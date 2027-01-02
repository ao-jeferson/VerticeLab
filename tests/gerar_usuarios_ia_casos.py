#!/usr/bin/env python3
"""Gera fixtures para testes de paridade HTTP das rotas usuarios-IA.

Rota 1: GET /api/notifications/push/key - retorna chave VAPID pública
Rota 2: POST /api/notifications/push/subscribe - registra subscription
Rota 3: POST /api/credentials/{name}/reveal - revela credencial com senha admin

Rodas com dados FALSOS: nunca credenciais reais, nunca push real, nunca chave real.
"""
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

def gerar_casos():
    """Gera casos de teste de paridade para as 3 rotas."""
    return {
        "push_key": {
            "descricao": "GET /api/notifications/push/key: retorna chave VAPID pública",
            "casos": [
                {
                    "nome": "push_key_gera_primeiro",
                    "descricao": "Primeira chamada gera par VAPID",
                    "esperado_status": 200,
                    "esperado_corpo": {"public_key": ""},  # será preenchido na execução
                    "precisa_limpar_antes": True,
                }
            ]
        },
        "push_subscribe": {
            "descricao": "POST /api/notifications/push/subscribe: registra subscription",
            "casos": [
                {
                    "nome": "push_subscribe_valido",
                    "descricao": "Subscrição válida com endpoint fake",
                    "corpo": {
                        "endpoint": "https://example.com/push/fake-uuid-12345",
                        "keys": {
                            "p256dh": "BLadtFBQwTHKI3hxu8B5e4lE-T9ePy-O1VhLAK9_QRb6H6GlCLiIUHKTXUKI_aEhN0Q_lL0BoKEjVsYfABcIVHk",
                            "auth": "EJ5KK5aKO5LyGDwLSqJWVQ"
                        }
                    },
                    "esperado_status": 200,
                    "esperado_corpo": {"status": "ok"},
                },
                {
                    "nome": "push_subscribe_outro_endpoint",
                    "descricao": "Segundo endpoint também registrado",
                    "corpo": {
                        "endpoint": "https://example.com/push/outro-uuid-67890"
                    },
                    "esperado_status": 200,
                    "esperado_corpo": {"status": "ok"},
                },
                {
                    "nome": "push_subscribe_endpoint_vazio",
                    "descricao": "Endpoint vazio retorna 400",
                    "corpo": {"endpoint": ""},
                    "esperado_status": 400,
                    "esperado_erro": True,
                },
            ]
        },
        "credentials_reveal": {
            "descricao": "POST /api/credentials/{name}/reveal: revela credencial",
            "casos": [
                {
                    "nome": "reveal_inexistente",
                    "descricao": "Credencial inexistente retorna 500",
                    "credencial": "test_fake_credential_xyz",
                    "senha": "senha_admin_fake_123",
                    "esperado_status": 500,
                    "esperado_erro": True,
                },
                {
                    "nome": "reveal_senha_errada",
                    "descricao": "Senha incorreta retorna 403",
                    "credencial": "test_fake_credential",
                    "senha": "senha_errada_xyz",
                    "esperado_status": 403,
                    "esperado_erro": True,
                },
                {
                    "nome": "reveal_ia_openai_bloqueada",
                    "descricao": "ia_openai nunca pode ser revelada",
                    "credencial": "ia_openai",
                    "senha": "senha_admin_fake_123",
                    "esperado_status": 403,
                    "esperado_erro": True,
                    "esperado_mensagem": "não pode ser revelada",
                },
                {
                    "nome": "reveal_ia_claude_bloqueada",
                    "descricao": "ia_claude nunca pode ser revelada",
                    "credencial": "ia_claude",
                    "senha": "senha_admin_fake_123",
                    "esperado_status": 403,
                    "esperado_erro": True,
                    "esperado_mensagem": "não pode ser revelada",
                },
            ]
        }
    }


def salva_fixture():
    """Salva a fixture em JSON."""
    casos = gerar_casos()
    arquivo = RAIZ / "tests" / "fixtures" / "usuarios_ia_casos.json"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(casos, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Fixture salva em: {arquivo}")
    print(f"Casos gerados: {sum(len(g['casos']) for g in casos.values())} testes")


if __name__ == "__main__":
    salva_fixture()
