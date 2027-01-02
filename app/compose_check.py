"""Confere um docker-compose.yml antes de ir para o Git: sintaxe, estrutura e se as imagens existem no registro."""
from __future__ import annotations

import re
import subprocess

import yaml

import app_options


class _Loader(yaml.SafeLoader):
    """SafeLoader que recusa chave repetida: o YAML ficaria só com a última, sem avisar."""


def _mapping(loader: _Loader, node: yaml.MappingNode, deep: bool = False) -> dict:
    seen = set()
    for key, _ in node.value:
        if key.value in seen and key.value != "<<":
            raise yaml.constructor.ConstructorError(None, None, f"a chave {key.value} aparece duas vezes", key.start_mark)
        if isinstance(key.value, str):
            seen.add(key.value)
    loader.flatten_mapping(node)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, lambda loader, node: _mapping(loader, node, True))


def _problem(message: str, line: int | None = None) -> dict:
    return {"line": line, "message": message}


def _syntax(exc: yaml.YAMLError) -> dict:
    mark = getattr(exc, "problem_mark", None)
    problem = getattr(exc, "problem", None) or "arquivo inválido"
    known = {
        "mapping values are not allowed here": "há um “:” fora do lugar, ou falta recuo nesta linha",
        "found character '\\t' that cannot start any token": "use espaços no recuo, não tabulação",
        "could not find expected ':'": "falta “:” depois do nome",
        "expected <block end>, but found '<block mapping start>'": "o recuo não combina com as linhas acima",
        "expected <block end>, but found '-'": "o recuo do item “-” não combina com as linhas acima",
        "found unexpected end of stream": "uma aspa ou um bloco não fecha",
    }
    return _problem(f"YAML inválido: {known.get(problem, problem)}", mark.line + 1 if mark else None)


def _line(text: str, key: str) -> int | None:
    return next((n for n, row in enumerate(text.splitlines(), 1) if re.match(rf"\s*[\"']?{re.escape(key)}[\"']?\s*:", row)), None)


def _compose_error(text: str) -> str:
    """Erro do próprio Docker Compose, ou vazio se ele aceitar (ou não estiver instalado)."""
    try:
        r = subprocess.run(
            ["docker", "compose", "-p", "conferencia", "-f", "-", "config", "--quiet", "--no-interpolate"],
            input=text, capture_output=True, text=True, timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if r.returncode == 0 or "not a docker command" in r.stderr or "unknown shorthand flag" in r.stderr:
        return ""
    return r.stderr.strip().splitlines()[-1][:300] if r.stderr.strip() else ""


def check(text: str, app_id: str) -> dict:
    """{errors: impedem publicar, warnings: a pessoa decide}. Cada item tem a linha, quando dá para saber."""
    errors: list[dict] = []
    warnings: list[dict] = []
    result = {"errors": errors, "warnings": warnings}
    try:
        data = yaml.load(text, Loader=_Loader)  # noqa: S506 (herda do SafeLoader)
    except yaml.YAMLError as exc:
        errors.append(_syntax(exc))
        return result
    services = data.get("services") if isinstance(data, dict) else None
    if not isinstance(services, dict) or not services:
        errors.append(_problem("Falta a seção services, com pelo menos um serviço.", _line(text, "services")))
        return result
    for name, service in services.items():
        if not isinstance(service, dict):
            errors.append(_problem(f"O serviço {name} está vazio ou com o recuo errado.", _line(text, str(name))))
        elif not service.get("image"):
            errors.append(_problem(f"O serviço {name} não tem image. O painel instala só imagens prontas.", _line(text, str(name))))
    if app_id not in services:
        errors.append(_problem(f"Um dos serviços precisa se chamar {app_id}: é por esse nome que o painel controla o app.", _line(text, "services")))
    elif isinstance(services[app_id], dict) and services[app_id].get("container_name") != app_id:
        errors.append(_problem(f"O serviço {app_id} precisa de container_name: {app_id}.", _line(text, app_id)))
    if errors:
        return result
    problem = _compose_error(text)
    if problem:
        errors.append(_problem(f"O Docker Compose recusou o arquivo: {problem}"))
        return result
    for name, service in services.items():
        for item in service.get("volumes") or []:
            source, target, _ = app_options.mount(item)
            if not source.startswith("/"):
                warnings.append(_problem(f"{name}: {target} não usa uma pasta do servidor em /srv/stacks/{app_id}, e fica fora do backup."))
    return result


# ${NOME}, ${NOME:-padrão}, ${NOME:?mensagem} ou $NOME. $$ é um cifrão comum.
_VARIABLE = re.compile(r"\$(?:(?P<escaped>\$)|\{(?P<braced>[A-Za-z_]\w*)(?P<rule>:?[-?+])?|(?P<plain>[A-Za-z_]\w*))")


def variables(text: str) -> dict[str, bool]:
    """Variáveis que o arquivo espera de fora e que não têm valor padrão. True: o Compose não sobe sem ela."""
    found: dict[str, bool] = {}

    def walk(node) -> None:
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, str):
            for m in _VARIABLE.finditer(node):
                name, rule = m["braced"] or m["plain"], m["rule"] or ""
                if name and not rule.endswith(("-", "+")):
                    found[name] = found.get(name, False) or rule.endswith("?")

    walk(yaml.safe_load(text))
    return found


def low_disk(usage) -> str:
    """Imagens costumam ter de 200 MB a 2 GB: com menos de 3 GB livres a instalação pode encher o disco."""
    if usage.free >= 3 * 1024**3:
        return ""
    free = f"{usage.free / 1024**3:.1f} GB".replace(".", ",") if usage.free >= 1024**3 else f"{usage.free // 1024**2} MB"
    return f"O servidor tem só {free} livres. A instalação pode falhar e o disco cheio para os outros apps. Libere espaço antes."


def images(text: str) -> list[str]:
    return list(dict.fromkeys(str(s["image"]) for s in app_options.services(text).values() if s.get("image")))


def image_state(client, image: str) -> dict:
    """ok, missing (o registro negou ou não tem) ou unknown (não deu para perguntar)."""
    import docker

    if "$" in image:
        return {"image": image, "state": "unknown", "detail": "usa variável"}
    try:
        client.images.get(image)
        return {"image": image, "state": "ok", "detail": "já está no servidor"}
    except docker.errors.DockerException:
        pass
    try:
        client.images.get_registry_data(image)
        return {"image": image, "state": "ok", "detail": ""}
    except docker.errors.APIError as exc:
        text = str(exc.explanation or exc).lower()
        # O Docker Hub responde o mesmo para imagem privada e para nome que não existe.
        if any(t in text for t in ("not found", "denied", "unauthorized", "manifest unknown", "does not exist", "invalid reference")):
            return {"image": image, "state": "missing", "detail": "o registro não encontrou esta imagem, ou ela é privada"}
        return {"image": image, "state": "unknown", "detail": str(exc.explanation or exc)[:200]}
    except Exception as exc:  # rede, tempo esgotado
        return {"image": image, "state": "unknown", "detail": type(exc).__name__}
