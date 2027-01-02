"""TOTP (RFC 6238) com a biblioteca padrão, sem dependência nova.

SHA-1, 6 dígitos e passo de 30 s, como o Google Authenticator e a maioria dos apps.
Só a verificação e a geração de código ficam aqui; quem guarda o segredo e controla
tentativas é o auth.py.
"""

from __future__ import annotations
import base64
import hashlib
import hmac
import secrets
import struct
import time
from typing import Optional
from urllib.parse import quote

PERIOD = 30
DIGITS = 6
WINDOW = 1  # aceita o passo anterior e o seguinte, para relógio levemente fora de hora


def generate_secret() -> str:
    """Segredo de 160 bits em base32, sem preenchimento, como os apps esperam."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _key(secret: str) -> bytes:
    padded = secret.upper() + "=" * (-len(secret) % 8)
    return base64.b32decode(padded, casefold=True)


def code_at(secret: str, counter: int) -> str:
    digest = hmac.new(_key(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** DIGITS)).zfill(DIGITS)


def current_counter(now: Optional[float] = None) -> int:
    return int((time.time() if now is None else now) // PERIOD)


def verify(secret: str, code: str, last_counter: int = -1, now: Optional[float] = None) -> Optional[int]:
    """Devolve o contador que bateu, ou None. Contadores já usados (<= last_counter) são recusados,
    para o mesmo código não valer duas vezes (replay)."""
    code = (code or "").strip().replace(" ", "")
    if not (code.isdigit() and len(code) == DIGITS):
        return None
    base = current_counter(now)
    for counter in range(base - WINDOW, base + WINDOW + 1):
        if counter <= last_counter:
            continue
        if hmac.compare_digest(code_at(secret, counter), code):
            return counter
    return None


def otpauth_uri(secret: str, account: str, issuer: str = "VerticeLab") -> str:
    label = quote(f"{issuer}:{account}")
    return (
        f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"
        f"&algorithm=SHA1&digits={DIGITS}&period={PERIOD}"
    )
