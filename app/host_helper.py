"""Container auxiliar de vida curta, para o que o painel não alcança no host.

O painel fica exposto na rede e não recebe privilégio nem montagem permanente. Cada
chamada cria um container com a imagem do painel, sem rede, só com o acesso pedido ali,
e o remove ao terminar. Passe comandos fixos no código: quem escolhe os argumentos
controla o que roda no host.
"""
from __future__ import annotations


from __future__ import annotations
import json
import socket
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import BinaryIO, NamedTuple

import docker
import requests
from docker.utils.socket import frames_iter

UI_CONTAINER = "verticelab-ui"
LABEL = "verticelab.helper"
# Distingue os auxiliares deste processo dos que sobraram de um anterior.
OWNER = uuid.uuid4().hex


class Result(NamedTuple):
    code: int
    stdout: str
    stderr: str


def run(
    argv: list[str],
    *,
    timeout: float = 30,
    cap_add: tuple[str, ...] = (),
    devices: tuple[str, ...] = (),
    volumes: dict | None = None,
    pid_mode: str | None = None,
    privileged: bool = False,
    image_of: str = UI_CONTAINER,
    environment: dict[str, str] | None = None,
    mounts: list | None = None,
    tmpfs: dict[str, str] | None = None,
    network: str = "none",
) -> Result:
    """Roda argv e devolve código, stdout e stderr. Código diferente de zero não levanta exceção.

    image_of é o container de onde vem a imagem. Segredos vão em environment, nunca em argv.
    Levanta TimeoutError no prazo e docker.errors.DockerException se o container não subir.
    """
    client = docker.from_env()
    # Pelo id: é a mesma versão do código em execução, mesmo após um build novo.
    image = client.containers.get(image_of).attrs["Image"]
    container = client.containers.create(
        image,
        # Sem o entrypoint da imagem: argv é o comando inteiro.
        entrypoint=argv[:1],
        command=argv[1:],
        labels={LABEL: OWNER},
        network_mode=network,
        environment=environment or {},
        mounts=mounts or [],
        tmpfs=tmpfs or {},
        read_only=True,
        security_opt=["no-new-privileges"],
        cap_drop=[] if privileged else ["ALL"],
        cap_add=list(cap_add),
        devices=list(devices),
        volumes=volumes or {},
        pid_mode=pid_mode,
        privileged=privileged,
    )
    try:
        container.start()
        try:
            code = container.wait(timeout=timeout)["StatusCode"]
        except requests.exceptions.RequestException as exc:
            raise TimeoutError(f"{argv[0]} não terminou em {timeout:g} s") from exc
        stdout = container.logs(stdout=True, stderr=False).decode("utf-8", "replace")
        stderr = container.logs(stdout=False, stderr=True).decode("utf-8", "replace")
        return Result(code, stdout, stderr)
    finally:
        container.remove(force=True)


class Reply(NamedTuple):
    header: dict
    body: Iterator[bytes]


@contextmanager
def exchange(
    argv: list[str],
    request: dict,
    *,
    mount: docker.types.Mount,
    body: BinaryIO | None = None,
    timeout: float = 30,
    cap_add: tuple[str, ...] = (),
):
    """Troca dados com argv: uma linha JSON e, se houver, bytes, nos dois sentidos.

    O conteúdo passa pela conexão com o Docker e não fica nos logs do container.
    Levanta TimeoutError no prazo, RuntimeError se argv morrer sem responder e
    docker.errors.DockerException se o container não subir.
    """
    client = docker.from_env()
    image = client.containers.get(UI_CONTAINER).attrs["Image"]
    container = client.containers.create(
        image,
        command=argv,
        labels={LABEL: OWNER},
        network_mode="none",
        read_only=True,
        security_opt=["no-new-privileges"],
        cap_drop=["ALL"],
        cap_add=list(cap_add),
        mounts=[mount],
        stdin_open=True,
        log_config=docker.types.LogConfig(type="none"),
    )
    expired = threading.Event()

    sock = None

    def discard() -> None:
        # Encerra a conexão antes: com dados ainda por ler, o Docker espera por ela para
        # remover o container e, enquanto isso, trava toda consulta a containers.
        if sock is not None:
            try:
                sock._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # O outro lado já encerrou.
        container.remove(force=True)

    def expire() -> None:
        expired.set()
        discard()

    timer = threading.Timer(timeout, expire)
    try:
        sock = client.api.attach_socket(container.id, params={"stdin": 1, "stdout": 1, "stderr": 1, "stream": 1})
        container.start()
        timer.start()
        stderr = bytearray()

        def stdout() -> Iterator[bytes]:
            for stream, data in frames_iter(sock, tty=False):
                if stream == 1:
                    yield data
                else:
                    stderr.extend(data[:4000])
            if expired.is_set():
                raise TimeoutError(f"{argv[0]} não terminou em {timeout:g} s")

        try:
            sock._sock.sendall(json.dumps(request).encode() + b"\n")
            while body and (chunk := body.read(256 * 1024)):
                sock._sock.sendall(chunk)
        except OSError:
            pass  # O processo terminou antes de ler tudo: a resposta diz por quê.
        output = stdout()
        head = b""
        while b"\n" not in head:
            chunk = next(output, None)
            if chunk is None:
                raise RuntimeError(stderr.decode("utf-8", "replace").strip() or "sem resposta")
            head += chunk
        line, _, rest = head.partition(b"\n")

        def content() -> Iterator[bytes]:
            if rest:
                yield rest
            yield from output

        yield Reply(json.loads(line), content())
    finally:
        timer.cancel()
        if not expired.is_set():
            discard()
        if sock is not None:
            sock.close()
        client.close()


def remove_leftovers() -> None:
    """Remove auxiliares que sobraram de um painel encerrado no meio de uma chamada."""
    for container in docker.from_env().containers.list(all=True, filters={"label": LABEL}):
        if container.labels.get(LABEL) != OWNER:
            container.remove(force=True)
