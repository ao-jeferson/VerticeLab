"""O que cada versão de um app traz: o texto gravado no commit e o resumo mostrado na tela Versões.

O commit guarda, na descrição, quem publicou, o que estava instalado e o que entra. O digest fica registrado
porque uma tag como latest aponta para outra imagem com o tempo.
"""
from __future__ import annotations
import yaml

import app_options

INSTALLED, ENTERING, CHANGES = "Instalado antes:", "Vai entrar:", "O que muda:"
_LISTS = {INSTALLED: "installed", ENTERING: "entering", CHANGES: "changes"}


def _service(service: dict) -> dict:
    env = service.get("environment") or {}
    names = env.keys() if isinstance(env, dict) else [str(e).partition("=")[0] for e in env]
    return {
        "imagem": str(service.get("image") or ""),
        "variável": {str(n) for n in names},
        "pasta": {app_options.mount(v)[1] for v in service.get("volumes") or []},
        "porta": {str(p.get("published") if isinstance(p, dict) else p) for p in service.get("ports") or []},
        "endereço": {v for k, v in app_options.labels_of(service).items() if k.endswith(".rule")},
        "resto": {str(k): v for k, v in service.items() if k not in ("image", "environment", "volumes", "ports")},
        "valores": env,
    }


def _pairs(env) -> dict[str, str]:
    """Variáveis e valores, nas duas formas que o compose aceita (mapa ou lista KEY=VALOR)."""
    if isinstance(env, dict):
        return {str(k): "" if v is None else str(v) for k, v in env.items()}
    pairs = {}
    for item in env or []:
        key, _, value = str(item).partition("=")
        pairs[key] = value
    return pairs


def _services(compose: str) -> dict[str, dict]:
    try:
        return {str(n): _service(s) for n, s in app_options.services(compose).items() if isinstance(s, dict)}
    except (yaml.YAMLError, AttributeError, TypeError, ValueError, KeyError, IndexError):
        return {}


def images(compose: str) -> dict[str, str]:
    return {name: s["imagem"] for name, s in _services(compose).items() if s["imagem"]}


def changes(before: str, after: str) -> list[str]:
    """Diferenças entre dois composes, em frases. Valores de variáveis ficam de fora: podem ser segredos."""
    old, new = _services(before), _services(after)
    found = [f"Entra o serviço {n} ({new[n]['imagem']})" for n in new if n not in old]
    found += [f"Sai o serviço {n} ({old[n]['imagem']})" for n in old if n not in new]
    for name in (n for n in new if n in old):
        a, b = old[name], new[name]
        where = f" em {name}" if len(new) > 1 or len(old) > 1 else ""
        size = len(found)
        if a["imagem"] != b["imagem"]:
            found.append(f"Imagem{where}: {a['imagem']} passa a {b['imagem']}")
        for kind in ("variável", "pasta", "porta"):
            found += [f"Entra a {kind} {item}{where}" for item in sorted(b[kind] - a[kind])]
            found += [f"Sai a {kind} {item}{where}" for item in sorted(a[kind] - b[kind])]
        before, after = _pairs(a["valores"]), _pairs(b["valores"])
        found += [f"Muda o valor da variável {key}{where}"
                  for key in sorted(before.keys() & after.keys()) if before[key] != after[key]]
        if a["endereço"] != b["endereço"]:
            found.append(f"Muda o endereço{where}")
        if len(found) == size and a["resto"] != b["resto"]:
            found.append(f"Mudam outras opções{where}")
    return found


def message(subject: str, actor: str, origin: str, installed: dict[str, str], entering: dict[str, str], changed: list[str]) -> str:
    lines = [subject, "", f"Publicado por: {actor}", f"Origem: {origin}"]
    for title, items in ((INSTALLED, [f"{s}: {ref}" for s, ref in installed.items()] or ["nada"]),
                         (ENTERING, [f"{s}: {ref}" for s, ref in entering.items()]), (CHANGES, changed)):
        if items:
            lines += [title, *(f"- {' '.join(item.split())}" for item in items)]
    return "\n".join(lines)


def parse(body: str) -> dict:
    """Lê de volta a descrição do commit. Commit antigo ou feito à mão: campos vazios."""
    found = {"by": "", "origin": "", "installed": None, "entering": [], "changes": []}
    current = None
    for line in body.splitlines():
        if line.startswith("Publicado por: "):
            found["by"] = line[15:].strip()
        elif line.startswith("Origem: "):
            found["origin"] = line[8:].strip()
        elif line in _LISTS:
            current = _LISTS[line]
            found[current] = []
        elif line.startswith("- ") and current:
            if line != "- nada":
                found[current].append(line[2:].strip())
        else:
            current = None
    return found
