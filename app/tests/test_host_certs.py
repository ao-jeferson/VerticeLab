import base64
import datetime
import json

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

import host_certs


def _pem_b64(dias: int) -> str:
    chave = ec.generate_private_key(ec.SECP256R1())
    agora = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "app.exemplo.test")]))
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "app.exemplo.test")]))
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora)
        .not_valid_after(agora + datetime.timedelta(days=dias))
        .sign(chave, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM)
    return base64.b64encode(pem).decode()


def test_certificados_leem_datas_sem_chave(tmp_path, monkeypatch):
    infra = tmp_path / "infra"
    (infra / "traefik" / "letsencrypt").mkdir(parents=True)
    dados = {"le": {"Certificates": [
        {"domain": {"main": "app.exemplo.test", "sans": ["www.exemplo.test"]},
         "certificate": _pem_b64(10), "key": "CHAVE-SECRETA"},
        {"domain": {"main": "outro.exemplo.test"}, "certificate": _pem_b64(90), "key": "x"},
    ]}}
    (infra / "traefik" / "letsencrypt" / "acme.json").write_text(json.dumps(dados))
    monkeypatch.setenv("VERTICELAB_HOST_INFRA", str(infra))

    resposta = host_certs.certificados()
    assert resposta["arquivo"] is True
    assert [c["dominios"][0] for c in resposta["itens"]] == ["app.exemplo.test", "outro.exemplo.test"]
    assert 8 <= resposta["itens"][0]["dias_restantes"] <= 10
    assert "CHAVE-SECRETA" not in json.dumps(resposta)


def test_sem_arquivo_nao_quebra(tmp_path, monkeypatch):
    monkeypatch.setenv("VERTICELAB_HOST_INFRA", str(tmp_path))
    assert host_certs.certificados() == {"arquivo": False, "itens": []}


def test_portas_vem_do_host(monkeypatch):
    monkeypatch.setattr(host_certs.host_net, "listening_ports", lambda: {8000, 22, 443})
    assert host_certs.portas() == [22, 443, 8000]
