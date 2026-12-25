"""Container auxiliar de vida curta, para o que o painel não alcança no host.

O painel fica exposto na rede e não recebe privilégio nem montagem permanente. Cada
chamada cria um container com a imagem do painel, sem rede, só com o acesso pedido ali,
e o remove ao terminar. Passe comandos fixos no código: quem escolhe os argumentos
controla o que roda no host.
"""

import uuid
from typing import NamedTuple

import docker
import requests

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
) -> Result:
    """Roda argv e devolve código, stdout e stderr. Código diferente de zero não levanta exceção.

    Levanta TimeoutError no prazo e docker.errors.DockerException se o container não subir.
    """
    client = docker.from_env()
    # Pelo id: é a mesma versão do código em execução, mesmo após um build novo.
    image = client.containers.get(UI_CONTAINER).attrs["Image"]
    container = client.containers.create(
        image,
        command=argv,
        labels={LABEL: OWNER},
        network_mode="none",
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


def remove_leftovers() -> None:
    """Remove auxiliares que sobraram de um painel encerrado no meio de uma chamada."""
    for container in docker.from_env().containers.list(all=True, filters={"label": LABEL}):
        if container.labels.get(LABEL) != OWNER:
            container.remove(force=True)
