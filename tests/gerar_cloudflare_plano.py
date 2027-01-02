"""Gera tests/fixtures/cloudflare_plano_casos.json a partir do app/cloudflare.py real.

Parte pura do plano da Cloudflare (sem rede): tunnel_ids, _plan e with_rule. O Rust (cloudflare_plano.rs)
tem de dar o mesmo plano, as mesmas frases e o mesmo código de confirmação para cada caso.
Uso: python3 tests/gerar_cloudflare_plano.py
"""
import base64
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import cloudflare  # noqa: E402

HOST = "ollama.exemplo.com"
END = {"service": "http_status:404"}
OTHER = {"hostname": "x.exemplo.com", "service": "http://x:1", "originRequest": {"noTLSVerify": True}}


def estado(ingress, records=(), config_extra=None, source=None):
    config = {"ingress": ingress}
    config.update(config_extra or {})
    return {
        "account": "conta", "tunnel": "tunel", "zone": "z", "config": config,
        "target": "tunel.cfargotunnel.com",
        "records": [dict(r) for r in records],
    }


def registro(id_, tipo, conteudo, proxied=True):
    return {"id": id_, "type": tipo, "content": conteudo, "proxied": proxied}


CASOS = [
    ("cria_rota_e_dns", estado([OTHER, {"hostname": "*.exemplo.com", "service": "http://y"}, END]), HOST),
    ("tunel_vazio", estado([]), HOST),
    ("tunel_sem_regra_final", estado([OTHER]), HOST),
    ("dns_de_outro_tunel", estado([END], [registro("r1", "CNAME", "outro.cfargotunnel.com")]), HOST),
    ("dns_de_ip", estado([END], [registro("r1", "A", "192.0.2.1")]), HOST),
    ("dns_sem_proxy", estado([END], [registro("r1", "CNAME", "tunel.cfargotunnel.com", False)]), HOST),
    ("dns_ja_certo", estado([{"hostname": HOST, "service": "http://verticelab-traefik:80"}, END],
                            [registro("r1", "CNAME", "tunel.cfargotunnel.com")]), HOST),
    ("regra_com_servico_antigo", estado([{"hostname": HOST, "service": "http://antigo:1"}, END],
                                        [registro("r1", "CNAME", "tunel.cfargotunnel.com")]), HOST),
    ("dois_registros", estado([END], [registro("r1", "A", "192.0.2.1"), registro("r2", "AAAA", "::1")]), HOST),
    ("conteudo_com_acento", estado([END], [registro("r1", "TXT", "café \"x\"\n", True)]), HOST),
    ("regra_curinga_antes", estado([{"hostname": "*.exemplo.com", "service": "http://y"}, END]), HOST),
]

SAIDA = {"casos": [], "tokens": []}
for nome, st, host in CASOS:
    plano = cloudflare._plan(st, host)
    SAIDA["casos"].append({
        "nome": nome, "estado": st, "host": host,
        "plano": plano,
        "com_regra": cloudflare.with_rule(st["config"], host),
    })

for token in [
    base64.b64encode(json.dumps({"a": "conta", "t": "tunel", "s": "x"}).encode()).decode(),
    "nao-e-base64-valido!!",
    base64.b64encode(b"[1,2]").decode(),
]:
    try:
        SAIDA["tokens"].append({"token": token, "ok": list(cloudflare.tunnel_ids(token))})
    except cloudflare.CloudflareError as exc:
        SAIDA["tokens"].append({"token": token, "erro": str(exc)})

destino = RAIZ / "tests" / "fixtures" / "cloudflare_plano_casos.json"
destino.write_text(json.dumps(SAIDA, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gerado", destino, len(SAIDA["casos"]), "casos")
