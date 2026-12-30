"""Gera tests/fixtures/webpush_casos.json: o corpo cifrado (aes128gcm, RFC 8291) do Python.

Chaves e salt fixos, só para teste. O Rust (backend-rs/src/webpush.rs) tem de gerar exatamente
o mesmo corpo com as mesmas chaves e o mesmo salt.
"""
import base64
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import http_ece  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def chave(escalar: int):
    return ec.derive_private_key(escalar, ec.SECP256R1())


def publica(priv) -> bytes:
    return priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


CASOS = []
for nome, texto, escalar_as, escalar_ua, salt, auth in [
    ("aviso curto", '{"title":"VerticeLab","body":"Disco sda1 em 91% de uso (/)"}',
     0x1111111111111111111111111111111111111111111111111111111111111111,
     0x2222222222222222222222222222222222222222222222222222222222222222,
     bytes(range(16)), bytes(range(100, 116))),
    ("aviso com acentos", '{"title":"VerticeLab","body":"Processador a 82,5 °C · memória em 95%"}',
     0x3333333333333333333333333333333333333333333333333333333333333333,
     0x4444444444444444444444444444444444444444444444444444444444444444,
     bytes(range(200, 216)), bytes(range(50, 66))),
]:
    as_priv = chave(escalar_as)
    ua_priv = chave(escalar_ua)
    ua_pub = publica(ua_priv)
    corpo = http_ece.encrypt(texto.encode("utf-8"), salt=salt, private_key=as_priv, dh=ua_pub,
                             auth_secret=auth, version="aes128gcm")
    CASOS.append({
        "nome": nome,
        "as_escalar": hex(escalar_as),
        "ua_escalar": hex(escalar_ua),
        "ua_publica": b64(ua_pub),
        "auth": b64(auth),
        "salt": b64(salt),
        "texto": texto,
        "corpo": b64(corpo),
    })

# Chave VAPID no mesmo formato que o Python guarda (PEM PKCS#8), com escalar fixo só para teste.
vapid = chave(0x5555555555555555555555555555555555555555555555555555555555555555).private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
).decode("ascii")
CASOS.append({"nome": "chave VAPID (PEM PKCS#8)", "vapid_pem": vapid})

saida = RAIZ / "tests" / "fixtures" / "webpush_casos.json"
saida.write_text(json.dumps(CASOS, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"{len(CASOS)} casos em {saida}")
