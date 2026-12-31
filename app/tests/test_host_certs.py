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


def _linha(local, estado, inode):
    return f"  0: {local} 00000000:0000 {estado} 00000000:00000000 00:00000000 00000000     0        0 {inode} 1 0000000000000000 100 0 0 10 0"


def test_parse_sockets_tcp_udp_e_enderecos():
    linhas = {
        # 0.0.0.0:22 LISTEN, 127.0.0.1:8000 LISTEN, conexão estabelecida fora
        "tcp": ["cabecalho", _linha("00000000:0016", "0A", 111),
                _linha("0100007F:1F40", "0A", 222), _linha("0100007F:1F40", "01", 333)],
        # [::]:445 LISTEN
        "tcp6": ["cabecalho", _linha("00000000000000000000000000000000:01BD", "0A", 444)],
        # 0.0.0.0:5355 UDP bound
        "udp": ["cabecalho", _linha("00000000:14EB", "07", 555)],
        "udp6": ["cabecalho"],
    }
    sockets = host_certs.host_net.parse_sockets(linhas)
    assert [(s["porta"], s["protocolo"], s["endereco"]) for s in sockets] == [
        (22, "tcp", "0.0.0.0"),
        (445, "tcp", "::"),
        (5355, "udp", "0.0.0.0"),
        (8000, "tcp", "127.0.0.1"),
    ]
    assert sockets[0]["inode"] == "111"


def test_identificar_dono_por_docker_processo_e_sem_evidencia():
    sockets = [
        {"porta": 22, "protocolo": "tcp", "endereco": "0.0.0.0", "inode": "1"},
        {"porta": 445, "protocolo": "tcp", "endereco": "::", "inode": "2"},
        {"porta": 8000, "protocolo": "tcp", "endereco": "0.0.0.0", "inode": "3"},
        {"porta": 43097, "protocolo": "tcp", "endereco": "127.0.0.1", "inode": "4"},
    ]
    publicadas = {(8000, "tcp"): {"container": "verticelab-ui", "porta_interna": 8000}}
    processos = {
        "1": {"processo": "sshd", "pid": 900, "container_id": ""},
        "2": {"processo": "smbd", "pid": 901, "container_id": "a" * 64},
    }
    itens = host_certs.identificar(sockets, publicadas, processos, {"a" * 64: "samba"})
    por_porta = {i["porta"]: i for i in itens}
    assert por_porta[22]["processo"] == "sshd" and por_porta[22]["dono_tipo"] == "processo"
    assert por_porta[22]["servico_conhecido"] == "SSH" and por_porta[22]["exposicao"] == "todas"
    assert por_porta[445]["container"] == "samba" and por_porta[445]["processo"] == "smbd"
    assert por_porta[8000]["container"] == "verticelab-ui" and por_porta[8000]["fonte"] == "docker"
    # Sem evidência: nada de 'sistema' nem dono inventado; só o que foi lido.
    assert por_porta[43097]["dono_tipo"] == "" and por_porta[43097]["container"] == ""
    assert por_porta[43097]["exposicao"] == "local"


def test_publicadas_so_container_em_execucao():
    class Container:
        def __init__(self, nome, status, ports):
            self.name, self.status, self.ports, self.id = nome, status, ports, nome + "id"

    class Containers:
        def list(self, all=True):
            return [
                Container("/ui", "running", {"8000/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8000"}]}),
                Container("/parado", "exited", {"9000/tcp": [{"HostIp": "", "HostPort": "9000"}]}),
                Container("/dns", "running", {"53/udp": [{"HostIp": "", "HostPort": "5353"}]}),
            ]

    class Client:
        containers = Containers()

    publicadas, por_id = host_certs.publicadas_por_container(Client())
    assert publicadas == {
        (8000, "tcp"): {"container": "ui", "porta_interna": 8000},
        (5353, "udp"): {"container": "dns", "porta_interna": 53},
    }
    assert por_id["/paradoid"] == "parado"


def test_socket_owners_le_processo_do_proc(tmp_path):
    pid = tmp_path / "1234"
    (pid / "fd").mkdir(parents=True)
    (pid / "comm").write_text("sshd\n")
    (pid / "cmdline").write_bytes(b"/usr/sbin/sshd\0-D\0")
    (pid / "cgroup").write_text("0::/system.slice/ssh.service\n")
    (pid / "fd" / "3").symlink_to("socket:[4242]")
    (pid / "fd" / "4").symlink_to("/dev/null")
    donos = host_certs.host_net.socket_owners({"4242", "9999"}, proc_root=tmp_path)
    assert donos == {"4242": {"processo": "sshd", "pid": 1234, "container_id": ""}}
